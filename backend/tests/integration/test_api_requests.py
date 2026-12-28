"""Staff API for requests: contract, roles and errors."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.adapters.local.dev_auth import DevAuth
from app.adapters.local.local_scheduler import run_due_jobs
from app.agent.policy import _reconfirm_timeout, wake_up
from app.api.deps import get_deps
from app.api.main import create_app
from app.config import load_settings
from app.domain.enums import RequestStatus
from app.domain.errors import ConfigError, VersionConflict
from app.services import booking, responses
from tests.helpers import RID, add_contact, add_donor, add_request, add_yes, queued_steps

BANK = {"X-Dev-User": "alice:bank_staff"}
HOSPITAL = {"X-Dev-User": "hana:hospital_staff"}


@pytest.fixture
def client(deps):
    app = create_app()
    app.dependency_overrides[get_deps] = lambda: deps
    return TestClient(app, raise_server_exceptions=False)


def _body(clock, **changes) -> dict:
    base = {
        "blood_type": "O-",
        "units_needed": 4,
        "deadline": (clock.now() + timedelta(hours=24)).isoformat(),
        "centre_id": "bole_centre",
        "urgency": "urgent",
    }
    return {**base, **changes}


def _error(response) -> tuple[int, str]:
    assert set(response.json()) == {"detail", "code"}
    return response.status_code, response.json()["code"]


def test_create_urgent_request(client, deps, clock) -> None:
    response = client.post("/requests", json=_body(clock), headers=BANK)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "AwaitingApproval"
    assert (data["buffer_factor"], data["confirm_target"]) == (2.0, 8)
    assert data["accepted_donor_types"] == ["O-"]
    assert data["requester"] == "alice"
    assert (data["current_wave"], data["units_donated"]) == (0, 0)
    assert queued_steps(deps, data["request_id"]) == ["propose"]


def test_create_normal_request_as_hospital(client, deps, clock) -> None:
    response = client.post("/requests", json=_body(clock, urgency="normal"), headers=HOSPITAL)
    data = response.json()
    assert (data["status"], data["confirm_target"]) == ("Recruiting", 6)
    assert queued_steps(deps, data["request_id"]) == ["check"]


@pytest.mark.parametrize(
    "changes",
    [
        {"units_needed": 0},
        {"units_needed": 21},
        {"centre_id": "nowhere"},
        {"blood_type": "unknown"},
        {"blood_type": "Z"},
        {"urgency": "soon"},
        {"deadline": "2026-12-22T11:30:00+03:00"},  # half an hour from now
        {"deadline": "2026-12-20T09:00:00+03:00"},
        {"deadline": "2026-12-30T09:00:00"},  # no UTC offset
        {"requester": "mallory"},  # unknown field
        {"status": "Booked"},
    ],
)
def test_invalid_requests(client, deps, clock, changes) -> None:
    response = client.post("/requests", json=_body(clock, **changes), headers=BANK)
    assert _error(response) == (400, "VALIDATION_ERROR")
    assert deps.repos.requests.list() == []


def test_deadline_in_exactly_one_hour_is_allowed(client, clock) -> None:
    body = _body(clock, deadline=(clock.now() + timedelta(hours=1)).isoformat())
    assert client.post("/requests", json=body, headers=BANK).status_code == 201


def test_malformed_json(client) -> None:
    response = client.post(
        "/requests", content="{", headers={**BANK, "Content-Type": "application/json"}
    )
    assert _error(response) == (400, "VALIDATION_ERROR")


@pytest.mark.parametrize("headers", [{}, {"X-Dev-User": "alice"}, {"X-Dev-User": ":bank_staff"}])
def test_sign_in_is_required(client, headers) -> None:
    for path in ("/me", "/requests", "/reference/areas", "/requests/r-1/bookings"):
        assert _error(client.get(path, headers=headers)) == (401, "UNAUTHENTICATED")


def test_dev_sign_in_is_impossible_outside_local() -> None:
    with pytest.raises(ConfigError):
        DevAuth("demo")
    with pytest.raises(ConfigError):
        load_settings({"STAGE": "demo", "AUTH_MODE": "dev"})


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", f"/requests/{RID}/approve", None),
        ("post", f"/requests/{RID}/cancel", {}),
        ("post", f"/requests/{RID}/close", None),
        ("get", f"/requests/{RID}/proposed-wave", None),
        ("get", f"/requests/{RID}/bookings", None),
        ("get", "/unclear-replies", None),
        ("post", f"/contacts/{RID}/tg-1/resolve", {"intent": "yes"}),
        ("post", f"/bookings/b-{RID}-tg-1/outcome", {"outcome": "donated"}),
    ],
)
def test_bank_staff_only(client, deps, method, path, body) -> None:
    add_request(deps, status=RequestStatus.AWAITING_APPROVAL)
    response = client.request(method, path, json=body, headers=HOSPITAL)
    assert _error(response) == (403, "FORBIDDEN")
    stranger = {"X-Dev-User": "eve:visitors"}
    assert _error(client.request(method, path, json=body, headers=stranger))[0] == 403


def test_only_bank_staff_may_override_the_cooldown(client, clock) -> None:
    body = _body(clock, cooldown_override=True)
    assert _error(client.post("/requests", json=body, headers=HOSPITAL)) == (403, "FORBIDDEN")
    assert client.post("/requests", json=body, headers=BANK).json()["cooldown_override"] is True


def test_approve_once(client, deps) -> None:
    add_request(deps, status=RequestStatus.AWAITING_APPROVAL)
    data = client.post(f"/requests/{RID}/approve", headers=BANK).json()
    assert (data["status"], data["approved_by"]) == ("Recruiting", "alice")
    assert queued_steps(deps) == ["check"]
    again = client.post(f"/requests/{RID}/approve", headers=BANK)
    assert _error(again) == (409, "INVALID_STATE")


def test_cancel(client, deps, clock) -> None:
    rid = client.post("/requests", json=_body(clock), headers=BANK).json()["request_id"]
    response = client.post(f"/requests/{rid}/cancel", json={"reason": "enough"}, headers=BANK)
    data = response.json()
    assert (data["status"], data["cancel_reason"]) == ("Cancelled", "enough")
    assert queued_steps(deps, rid, within=timedelta(days=9)) == []
    again = client.post(f"/requests/{rid}/cancel", json={}, headers=BANK)
    assert _error(again) == (409, "INVALID_STATE")


def test_close_only_after_the_deadline_with_all_outcomes(client, deps, clock) -> None:
    add_request(deps)
    add_yes(deps, 1, 1)
    booking.assign_roles(RID, deps)
    close = f"/requests/{RID}/close"
    assert "outcome" in client.post(close, headers=BANK).json()["detail"]
    client.post(f"/bookings/b-{RID}-tg-1/outcome", json={"outcome": "donated"}, headers=BANK)
    assert "deadline" in client.post(close, headers=BANK).json()["detail"]
    clock.advance(minutes=60 * 48)
    data = client.post(close, headers=BANK).json()
    assert (data["status"], data["units_donated"]) == ("Completed", 1)


def test_concurrent_change_is_retried_once(client, deps, monkeypatch) -> None:
    add_request(deps, status=RequestStatus.AWAITING_APPROVAL)
    update = type(deps.repos.requests).update
    failures = [VersionConflict("busy")]

    def flaky(self, req, expected_version):
        if failures:
            raise failures.pop()
        return update(self, req, expected_version)

    monkeypatch.setattr(type(deps.repos.requests), "update", flaky)
    assert client.post(f"/requests/{RID}/approve", headers=BANK).status_code == 200
    failures.extend([VersionConflict("busy"), VersionConflict("busy")])
    response = client.post(f"/requests/{RID}/cancel", json={}, headers=BANK)
    assert _error(response) == (409, "CONFLICT")


def test_lists_and_details(client, deps, clock) -> None:
    add_request(deps)
    clock.advance(minutes=5)
    add_request(deps, request_id="r-2", status=RequestStatus.CANCELLED)
    items = client.get("/requests", headers=HOSPITAL).json()["items"]
    assert [i["request_id"] for i in items] == ["r-2", RID]
    assert (items[0]["confirmed"], items[0]["standby"]) == (0, 0)
    only = client.get("/requests?status=Recruiting&status=Booked", headers=BANK).json()["items"]
    assert [i["request_id"] for i in only] == [RID]
    assert client.get(f"/requests/{RID}", headers=BANK).json()["request_id"] == RID
    assert _error(client.get("/requests/r-none", headers=BANK)) == (404, "NOT_FOUND")
    assert _error(client.get("/requests/r-none/progress", headers=BANK)) == (404, "NOT_FOUND")
    assert _error(client.get("/nowhere", headers=BANK)) == (404, "NOT_FOUND")


def test_proposed_wave_and_progress(client, deps, clock) -> None:
    for chat_id in range(1, 11):
        add_donor(deps, chat_id, full_name="Abebe Kebede Alemu")
    rid = client.post("/requests", json=_body(clock), headers=BANK).json()["request_id"]
    run_due_jobs(deps.scheduler, clock.now(), lambda job: wake_up(job, deps))
    data = client.get(f"/requests/{rid}/proposed-wave", headers=BANK).json()
    assert data["expected_total"] == len(data["donors"]) >= 8
    first = data["donors"][0]
    assert first["display_name"] == "Abebe A."
    assert first["top_reasons"] == ["lives in the centre's area"]

    client.post(f"/requests/{rid}/approve", headers=BANK)
    run_due_jobs(deps.scheduler, clock.now(), lambda job: wake_up(job, deps))
    progress = client.get(f"/requests/{rid}/progress", headers=HOSPITAL).json()
    wave = progress["waves"][0]
    assert wave["size"] == wave["exploit"] + wave["explore"] == progress["pending"]
    assert [d["action"] for d in progress["decisions"]] == ["propose", "send_wave"]
    assert progress["decisions"][1]["explanation"].startswith("Invited")
    assert progress["model_version"] == "baseline"
    after = client.get(f"/requests/{rid}/proposed-wave", headers=BANK).json()
    assert after["donors"] == []


def test_no_personal_data_in_responses(client, deps) -> None:
    add_request(deps)
    add_yes(deps, 1, 1)
    add_donor(deps, 2, full_name="Very Secretname", phone="+251911999888")
    add_contact(deps, 2, needs_staff_review=True, reply_text="maybe")
    from app.services import booking

    booking.assign_roles(RID, deps)
    for path in (
        "/requests",
        f"/requests/{RID}",
        f"/requests/{RID}/progress",
        f"/requests/{RID}/bookings",
        "/unclear-replies",
    ):
        text = client.get(path, headers=BANK).text
        for private in ("+2519", "Secretname", "Number1", "telegram_chat_id", "phone"):
            assert private not in text, (path, private)


def test_hospital_staff_never_see_donor_ids(client, deps) -> None:
    add_request(deps, status=RequestStatus.BOOKED, confirm_target=4)
    for chat_id in range(1, 6):
        add_yes(deps, chat_id, chat_id)
    booking.assign_roles(RID, deps)
    responses.handle_button(1, f"rc:no:{RID}", deps)
    _reconfirm_timeout(deps.repos.requests.get(RID), deps)

    answer = client.get(f"/requests/{RID}/progress", headers=HOSPITAL)
    assert {d["action"] for d in answer.json()["decisions"]} == {"promote_standby", "notify_staff"}
    assert "tg-" not in answer.text


def test_reference_health_and_me(client, clock) -> None:
    health = client.get("/health").json()
    assert (health["status"], health["data_source"]) == ("ok", "simulated")
    assert client.get("/me", headers=HOSPITAL).json() == {
        "user_id": "hana",
        "groups": ["hospital_staff"],
    }
    centre = client.get("/reference/centres", headers=BANK).json()["items"][0]
    assert centre["slots"] == ["08:00-10:00", "10:00-12:00", "13:00-15:00"]
    assert len(client.get("/reference/areas", headers=BANK).json()["items"]) == 11


def test_unexpected_error_hides_details(client, deps, monkeypatch) -> None:
    def broken(*args, **kwargs):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(type(deps.repos.requests), "list", broken)
    response = client.get("/requests", headers=BANK)
    assert _error(response) == (500, "INTERNAL")
    assert "secret detail" not in response.text


def test_cors_allows_only_the_dashboard(client) -> None:
    for origin, allowed in (("http://localhost:5173", True), ("https://evil.example", False)):
        response = client.options(
            "/requests",
            headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
        )
        assert (response.headers.get("access-control-allow-origin") == origin) is allowed
