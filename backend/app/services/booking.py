"""Roles, bookings, standby promotion, reconfirmation and outcomes.

Only this module creates or changes bookings. The confirmation target already
contains a buffer for no-shows: the first donors up to the target are primary
and get a booking, later ones wait on the standby list (ADR-015).
"""

import logging
from datetime import datetime

from pydantic import BaseModel

from app.bot import keyboards
from app.bot.templates import t
from app.deps import Deps
from app.domain.enums import (
    ACTIVE_BOOKING_STATUSES,
    FINAL_BOOKING_STATUSES,
    TERMINAL_REQUEST_STATUSES,
    AgentStep,
    BookingStatus,
    ContactRole,
    Intent,
    RequestStatus,
)
from app.domain.errors import InvalidState, NotFound, ValidationFailed
from app.domain.models import BloodRequest, Booking, Contact, Donor, StaffUser
from app.localtime import local_date, to_local
from app.services.decisions import log_decision
from app.services.request_changes import change_request, load_request
from app.services.slots import open_slots

logger = logging.getLogger(__name__)


class RoleAssignment(BaseModel):
    """Result of one round of role assignment."""

    confirmed: int
    new_primaries: list[str] = []
    new_standbys: list[str] = []


def slot_text(moment: datetime) -> str:
    """Local time for messages, for example ``Wed 23 Dec, 08:00``."""
    return f"{to_local(moment):%a %d %b, %H:%M}"


def booking_id(request_id: str, donor_id: str) -> str:
    return f"b-{request_id}-{donor_id}"


# --- Roles ---


def assign_roles(request_id: str, deps: Deps) -> RoleAssignment:
    """Give a role to every donor who said yes and chose a time.

    Earlier answers come first. Donors who already have a role keep it, so
    running this again changes nothing.
    """
    request = load_request(deps.repos, request_id)
    contacts = deps.repos.contacts.for_request(request_id)
    confirmed = sum(c.role == ContactRole.PRIMARY for c in contacts)
    waiting = sorted(
        (
            c
            for c in contacts
            if c.intent == Intent.YES and c.chosen_slot and c.role == ContactRole.NONE
        ),
        key=lambda c: (c.answered_at or c.sent_at, c.donor_id),
    )
    result = RoleAssignment(confirmed=confirmed)
    for contact in waiting:
        donor = deps.repos.donors.get(contact.donor_id)
        if donor is None or not donor.opted_in:
            continue
        if result.confirmed < request.confirm_target:
            book_slot(contact, deps)
            result.confirmed += 1
            result.new_primaries.append(contact.donor_id)
        else:
            _set_role(contact, ContactRole.STANDBY, deps)
            result.new_standbys.append(contact.donor_id)
            # The donor was told a time, so they must know they are not needed yet.
            _send(donor, "standby_notice", deps)
    return result


def book_slot(contact: Contact, deps: Deps) -> Booking | None:
    """Make a donor primary and book the chosen time.

    A booking that the donor cancelled earlier is opened again. Without a
    chosen time nothing is booked.
    """
    if contact.chosen_slot is None:
        return None
    now = deps.clock.now()
    booking = Booking(
        booking_id=booking_id(contact.request_id, contact.donor_id),
        donor_id=contact.donor_id,
        request_id=contact.request_id,
        slot_time=contact.chosen_slot,
        created_at=now,
        updated_at=now,
    )
    if not deps.repos.bookings.create(booking):
        existing = deps.repos.bookings.get(booking.booking_id)
        if existing.status == BookingStatus.CANCELLED:
            deps.repos.bookings.put(booking)
        else:
            booking = existing
    _set_role(contact, ContactRole.PRIMARY, deps)
    logger.info("Booked request_id=%s donor_id=%s", contact.request_id, contact.donor_id)
    return booking


def promote_standby(
    request_id: str, deps: Deps, freed_slot: datetime | None = None
) -> Contact | None:
    """Move the best standby donor to a free primary place.

    Does nothing while the target is met, so a repeated call never promotes
    twice. A donor who cannot be reached is skipped.
    """
    request = load_request(deps.repos, request_id)
    now = deps.clock.now()
    contacts = deps.repos.contacts.for_request(request_id)
    confirmed = sum(c.role == ContactRole.PRIMARY for c in contacts)
    if (
        request.status in TERMINAL_REQUEST_STATUSES
        or confirmed >= request.confirm_target
        or now >= request.deadline
    ):
        return None

    available = open_slots(request, deps.centres[request.centre_id], now)
    standbys = sorted(
        (c for c in contacts if c.role == ContactRole.STANDBY),
        key=lambda c: (-c.show_up_score, c.answered_at or c.sent_at, c.donor_id),
    )
    for contact in standbys:
        donor = deps.repos.donors.get(contact.donor_id)
        wishes = (contact.chosen_slot, freed_slot, *available)
        slot = next((s for s in wishes if s in available), None)
        if donor is None or not donor.opted_in or not donor.reachable or slot is None:
            continue
        contact = contact.model_copy(update={"chosen_slot": slot})
        booking = book_slot(contact, deps)
        if _send_reconfirm_question(donor, "promoted", booking, request, deps):
            log_decision(
                request,
                AgentStep.PROMOTE,
                "promote_standby",
                "a primary donor cancelled",
                deps,
                {"donor_id": donor.donor_id},
            )
            return deps.repos.contacts.get(request_id, contact.donor_id)
        _save_booking(booking, deps, status=BookingStatus.CANCELLED)
        _set_role(contact, ContactRole.NONE, deps)
    return None


def cancel_booking(booking: Booking, deps: Deps) -> Contact | None:
    """Cancel for a donor who cannot come, and offer the place to a standby donor.

    Returns the promoted contact, or ``None`` when nobody could take the place.
    The caller saves the donor's own contact first.
    """
    _save_booking(booking, deps, status=BookingStatus.CANCELLED)
    logger.info("Booking cancelled booking_id=%s", booking.booking_id)
    return promote_standby(booking.request_id, deps, freed_slot=booking.slot_time)


def move_booking(booking: Booking, slot: datetime, deps: Deps) -> None:
    """Change the time of a booking."""
    _save_booking(booking, deps, slot_time=slot)


# --- Reconfirmation ---


def request_reconfirmation(request_id: str, deps: Deps) -> int:
    """Ask booked donors if they still come. Each donor is asked once."""
    request = load_request(deps.repos, request_id)
    asked = 0
    for booking in deps.repos.bookings.for_request(request_id):
        if booking.status != BookingStatus.BOOKED or booking.reconfirm_sent_at:
            continue
        donor = deps.repos.donors.get(booking.donor_id)
        if donor is None or not donor.opted_in:
            continue
        if _send_reconfirm_question(donor, "reconfirm", booking, request, deps):
            _save_booking(booking, deps, reconfirm_sent_at=deps.clock.now())
            asked += 1
    return asked


def confirm_again(booking: Booking, deps: Deps) -> None:
    """The donor said they still come."""
    if booking.status == BookingStatus.BOOKED:
        _save_booking(booking, deps, status=BookingStatus.RECONFIRMED)


# --- Outcomes ---


def record_outcome(booking_id: str, outcome: str, user: StaffUser, deps: Deps) -> Booking:
    """Store what happened at the centre. Only staff may call this.

    ``donated`` starts the donor's waiting period. When every booking of the
    request has an outcome, the request is complete.
    """
    if outcome not in {status.value for status in FINAL_BOOKING_STATUSES}:
        raise ValidationFailed(f"Unknown outcome: {outcome}")
    booking = deps.repos.bookings.get(booking_id)
    if booking is None:
        raise NotFound(f"Booking {booking_id} does not exist")
    if booking.status not in ACTIVE_BOOKING_STATUSES:
        raise InvalidState(f"The booking is {booking.status.value}, no outcome can be recorded")

    now = deps.clock.now()
    booking = _save_booking(
        booking,
        deps,
        status=BookingStatus(outcome),
        outcome_recorded_by=user.user_id,
        outcome_recorded_at=now,
    )
    if booking.status == BookingStatus.DONATED:
        donor = deps.repos.donors.get(booking.donor_id)
        if donor is not None:
            deps.repos.donors.put(
                donor.model_copy(
                    update={
                        "last_donation_date": local_date(booking.slot_time),
                        "past_donations": donor.past_donations + 1,
                        "updated_at": now,
                    }
                )
            )
    logger.info("Outcome recorded booking_id=%s outcome=%s", booking_id, outcome)
    _update_request_totals(booking.request_id, deps)
    return booking


def _update_request_totals(request_id: str, deps: Deps) -> None:
    """Recount donations, and complete the request when nothing is left to record."""
    bookings = deps.repos.bookings.for_request(request_id)
    donated = sum(b.status == BookingStatus.DONATED for b in bookings)
    all_recorded = not any(b.status in ACTIVE_BOOKING_STATUSES for b in bookings)

    def update(request: BloodRequest) -> BloodRequest:
        changes: dict[str, object] = {"units_donated": donated}
        recruiting_over = (
            request.status == RequestStatus.BOOKED or deps.clock.now() >= request.deadline
        )
        if all_recorded and recruiting_over and request.status not in TERMINAL_REQUEST_STATUSES:
            changes["status"] = RequestStatus.COMPLETED
        return request.model_copy(update=changes)

    request = change_request(deps.repos, request_id, update)
    if request.status == RequestStatus.COMPLETED:
        deps.scheduler.cancel_for_request(request_id)
        logger.info("Request completed request_id=%s", request_id)


def on_request_cancelled(request: BloodRequest, deps: Deps) -> None:
    """Cancel all open bookings and tell every donor who was given a time."""
    for booking in deps.repos.bookings.for_request(request.request_id):
        if booking.status in ACTIVE_BOOKING_STATUSES:
            _save_booking(booking, deps, status=BookingStatus.CANCELLED)
    for contact in deps.repos.contacts.for_request(request.request_id):
        expects_to_come = (
            contact.intent == Intent.YES
            and contact.chosen_slot is not None
            and contact.role != ContactRole.STANDBY
        )
        donor = deps.repos.donors.get(contact.donor_id) if expects_to_come else None
        if donor is not None and donor.opted_in:
            _send(donor, "request_cancelled", deps)


# --- Helpers ---


def _save_booking(booking: Booking, deps: Deps, **changes: object) -> Booking:
    updated = booking.model_copy(update={**changes, "updated_at": deps.clock.now()})
    deps.repos.bookings.put(updated)
    return updated


def _set_role(contact: Contact, role: ContactRole, deps: Deps) -> None:
    deps.repos.contacts.put(contact.model_copy(update={"role": role}))


def _send(donor: Donor, template: str, deps: Deps) -> bool:
    text = t(template, donor.language)
    return deps.messenger.send_text(donor.telegram_chat_id, text).ok


def _send_reconfirm_question(
    donor: Donor, template: str, booking: Booking, request: BloodRequest, deps: Deps
) -> bool:
    centre = deps.centres[request.centre_id].name
    text = t(template, donor.language, slot=slot_text(booking.slot_time), centre=centre)
    buttons = keyboards.reconfirm(donor.language, request.request_id)
    return deps.messenger.send_text(donor.telegram_chat_id, text, buttons).ok
