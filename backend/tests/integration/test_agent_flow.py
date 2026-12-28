"""The agent from first wake-up to the end of a request, in simulated time."""

from datetime import timedelta

import pytest

from app.adapters.local.local_scheduler import run_due_jobs
from app.agent import tools
from app.agent.policy import wake_up
from app.bot.templates import t
from app.domain.enums import BookingStatus, ContactRole, RequestStatus, Urgency
from app.services import recruitment
from app.services.recruitment import CreateRequest
from app.services.wakeups import make_job
from tests.helpers import RID, STAFF, add_donor, add_request, booking_of, contact_of, queued_steps


@pytest.fixture
def run(deps, clock):
    """Advance the clock and run what is due: ``run(minutes=30)``."""

    def advance(minutes: float = 0) -> None:
        clock.advance(minutes=minutes)
        run_due_jobs(deps.scheduler, clock.now(), lambda job: wake_up(job, deps))

    return advance


def _create(deps, clock, urgency=Urgency.URGENT, units=4, hours=29):
    return recruitment.create_request(
        CreateRequest(
            blood_type="O-",
            units_needed=units,
            deadline=clock.now() + timedelta(hours=hours),
            centre_id="bole_centre",
            urgency=urgency,
        ),
        STAFF,
        deps,
    ).request_id


def _actions(deps, request_id) -> list[str]:
    return [d.action for d in deps.repos.decisions.for_request(request_id)]


def _status(deps, request_id) -> RequestStatus:
    return deps.repos.requests.get(request_id).status


def _answer_yes(donor_chat, chat_id, request_id, slot="1000") -> None:
    donor = donor_chat(chat_id)
    donor.tap(f"ans:yes:{request_id}")
    donor.tap(f"slot:{request_id}:{slot}")


def test_urgent_request_from_proposal_to_reconfirmation(
    deps, clock, messenger, donor_chat, run
) -> None:
    for chat_id in range(1, 16):
        add_donor(deps, chat_id)
    rid = _create(deps, clock)
    run()
    request = deps.repos.requests.get(rid)
    assert request.status == RequestStatus.AWAITING_APPROVAL
    proposed = [entry["donor_id"] for entry in request.proposed_wave]
    assert len(proposed) >= 8
    assert messenger.sent == []
    assert _actions(deps, rid) == ["propose"]

    # A check before approval must not send anything.
    wake_up(make_job(rid, "check", clock.now()), deps)
    assert messenger.sent == []

    recruitment.approve_request(rid, STAFF, deps)
    run()
    invited = {c.donor_id for c in deps.repos.contacts.for_request(rid)}
    assert invited == set(proposed)
    assert deps.repos.requests.get(rid).proposed_wave is None

    for donor_id in proposed[:8]:
        _answer_yes(donor_chat, int(donor_id[3:]), rid)
    run(minutes=1)
    assert _status(deps, rid) == RequestStatus.BOOKED
    assert len(deps.repos.bookings.for_request(rid)) == 8
    assert _actions(deps, rid) == ["propose", "send_wave", "book"]

    # 18:00 the day before: every booked donor is asked again.
    run(minutes=7 * 60)
    assert _actions(deps, rid)[-1] == "reconfirm"
    first, second = (int(donor_id[3:]) for donor_id in proposed[:2])
    assert messenger.last_buttons(first) == [f"rc:yes:{rid}", f"rc:no:{rid}"]
    donor_chat(first).tap(f"rc:yes:{rid}")
    late = int(proposed[8][3:]) if len(proposed) > 8 else None
    if late:
        _answer_yes(donor_chat, late, rid)
        donor_chat(second).tap(f"rc:no:{rid}")
        assert contact_of(deps, late, rid).role == ContactRole.PRIMARY

    run(minutes=3 * 60)
    last = deps.repos.decisions.for_request(rid)[-1]
    assert (last.action, last.facts["topic"]) == ("notify_staff", "unreconfirmed")
    assert booking_of(deps, first, rid).status == BookingStatus.RECONFIRMED
    assert _status(deps, rid) == RequestStatus.BOOKED


def test_approved_donor_who_stopped_is_not_invited(deps, clock, messenger, donor_chat, run) -> None:
    for chat_id in range(1, 9):
        add_donor(deps, chat_id)
    rid = _create(deps, clock)
    run()
    donor_chat(1).text("STOP")
    recruitment.approve_request(rid, STAFF, deps)
    run()
    assert len(deps.repos.contacts.for_request(rid)) == 7
    assert messenger.last_text(1) == t("stopped")


def test_normal_request_waits_for_open_replies(deps, clock, messenger, run) -> None:
    for chat_id in range(1, 81):
        add_donor(deps, chat_id, area_id="kirkos")  # baseline score below 1
    rid = _create(deps, clock, urgency=Urgency.NORMAL)
    assert _status(deps, rid) == RequestStatus.RECRUITING
    run()
    first_wave = len(messenger.sent)
    assert first_wave >= 5
    run(minutes=119)
    assert len(messenger.sent) == first_wave
    run(minutes=1)  # nobody answered, but the replies are still expected
    assert len(messenger.sent) == first_wave
    assert _actions(deps, rid) == ["send_wave", "wait"]
    run(minutes=121)  # outside the 4 hour response window
    assert len(messenger.sent) > first_wave
    assert deps.repos.requests.get(rid).current_wave == 2


def test_an_answer_does_not_start_a_new_wave_early(deps, clock, donor_chat, messenger, run) -> None:
    for chat_id in range(1, 41):
        add_donor(deps, chat_id, area_id="akaky_kaliti")
    rid = _create(deps, clock, urgency=Urgency.NORMAL)
    run()
    invited = [int(c.donor_id[3:]) for c in deps.repos.contacts.for_request(rid)]
    _answer_yes(donor_chat, invited[0], rid)
    run(minutes=1)
    assert len(deps.repos.contacts.for_request(rid)) == len(invited)
    assert deps.repos.requests.get(rid).current_wave == 1
    assert "check" in queued_steps(deps, rid, within=timedelta(minutes=120))


def test_search_area_grows_until_donors_are_found(deps, clock, messenger, run) -> None:
    for chat_id in range(1, 4):
        add_donor(deps, chat_id, area_id="akaky_kaliti")  # 9 km from the centre
    rid = _create(deps, clock, urgency=Urgency.NORMAL)
    run()
    assert _actions(deps, rid) == ["widen_area", "send_wave"]
    assert deps.repos.requests.get(rid).search_radius_level == 1
    assert len(messenger.sent) == 3


def test_nobody_left_is_reported_once(deps, clock, run) -> None:
    rid = _create(deps, clock, urgency=Urgency.NORMAL)
    run()
    for _ in range(5):
        run(minutes=120)
    assert _actions(deps, rid) == ["widen_area"] * 3 + ["notify_staff"]
    assert deps.repos.decisions.for_request(rid)[-1].facts["topic"] == "no_candidates"


def test_escalation_and_deadline(deps, clock, messenger, run) -> None:
    for chat_id in range(1, 6):
        add_donor(deps, chat_id)
    rid = _create(deps, clock, hours=2.5)
    run()
    recruitment.approve_request(rid, STAFF, deps)
    for _ in range(8):
        run(minutes=30)
    actions = _actions(deps, rid)
    assert actions.count("escalate") == 1
    assert _status(deps, rid) == RequestStatus.ESCALATED
    topics = [d.facts.get("topic") for d in deps.repos.decisions.for_request(rid)]
    assert topics.count("deadline_passed") == 1
    assert queued_steps(deps, rid, within=timedelta(days=30)) == []

    add_donor(deps, 99)
    sent = len(messenger.sent)
    wake_up(make_job(rid, "check", clock.now()), deps)
    assert len(messenger.sent) == sent


def test_repeated_wake_ups_have_one_effect(deps, clock, messenger, donor_chat) -> None:
    for chat_id in range(1, 9):
        add_donor(deps, chat_id)
    add_request(deps, confirm_target=4)
    job = make_job(RID, "check", clock.now())
    for _ in range(3):
        wake_up(job, deps)
    assert deps.repos.requests.get(RID).current_wave == 1
    invited = [int(c.donor_id[3:]) for c in deps.repos.contacts.for_request(RID)]
    assert len(messenger.sent) == len(invited)
    for chat_id in invited[:4]:
        _answer_yes(donor_chat, chat_id, RID)
    for _ in range(3):
        wake_up(job, deps)
    assert len(deps.repos.bookings.for_request(RID)) == 4
    assert _actions(deps, RID).count("book") == 1


def test_cancellation_without_standby_reopens_the_request(
    deps, clock, donor_chat, messenger, run
) -> None:
    for chat_id in range(1, 6):
        add_donor(deps, chat_id)
    add_request(deps, confirm_target=4)
    wake_up(make_job(RID, "check", clock.now()), deps)
    for chat_id in range(1, 5):
        _answer_yes(donor_chat, chat_id, RID)
    run()
    assert _status(deps, RID) == RequestStatus.BOOKED

    add_donor(deps, 20)
    donor_chat(5).tap(f"ans:no:{RID}")
    donor_chat(1).tap(f"ans:no:{RID}")
    run(minutes=1)
    assert _status(deps, RID) == RequestStatus.RECRUITING
    assert "reopen" in _actions(deps, RID)
    assert contact_of(deps, 20) is not None  # a new donor was invited
    _answer_yes(donor_chat, 20, RID)
    run(minutes=1)
    assert _status(deps, RID) == RequestStatus.BOOKED


def test_cancelled_request_stops_everything(deps, clock, messenger, donor_chat, run) -> None:
    for chat_id in range(1, 9):
        add_donor(deps, chat_id)
    add_request(deps, confirm_target=4)
    wake_up(make_job(RID, "check", clock.now()), deps)
    for chat_id in range(1, 5):
        _answer_yes(donor_chat, chat_id, RID)
    run()
    recruitment.cancel_request(RID, STAFF, "not needed", deps)
    assert messenger.last_text(1) == t("request_cancelled")
    assert booking_of(deps, 1).status == BookingStatus.CANCELLED
    sent = len(messenger.sent)
    for _ in range(5):
        run(minutes=600)
    wake_up(make_job(RID, "reconfirm", clock.now()), deps)
    assert len(messenger.sent) == sent


def test_error_is_logged_and_retried_then_staff_take_over(
    deps, clock, monkeypatch, run, caplog
) -> None:
    add_donor(deps, 1)
    add_request(deps)

    def broken(*args) -> None:
        raise RuntimeError("Private detail")

    monkeypatch.setattr(tools, "rank_donors", broken)
    wake_up(make_job(RID, "check", clock.now()), deps)
    assert _actions(deps, RID) == ["error"]
    assert "Private detail" not in deps.repos.decisions.for_request(RID)[0].model_dump_json()
    for _ in range(4):
        run(minutes=5)
    assert _actions(deps, RID) == ["error", "error", "error", "notify_staff"]
    assert queued_steps(deps, within=timedelta(days=9)) == []

    monkeypatch.undo()
    wake_up(make_job(RID, "check", clock.now()), deps)
    assert _actions(deps, RID)[-1] == "send_wave"


def test_unknown_request_is_ignored(deps, clock) -> None:
    wake_up(make_job("r-missing", "check", clock.now()), deps)


def test_failed_trigger_falls_back_to_the_scheduler(deps, clock) -> None:
    class Broken:
        def trigger(self, job) -> None:
            raise ConnectionError

    deps.agent_trigger = Broken()
    rid = _create(deps, clock)
    assert queued_steps(deps, rid) == ["propose"]
