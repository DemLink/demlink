"""Staff API for unclear replies, bookings and outcomes."""

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_deps
from app.api.main import create_app
from app.services import booking
from tests.helpers import RID, add_contact, add_donor, add_request, add_yes

BANK = {"X-Dev-User": "alice:bank_staff"}


@pytest.fixture
def client(deps):
    app = create_app()
    app.dependency_overrides[get_deps] = lambda: deps
    return TestClient(app)


def test_unclear_reply_from_message_to_resolution(client, deps, donor_chat, messenger) -> None:
    add_request(deps)
    add_donor(deps, 1)
    add_contact(deps, 1)
    donor_chat(1).text("maybe, my sister is ill")
    items = client.get("/unclear-replies", headers=BANK).json()["items"]
    assert len(items) == 1
    assert items[0]["reply_text"] == "maybe, my sister is ill"
    assert items[0]["display_name"] == "Donor N."
    assert items[0]["interpretation"]["intent"] == "unclear"

    url = f"/contacts/{RID}/tg-1/resolve"
    assert client.post(url, json={"intent": "later"}, headers=BANK).status_code == 400
    response = client.post(url, json={"intent": "yes"}, headers=BANK)
    assert response.json() == {
        "request_id": RID,
        "donor_id": "tg-1",
        "intent": "yes",
        "needs_staff_review": False,
    }
    assert messenger.last_buttons(1)[0].startswith("slot:")
    assert client.get("/unclear-replies", headers=BANK).json()["items"] == []
    assert client.post(url, json={"intent": "yes"}, headers=BANK).status_code == 409
    missing = client.post(f"/contacts/{RID}/tg-9/resolve", json={"intent": "yes"}, headers=BANK)
    assert missing.status_code == 404


def test_unclear_replies_of_closed_requests_are_hidden(client, deps, clock) -> None:
    add_request(deps)
    add_donor(deps, 1)
    add_contact(deps, 1, needs_staff_review=True)
    clock.advance(minutes=60 * 48)
    assert client.get("/unclear-replies", headers=BANK).json()["items"] == []


def test_bookings_and_outcomes(client, deps) -> None:
    add_request(deps, confirm_target=4)
    for chat_id in range(1, 6):
        add_yes(deps, chat_id, chat_id)
    booking.assign_roles(RID, deps)
    items = client.get(f"/requests/{RID}/bookings", headers=BANK).json()["items"]
    assert len(items) == 4
    assert {i["role"] for i in items} == {"primary"}
    assert items[0]["display_name"] == "Donor N."

    url = f"/bookings/{items[0]['booking_id']}/outcome"
    saved = client.post(url, json={"outcome": "donated"}, headers=BANK).json()
    assert saved["status"] == "donated"
    assert client.post(url, json={"outcome": "no_show"}, headers=BANK).status_code == 409
    assert client.post(url, json={"outcome": "booked"}, headers=BANK).status_code == 400
    unknown = client.post("/bookings/b-x/outcome", json={"outcome": "donated"}, headers=BANK)
    assert unknown.status_code == 404
    assert client.get(f"/requests/{RID}", headers=BANK).json()["units_donated"] == 1


def test_outcome_of_a_cancelled_booking(client, deps, donor_chat) -> None:
    add_request(deps, confirm_target=4)
    add_yes(deps, 1, 1)
    booking.assign_roles(RID, deps)
    donor_chat(1).tap(f"ans:no:{RID}")
    response = client.post(
        f"/bookings/b-{RID}-tg-1/outcome", json={"outcome": "donated"}, headers=BANK
    )
    assert response.status_code == 409
