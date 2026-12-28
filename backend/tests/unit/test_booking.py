"""Roles, bookings, promotion, reconfirmation and outcomes."""

from datetime import timedelta

import pytest

from app.bot.templates import t
from app.domain.enums import BookingStatus, ContactRole, Intent, RequestStatus
from app.domain.errors import InvalidState, NotFound, ValidationFailed
from app.services import booking
from tests.helpers import (
    RID,
    STAFF,
    add_donor,
    add_request,
    add_yes,
    booking_of,
    contact_of,
    queued_steps,
)


def _ten_yes(deps) -> None:
    add_request(deps)
    for chat_id in range(1, 11):
        add_yes(deps, chat_id, answered_minute=20 - chat_id)  # tg-10 answered first


def test_first_answers_become_primary(deps, messenger) -> None:
    _ten_yes(deps)
    result = booking.assign_roles(RID, deps)
    assert result.confirmed == 8
    assert result.new_primaries == [f"tg-{i}" for i in range(10, 2, -1)]
    assert set(result.new_standbys) == {"tg-1", "tg-2"}
    assert len(deps.repos.bookings.for_request(RID)) == 8
    assert messenger.last_text(1) == t("standby_notice")

    again = booking.assign_roles(RID, deps)
    assert (again.confirmed, again.new_primaries, again.new_standbys) == (8, [], [])
    assert len(deps.repos.bookings.for_request(RID)) == 8


def test_yes_without_time_or_after_stop_gets_no_role(deps) -> None:
    add_request(deps)
    add_yes(deps, 1, 1)
    add_yes(deps, 2, 2)
    deps.repos.contacts.put(contact_of(deps, 1).model_copy(update={"chosen_slot": None}))
    deps.repos.donors.put(deps.repos.donors.get("tg-2").model_copy(update={"opted_in": False}))
    assert booking.assign_roles(RID, deps).confirmed == 0


def test_promotion_picks_the_best_standby_once(deps, messenger) -> None:
    _ten_yes(deps)
    booking.assign_roles(RID, deps)
    contact = contact_of(deps, 1)
    deps.repos.contacts.put(contact.model_copy(update={"show_up_score": 0.9}))
    assert booking.promote_standby(RID, deps) is None  # the target is still met

    deps.repos.contacts.put(
        contact_of(deps, 5).model_copy(update={"role": ContactRole.NONE, "intent": Intent.NO})
    )
    promoted = booking.cancel_booking(booking_of(deps, 5), deps)
    assert promoted.donor_id == "tg-1"
    assert promoted.role == ContactRole.PRIMARY
    assert booking_of(deps, 5).status == BookingStatus.CANCELLED
    assert booking_of(deps, 1).status == BookingStatus.BOOKED
    assert "A place is free now" in messenger.last_text(1)
    assert messenger.last_buttons(1) == [f"rc:yes:{RID}", f"rc:no:{RID}"]
    assert booking.promote_standby(RID, deps) is None


def test_promotion_skips_unreachable_donors(deps, messenger) -> None:
    add_request(deps, confirm_target=4)
    for chat_id, score in ((1, 0.9), (2, 0.8), (3, 0.7)):
        add_yes(deps, chat_id, chat_id, role=ContactRole.STANDBY, show_up_score=score)
    messenger.blocked_for = {1}
    deps.repos.donors.put(deps.repos.donors.get("tg-2").model_copy(update={"opted_in": False}))
    assert booking.promote_standby(RID, deps).donor_id == "tg-3"
    assert booking_of(deps, 1).status == BookingStatus.CANCELLED
    assert contact_of(deps, 1).role == ContactRole.NONE


def test_standby_without_time_gets_the_free_slot(deps) -> None:
    request = add_request(deps, confirm_target=4)
    freed = request.deadline.replace(hour=10)  # 13:00 local
    add_yes(deps, 1, 1, role=ContactRole.STANDBY)
    deps.repos.contacts.put(contact_of(deps, 1).model_copy(update={"chosen_slot": None}))
    assert booking.promote_standby(RID, deps, freed_slot=freed).chosen_slot == freed


def test_no_promotion_without_standby_or_after_deadline(deps, clock) -> None:
    add_request(deps, confirm_target=4)
    assert booking.promote_standby(RID, deps) is None
    add_yes(deps, 1, 1, role=ContactRole.STANDBY)
    clock.advance(minutes=60 * 48)
    assert booking.promote_standby(RID, deps) is None


def test_reconfirmation_is_sent_once(deps, messenger) -> None:
    add_request(deps)
    for chat_id in (1, 2, 3):
        add_yes(deps, chat_id, chat_id)
    booking.assign_roles(RID, deps)
    booking.confirm_again(booking_of(deps, 1), deps)
    messenger.fail_for = {2}
    assert booking.request_reconfirmation(RID, deps) == 1
    messenger.fail_for = set()
    assert booking.request_reconfirmation(RID, deps) == 1  # only the failed one again
    assert booking.request_reconfirmation(RID, deps) == 0
    assert "Are you still coming on Wed 23 Dec, 10:00" in messenger.last_text(3)
    assert messenger.to(1) == []


def _booked(deps, donors: int = 4):
    add_request(deps, confirm_target=4, status=RequestStatus.BOOKED)
    for chat_id in range(1, donors + 1):
        add_yes(deps, chat_id, chat_id)
    booking.assign_roles(RID, deps)


def test_outcomes_update_donor_and_complete_the_request(deps, clock) -> None:
    _booked(deps)
    clock.advance(minutes=60 * 24)
    for chat_id, outcome in ((1, "donated"), (2, "deferred"), (3, "no_show")):
        saved = booking.record_outcome(f"b-{RID}-tg-{chat_id}", outcome, STAFF, deps)
        assert (saved.status, saved.outcome_recorded_by) == (outcome, "alice")
    request = deps.repos.requests.get(RID)
    assert (request.status, request.units_donated) == (RequestStatus.BOOKED, 1)

    donor = deps.repos.donors.get("tg-1")
    assert (str(donor.last_donation_date), donor.past_donations) == ("2026-12-23", 1)
    assert deps.repos.donors.get("tg-3").past_donations == 0

    booking.record_outcome(f"b-{RID}-tg-4", "donated", STAFF, deps)
    request = deps.repos.requests.get(RID)
    assert (request.status, request.units_donated) == (RequestStatus.COMPLETED, 2)
    assert queued_steps(deps, within=timedelta(days=9)) == []


def test_early_outcome_does_not_complete_a_recruiting_request(deps) -> None:
    add_request(deps)
    add_yes(deps, 1, 1)
    booking.assign_roles(RID, deps)
    booking.record_outcome(f"b-{RID}-tg-1", "donated", STAFF, deps)
    assert deps.repos.requests.get(RID).status == RequestStatus.RECRUITING


def test_wrong_outcomes_are_refused(deps) -> None:
    _booked(deps)
    booking_id = f"b-{RID}-tg-1"
    with pytest.raises(ValidationFailed):
        booking.record_outcome(booking_id, "booked", STAFF, deps)
    with pytest.raises(NotFound):
        booking.record_outcome("b-x", "donated", STAFF, deps)
    booking.record_outcome(booking_id, "donated", STAFF, deps)
    with pytest.raises(InvalidState):
        booking.record_outcome(booking_id, "no_show", STAFF, deps)
    assert deps.repos.donors.get("tg-1").past_donations == 1


def test_booking_needs_a_time(deps) -> None:
    add_request(deps)
    add_donor(deps, 1)
    contact = add_yes(deps, 2, 1).model_copy(update={"chosen_slot": None})
    assert booking.book_slot(contact, deps) is None
