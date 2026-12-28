"""The whole local system in one story, from registration to recommendations.

Donors use the bot, staff use the API, and the agent runs from the scheduler,
as in the real local setup. Only time and Telegram are simulated.
"""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.adapters.local.local_scheduler import run_due_jobs
from app.agent.policy import wake_up
from app.api.deps import get_deps
from app.api.main import create_app
from app.bot.templates import t
from tests.helpers import add_campaign_model, add_donor

pytest.importorskip("sklearn", reason="the learning step needs learning/requirements.txt")

BANK = {"X-Dev-User": "alice:bank_staff"}
HOSPITAL = {"X-Dev-User": "hana:hospital_staff"}


@pytest.fixture
def staff(deps):
    app = create_app()
    app.dependency_overrides[get_deps] = lambda: deps
    client = TestClient(app)

    def call(method: str, path: str, body: dict | None = None, user=BANK, expect: int = 200):
        response = client.request(method, path, json=body, headers=user)
        assert response.status_code == expect, response.text
        return response.json()

    return call


@pytest.fixture
def pass_time(deps, clock):
    def advance(**time) -> None:
        end = clock.now() + timedelta(**time)
        while (due := deps.scheduler.next_run_at()) and due <= end:
            clock.set(max(due, clock.now()))
            run_due_jobs(deps.scheduler, clock.now(), lambda job: wake_up(job, deps))
        clock.set(end)

    return advance


def test_full_flow(deps, clock, messenger, donor_chat, staff, pass_time) -> None:
    # 1. Donors register in the bot. One of them has the wrong blood type.
    for chat_id in range(1, 10):
        donor_chat(chat_id).register(phone=f"+2519000000{chat_id:02d}")
    donor_chat(50).register(blood_type="A+", phone="+251900000050")
    # Donors in another area bring the total high enough for a campaign.
    for chat_id in range(60, 66):
        add_donor(deps, chat_id, area_id="yeka")

    # 2. A hospital creates an urgent request. Nobody is contacted before approval.
    request = staff(
        "POST",
        "/requests",
        {
            "blood_type": "O-",
            "units_needed": 4,
            "deadline": (clock.now() + timedelta(hours=29)).isoformat(),
            "centre_id": "bole_centre",
            "urgency": "urgent",
        },
        user=HOSPITAL,
        expect=201,
    )
    rid = request["request_id"]
    assert request["confirm_target"] == 8
    before = len(messenger.sent)
    pass_time(seconds=1)
    proposal = staff("GET", f"/requests/{rid}/proposed-wave")
    assert len(proposal["donors"]) >= 8
    assert len(messenger.sent) == before
    staff("POST", f"/requests/{rid}/approve", user=HOSPITAL, expect=403)

    # 3. Staff approve, and exactly the proposed donors get a message.
    staff("POST", f"/requests/{rid}/approve")
    pass_time(seconds=1)
    invited = [int(donor["donor_id"][3:]) for donor in proposal["donors"]]
    assert {message["chat_id"] for message in messenger.sent[before:]} == set(invited)
    assert 50 not in invited

    # 4. Donors answer: seven with buttons, one with text, one unclear.
    for chat_id in invited[:7]:
        donor_chat(chat_id).tap(f"ans:yes:{rid}")
        donor_chat(chat_id).tap(f"slot:{rid}:1000")
    typed, unclear = invited[7], invited[8]
    donor_chat(typed).text("ewo")
    donor_chat(typed).tap(f"slot:{rid}:0800")
    pass_time(minutes=1)
    assert staff("GET", f"/requests/{rid}")["status"] == "Booked"

    # 5. Staff read the unclear reply. The donor becomes standby.
    donor_chat(unclear).text("I must ask my boss first")
    assert staff("GET", "/unclear-replies")["items"][0]["donor_id"] == f"tg-{unclear}"
    staff("POST", f"/contacts/{rid}/tg-{unclear}/resolve", {"intent": "yes"})
    donor_chat(unclear).tap(f"slot:{rid}:1300")
    progress = staff("GET", f"/requests/{rid}/progress")
    assert (progress["confirmed"], progress["standby"]) == (8, 1)

    # 6. In the evening all are asked again. One cancels, the standby donor steps in.
    pass_time(hours=8)
    for chat_id in invited[1:8]:
        donor_chat(chat_id).tap(f"rc:yes:{rid}")
    donor_chat(invited[0]).tap(f"rc:no:{rid}")
    pass_time(minutes=5)
    bookings = {b["donor_id"]: b for b in staff("GET", f"/requests/{rid}/bookings")["items"]}
    assert bookings[f"tg-{invited[0]}"]["status"] == "cancelled"
    assert bookings[f"tg-{unclear}"]["role"] == "primary"
    actions = [d["action"] for d in staff("GET", f"/requests/{rid}/progress")["decisions"]]
    for action in ("propose", "send_wave", "book", "reconfirm", "promote_standby"):
        assert action in actions

    # 7. Staff record what happened. The request is complete.
    pass_time(hours=20)
    open_bookings = [b for b in bookings.values() if b["status"] != "cancelled"]
    outcomes = ["donated"] * 5 + ["deferred", "no_show", "donated"]
    for booking, outcome in zip(open_bookings, outcomes, strict=True):
        staff("POST", f"/bookings/{booking['booking_id']}/outcome", {"outcome": outcome})
    finished = staff("GET", f"/requests/{rid}")
    assert (finished["status"], finished["units_donated"]) == ("Completed", 6)

    # 8. A donor who gave blood is not invited again. STOP ends all contact.
    donated = int(open_bookings[0]["donor_id"][3:])
    donor_chat(65).text("STOP")
    assert messenger.last_text(65) == t("stopped")
    again = staff(
        "POST",
        "/requests",
        {
            "blood_type": "O-",
            "units_needed": 3,
            "deadline": (clock.now() + timedelta(hours=30)).isoformat(),
            "centre_id": "bole_centre",
            "urgency": "normal",
            "cooldown_override": True,
        },
        expect=201,
    )
    pass_time(hours=6)
    contacted = {c.donor_id for c in deps.repos.contacts.for_request(again["request_id"])}
    assert contacted
    assert not contacted & {f"tg-{donated}", "tg-65", "tg-50"}
    staff("POST", f"/requests/{again['request_id']}/cancel", {"reason": "test"})

    # 9. The learning job runs. With one finished request it refuses to train,
    #    so the campaign model of an earlier run stays in use.
    add_campaign_model(deps)
    pass_time(days=7)
    staff("POST", "/model/retrain", expect=202)
    report = deps.model_store.load("report")
    assert any(reason.startswith("showup") for reason in report["skipped"])
    assert report["forecasts_written"] == 8

    # 10. More O- was requested (7) than donated (6), so a campaign is recommended.
    recommendations = staff("GET", "/campaigns")["items"]
    assert recommendations and recommendations[0]["blood_type"] == "O-"
    assert recommendations[0]["method"] == "m2_model"
    path = f"/campaigns/{recommendations[0]['rec_id']}"
    staff("POST", f"{path}/decision", {"decision": "accept"})
    pass_time(days=14)
    done = staff("POST", f"{path}/result", {"actual_donations": 3})
    assert done["status"] == "done"
    assert deps.repos.campaigns.all()[0].donations == 3
