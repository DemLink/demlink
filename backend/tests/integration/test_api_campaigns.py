"""Campaign recommendations through the API."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_deps
from app.api.main import create_app
from app.ml.campaign_model import CAMPAIGN_FEATURES
from app.services import campaigns as service
from app.services.campaign_features import CampaignContext
from tests.helpers import add_campaign_model, add_donor, add_request

BANK = {"X-Dev-User": "alice:bank_staff"}
HOSPITAL = {"X-Dev-User": "hana:hospital_staff"}
NEXT_WEEK = "2026-W53"


@pytest.fixture
def client(deps, clock):
    """O- is short. Bole has 12 donors, Yeka 7 and Arada only 4."""
    add_request(deps, created_at=clock.now() - timedelta(weeks=1), units_needed=8)
    chat_id = 0
    for area_id, count in (("bole", 12), ("yeka", 7), ("arada", 4)):
        for _ in range(count):
            chat_id += 1
            add_donor(deps, chat_id, area_id=area_id)
    app = create_app()
    app.dependency_overrides[get_deps] = lambda: deps
    return TestClient(app)


def _generate(client) -> list[dict]:
    response = client.post("/campaigns/generate", headers=BANK)
    assert response.status_code == 200
    return response.json()["items"]


def test_no_model_is_said_openly(client, deps) -> None:
    """The rules must never step in for a missing or outdated model."""
    for setup in (lambda: None, lambda: add_campaign_model(deps, features=["old"])):
        setup()
        response = client.post("/campaigns/generate", headers=BANK)
        assert response.status_code == 409
        assert response.json()["detail"] == "No campaign model is trained yet"
        assert client.get("/campaigns", headers=BANK).json()["items"] == []


def test_without_a_model_earlier_proposals_stay(client, deps) -> None:
    add_campaign_model(deps)
    items = _generate(client)
    add_campaign_model(deps, features=["old"])
    assert client.post("/campaigns/generate", headers=BANK).status_code == 409
    assert client.get("/campaigns", headers=BANK).json()["items"] == items


def test_recommendations_come_from_the_model(client, deps) -> None:
    add_campaign_model(deps, metrics={"promoted": False})  # weaker than the rules, still used
    items = _generate(client)
    # The model prefers yeka, the rule score bole. Arada has too few donors.
    assert [i["area_id"] for i in items] == ["yeka", "bole"]
    assert items[0]["rule_score"] < items[1]["rule_score"]
    assert {i["method"] for i in items} == {"m2_model"}
    first = items[0]
    assert (first["rec_id"], first["status"]) == (f"c-{NEXT_WEEK}-O--yeka", "proposed")
    assert first["suggested_date"] == "2027-01-02"  # a weekend day
    assert first["donors_registered"] == 7
    assert first["expected_donors"] == 4.5  # exp(2 - 0.1 * 7 + 0.2)
    assert set(first["factors"]) == {
        "donor_supply",
        "past_turnout_rate",
        "engagement",
        "campaign_recency",
        "availability",
    }
    assert first["reason"].startswith("7 O- donors live in Yeka. About 4 are expected")
    assert first["reason"].endswith("Main reasons: weekend campaigns bring more donors.")
    assert "features" not in first
    assert client.get("/campaigns", headers=BANK).json()["items"] == items


def test_rule_facts_are_not_given_as_reasons_of_the_model(client, deps) -> None:
    add_campaign_model(deps, coef=[0.0] * len(CAMPAIGN_FEATURES))
    reason = next(i for i in _generate(client) if i["area_id"] == "bole")["reason"]
    assert "Main reasons" not in reason
    assert "About the area: 12 donors there may donate now" in reason


def test_decision_and_result(client, deps, clock) -> None:
    add_campaign_model(deps)
    rec_id = _generate(client)[0]["rec_id"]
    url = f"/campaigns/{rec_id}"
    early = client.post(f"{url}/result", json={"actual_donations": 3}, headers=BANK)
    assert early.status_code == 409
    body = {"decision": "accept", "location": "Bole Medhanialem hall"}
    accepted = client.post(f"{url}/decision", json=body, headers=BANK).json()
    assert (accepted["status"], accepted["location"]) == ("accepted", "Bole Medhanialem hall")
    assert client.post(f"{url}/decision", json=body, headers=BANK).status_code == 409

    # A new calculation keeps the accepted one.
    assert rec_id not in [i["rec_id"] for i in _generate(client)]
    assert deps.repos.recommendations.get(rec_id).status == "accepted"

    too_soon = client.post(f"{url}/result", json={"actual_donations": 3}, headers=BANK)
    assert too_soon.status_code == 409
    clock.advance(minutes=60 * 24 * 12)
    done = client.post(f"{url}/result", json={"actual_donations": 3}, headers=BANK).json()
    assert (done["status"], done["actual_donations"]) == ("done", 3)
    row = deps.repos.campaigns.all()[-1]
    assert (row.source, row.donations) == (f"recommendation:{rec_id}", 3)
    assert set(CAMPAIGN_FEATURES) < set(row.features)
    assert (
        client.post(f"{url}/result", json={"actual_donations": 3}, headers=BANK).status_code == 409
    )
    assert client.get(f"/campaigns?week={NEXT_WEEK}&status=done", headers=BANK).json()["items"]


def test_rejected_stays_rejected(client, deps) -> None:
    add_campaign_model(deps)
    rec_id = _generate(client)[0]["rec_id"]
    url = f"/campaigns/{rec_id}/decision"
    assert client.post(url, json={"decision": "reject"}, headers=HOSPITAL).status_code == 403
    rejected = client.post(url, json={"decision": "reject"}, headers=BANK).json()
    assert rejected["status"] == "rejected"
    assert client.post(url, json={"decision": "accept"}, headers=BANK).status_code == 409
    assert rec_id not in [i["rec_id"] for i in _generate(client)]
    saved = deps.repos.recommendations.get(rec_id)
    assert (saved.status, saved.decided_by) == ("rejected", "alice")
    assert saved.decided_at is not None


def test_errors_and_roles(client, deps) -> None:
    add_campaign_model(deps)
    decision = {"decision": "accept"}
    assert client.post("/campaigns/c-x/decision", json=decision, headers=BANK).status_code == 404
    rec_id = _generate(client)[0]["rec_id"]
    for body in ({"decision": "maybe"}, {}, {"decision": "accept", "x": 1}):
        response = client.post(f"/campaigns/{rec_id}/decision", json=body, headers=BANK)
        assert response.status_code == 400
    result = client.post(f"/campaigns/{rec_id}/result", json={"actual_donations": -1}, headers=BANK)
    assert result.status_code == 400
    assert client.get("/campaigns?week=soon", headers=BANK).status_code == 400
    old = client.post("/campaigns/generate", json={"week": "2026-W10"}, headers=BANK)
    assert old.status_code == 400
    assert client.get("/campaigns", headers=HOSPITAL).status_code == 403
    assert client.post("/campaigns/generate", headers=HOSPITAL).status_code == 403


def test_no_shortage_no_recommendation(deps) -> None:
    add_campaign_model(deps)
    for chat_id in range(1, 12):
        add_donor(deps, chat_id)
    assert service.recommend(NEXT_WEEK, deps) == []


def test_ineligible_donors_do_not_count(client, deps, clock) -> None:
    donor = deps.repos.donors.get("tg-1")
    for update in (
        {"opted_in": False},
        {"last_donation_date": clock.now().date() - timedelta(days=30)},
        {"reachable": False},
    ):
        deps.repos.donors.put(donor.model_copy(update=update))
        ctx: CampaignContext = service.load_context(deps)
        assert len(ctx.eligible("bole", ["O-"])) == 11
    # A recent message does not matter for a campaign.
    deps.repos.donors.put(donor.model_copy(update={"last_contacted_at": clock.now()}))
    assert len(service.load_context(deps).eligible("bole", ["O-"])) == 12
