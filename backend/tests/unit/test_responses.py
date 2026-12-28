"""Donor answers through buttons and typed text."""

from datetime import timedelta

import pytest

from app.bot.templates import t
from app.domain.enums import (
    AnswerSource,
    BookingStatus,
    ContactRole,
    Intent,
    RequestStatus,
)
from app.domain.errors import InvalidState, NotFound
from app.services import booking
from app.services.responses import resolve_unclear
from tests.fakes import FakeLLM
from tests.helpers import (
    RID,
    STAFF,
    add_contact,
    add_donor,
    add_request,
    add_yes,
    booking_of,
    contact_of,
    queued_steps,
)

YES, NO = f"ans:yes:{RID}", f"ans:no:{RID}"


@pytest.fixture
def invited(deps, donor_chat):
    """A recruiting request and donor 1, who was just invited."""
    add_request(deps)
    add_donor(deps, 1)
    add_contact(deps, 1)
    return donor_chat(1)


def _set_status(deps, status: RequestStatus) -> None:
    request = deps.repos.requests.get(RID)
    deps.repos.requests.update(
        request.model_copy(update={"status": status}), expected_version=request.version
    )


def test_yes_then_slot(deps, invited, messenger) -> None:
    invited.tap(YES)
    assert contact_of(deps, 1).intent == Intent.YES
    assert contact_of(deps, 1).role == ContactRole.NONE
    assert messenger.last_buttons(1) == [f"slot:{RID}:{s}" for s in ("0800", "1000", "1300")]
    assert queued_steps(deps) == []

    invited.tap(f"slot:{RID}:1000")
    contact = contact_of(deps, 1)
    assert contact.chosen_slot.isoformat() == "2026-12-23T07:00:00+00:00"
    assert "Wed 23 Dec, 10:00 at Bole Centre" in messenger.last_text(1)
    assert queued_steps(deps) == ["check"]
    assert deps.repos.bookings.all() == []  # only the agent gives roles


def test_repeated_taps_change_nothing(deps, invited, messenger) -> None:
    invited.tap(YES)
    invited.tap(YES)
    assert len(contact_of(deps, 1).reply_history) == 1
    invited.tap(f"slot:{RID}:1000")
    before = contact_of(deps, 1)
    invited.tap(f"slot:{RID}:1000")
    invited.tap(YES)
    assert contact_of(deps, 1) == before
    assert "10:00" in messenger.last_text(1)


def test_slots_after_the_deadline_are_not_offered(deps, donor_chat, messenger, clock) -> None:
    add_request(deps, deadline=clock.now().replace(hour=9) + timedelta(days=1))  # 12:00 local
    add_donor(deps, 1)
    add_contact(deps, 1)
    donor = donor_chat(1)
    donor.tap(YES)
    assert messenger.last_buttons(1) == [f"slot:{RID}:0800", f"slot:{RID}:1000"]
    donor.tap(f"slot:{RID}:1300")
    assert contact_of(deps, 1).chosen_slot is None
    assert messenger.to(1)[-2]["text"] == t("bad_input")


def test_early_deadline_uses_the_day_before(deps, donor_chat, messenger, clock) -> None:
    add_request(deps, deadline=clock.now().replace(hour=4) + timedelta(days=1))  # 07:00 local
    add_donor(deps, 1)
    add_contact(deps, 1)
    donor_chat(1).tap(YES)
    assert "Tue 22 Dec" in messenger.last_text(1)
    # It is 11:00: the first slot is over, the second one is still running.
    assert messenger.last_buttons(1) == [f"slot:{RID}:1000", f"slot:{RID}:1300"]


@pytest.mark.parametrize("data", [f"slot:{RID}:1000", f"slot:{RID}:99", "ans:maybe:r-1", "rc:yes:"])
def test_buttons_that_make_no_sense(deps, invited, messenger, data) -> None:
    before = contact_of(deps, 1)
    invited.tap(data)
    assert contact_of(deps, 1) == before
    assert messenger.last_text(1) == t("bad_input")


def test_no_and_changed_answer(deps, invited, messenger) -> None:
    invited.tap(NO)
    assert contact_of(deps, 1).intent == Intent.NO
    assert messenger.last_text(1) == t("no_thanks")
    invited.tap(YES)
    invited.tap(NO)
    contact = contact_of(deps, 1)
    assert (contact.intent, contact.role) == (Intent.NO, ContactRole.NONE)
    assert [e["intent"] for e in contact.reply_history] == ["no", "yes", "no"]


def test_button_of_another_donors_request(deps, invited, donor_chat, messenger) -> None:
    add_donor(deps, 2)
    donor_chat(2).tap(YES)
    assert messenger.last_text(2) == t("no_open_request")
    assert contact_of(deps, 1).intent == Intent.NONE


def _booked_with_standby(deps) -> None:
    add_request(deps, confirm_target=4)
    for chat_id in range(1, 6):
        add_yes(deps, chat_id, chat_id)
    booking.assign_roles(RID, deps)
    _set_status(deps, RequestStatus.BOOKED)


@pytest.mark.parametrize("button", [NO, f"rc:no:{RID}"])
def test_primary_cancels_and_standby_takes_over(deps, donor_chat, messenger, button) -> None:
    _booked_with_standby(deps)
    assert contact_of(deps, 5).role == ContactRole.STANDBY
    donor_chat(1).tap(button)
    assert booking_of(deps, 1).status == BookingStatus.CANCELLED
    assert contact_of(deps, 1).role == ContactRole.NONE
    assert contact_of(deps, 5).role == ContactRole.PRIMARY
    assert messenger.last_text(1) == t("booking_cancelled")
    assert queued_steps(deps) == []

    donor_chat(2).tap(button)  # nobody is left on the standby list
    assert queued_steps(deps) == ["promote"]


def test_cancelled_donor_can_come_back(deps, donor_chat) -> None:
    _booked_with_standby(deps)
    donor_chat(1).tap(NO)
    donor_chat(2).tap(NO)
    _set_status(deps, RequestStatus.RECRUITING)
    donor_chat(1).tap(YES)
    donor_chat(1).tap(f"slot:{RID}:0800")
    booking.assign_roles(RID, deps)
    again = booking_of(deps, 1)
    assert again.status == BookingStatus.BOOKED
    assert again.slot_time == contact_of(deps, 1).chosen_slot


def test_reconfirm_yes(deps, donor_chat, messenger) -> None:
    _booked_with_standby(deps)
    donor_chat(1).tap(f"rc:yes:{RID}")
    assert booking_of(deps, 1).status == BookingStatus.RECONFIRMED
    assert "see you on" in messenger.last_text(1)
    donor_chat(5).tap(f"rc:yes:{RID}")  # standby, has no booking
    assert messenger.last_text(5) == t("no_open_request")


def test_primary_can_move_to_another_slot(deps, donor_chat) -> None:
    _booked_with_standby(deps)
    donor_chat(1).tap(f"slot:{RID}:1300")
    assert booking_of(deps, 1).slot_time == contact_of(deps, 1).chosen_slot
    assert booking_of(deps, 1).slot_time.hour == 10


def test_late_yes_becomes_standby(deps, invited, messenger) -> None:
    _set_status(deps, RequestStatus.BOOKED)
    invited.tap(YES)
    assert contact_of(deps, 1).role == ContactRole.STANDBY
    assert messenger.last_text(1) == t("standby_notice")


def test_slot_chosen_after_booked_becomes_standby(deps, invited, messenger) -> None:
    invited.tap(YES)
    _set_status(deps, RequestStatus.BOOKED)
    invited.tap(f"slot:{RID}:1000")
    contact = contact_of(deps, 1)
    assert (contact.role, contact.chosen_slot.hour) == (ContactRole.STANDBY, 7)
    assert messenger.last_text(1) == t("standby_notice")


@pytest.mark.parametrize("status", [RequestStatus.COMPLETED, RequestStatus.CANCELLED, None])
def test_closed_request(deps, invited, messenger, clock, status) -> None:
    before = contact_of(deps, 1)
    if status:
        _set_status(deps, status)
    else:
        clock.advance(minutes=60 * 48)  # the deadline passed
    invited.tap(YES)
    assert messenger.last_text(1) == t("request_closed")
    assert contact_of(deps, 1) == before


def test_answer_after_the_outcome_changes_nothing(deps, donor_chat, messenger) -> None:
    _booked_with_standby(deps)
    booking.record_outcome(f"b-{RID}-tg-1", "donated", STAFF, deps)
    donor_chat(1).tap(NO)
    assert booking_of(deps, 1).status == BookingStatus.DONATED
    assert contact_of(deps, 1).intent == Intent.YES
    assert messenger.last_text(1) == t("request_closed")


def test_failed_slot_question_keeps_the_yes(deps, invited, messenger) -> None:
    messenger.fail_for = {1}
    invited.tap(YES)
    assert contact_of(deps, 1).intent == Intent.YES
    messenger.fail_for = set()
    invited.tap(YES)
    assert messenger.last_buttons(1)


def test_stop_reminds_a_booked_donor(deps, donor_chat, messenger) -> None:
    _booked_with_standby(deps)
    donor_chat(1).text("STOP")
    assert "You still have a donation time on Wed 23 Dec, 10:00" in messenger.last_text(1)
    assert booking_of(deps, 1).status == BookingStatus.BOOKED


# --- typed replies ---


def test_typed_yes_and_no(deps, invited, messenger) -> None:
    invited.text("Yes, I will come")
    contact = contact_of(deps, 1)
    assert (contact.intent, contact.answer_source) == (Intent.YES, AnswerSource.TYPED)
    assert contact.reply_text == "Yes, I will come"
    assert messenger.last_buttons(1)
    add_donor(deps, 2)
    add_contact(deps, 2)


def test_typed_no(deps, invited, messenger) -> None:
    invited.text("no, I cannot")
    assert contact_of(deps, 1).intent == Intent.NO
    assert messenger.last_text(1) == t("no_thanks")


def test_typed_maybe_goes_to_staff(deps, invited, messenger) -> None:
    invited.text("maybe")
    contact = contact_of(deps, 1)
    assert (contact.intent, contact.needs_staff_review) == (Intent.UNCLEAR, True)
    assert messenger.last_text(1) == t("unclear_ack")
    invited.text("yes")
    assert contact_of(deps, 1).needs_staff_review is False
    assert contact_of(deps, 1).intent == Intent.YES


def test_time_preference_is_kept(deps, invited) -> None:
    deps.llm = FakeLLM(
        [
            '{"intent":"yes","preferred_time":"14:00","time_qualifier":"after",'
            '"language":"en","confidence":0.9}'
        ]
    )
    invited.text("yes but after 2 pm")
    contact = contact_of(deps, 1)
    assert contact.preferred_time_note == "after 14:00"
    assert contact.interpretation["source"] == "llm"
    assert contact.chosen_slot is None  # the donor still has to press a time


def test_later(deps, invited, messenger) -> None:
    deps.llm = FakeLLM(
        [
            '{"intent":"later","preferred_time":null,"time_qualifier":null,'
            '"language":"en","confidence":0.8}'
        ]
    )
    invited.text("next week please")
    assert contact_of(deps, 1).intent == Intent.LATER
    assert messenger.last_text(1) == t("later_thanks")


def test_typed_reply_belongs_to_the_newest_open_request(deps, invited, clock) -> None:
    clock.advance(minutes=30)
    add_request(deps, request_id="r-newer")
    add_contact(deps, 1, request_id="r-newer")
    invited.text("yes")
    assert contact_of(deps, 1, "r-newer").intent == Intent.YES
    assert contact_of(deps, 1).intent == Intent.NONE


def test_typed_reply_without_open_request(deps, donor_chat, messenger) -> None:
    add_donor(deps, 1)
    deps.llm = FakeLLM([])
    donor_chat(1).text("hello")
    assert messenger.last_text(1) == t("no_open_request")
    assert deps.llm.calls == []


def test_booked_donor_who_writes_is_shown_to_staff(deps, donor_chat, messenger) -> None:
    """A typed message never cancels a booking on its own."""
    _booked_with_standby(deps)
    donor_chat(1).text("sorry I cannot come")
    assert booking_of(deps, 1).status == BookingStatus.BOOKED
    assert contact_of(deps, 1).needs_staff_review is True
    assert messenger.last_text(1) == t("unclear_ack")
    resolve_unclear(RID, "tg-1", "no", STAFF, deps)
    assert booking_of(deps, 1).status == BookingStatus.CANCELLED
    assert contact_of(deps, 5).role == ContactRole.PRIMARY


def test_llm_calls_are_limited_per_hour(deps, invited, clock) -> None:
    deps.llm = FakeLLM()
    deps.config = deps.config.model_copy(update={"llm_max_calls_per_hour": 2})
    for text in ("hm", "hmm", "hmmm"):
        invited.text(text)
    assert len(deps.llm.calls) == 2
    clock.advance(minutes=61)
    invited.text("hm")
    assert len(deps.llm.calls) == 3


def test_resolve(deps, invited, messenger) -> None:
    invited.text("maybe")
    contact = resolve_unclear(RID, "tg-1", "yes", STAFF, deps)
    assert (contact.intent, contact.answer_source) == (Intent.YES, AnswerSource.STAFF)
    assert contact.needs_staff_review is False
    assert contact.reply_history[-1]["by"] == "alice"
    assert messenger.last_buttons(1)
    with pytest.raises(InvalidState):
        resolve_unclear(RID, "tg-1", "yes", STAFF, deps)
    with pytest.raises(NotFound):
        resolve_unclear(RID, "tg-99", "yes", STAFF, deps)
