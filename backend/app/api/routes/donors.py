"""Donor answers that need staff: unclear replies and donation outcomes."""

from fastapi import APIRouter

from app.api.deps import BankStaff, DepsParam
from app.api.schemas import (
    BookingOut,
    OutcomeBody,
    ResolveBody,
    ResolveOut,
    UnclearList,
    UnclearReply,
)
from app.domain.enums import TERMINAL_REQUEST_STATUSES, ContactRole
from app.services import booking as bookings
from app.services import responses
from app.services.names import display_name

router = APIRouter()


@router.get("/unclear-replies", tags=["replies"])
def list_unclear(user: BankStaff, deps: DepsParam) -> UnclearList:
    """Typed replies nobody could interpret, for requests that are still open."""
    items = []
    for contact in deps.repos.contacts.needing_review():
        request = deps.repos.requests.get(contact.request_id)
        if (
            request is None
            or request.status in TERMINAL_REQUEST_STATUSES
            or deps.clock.now() >= request.deadline
        ):
            continue
        items.append(
            UnclearReply(
                request_id=contact.request_id,
                donor_id=contact.donor_id,
                display_name=display_name(deps.repos.donors.get(contact.donor_id)),
                reply_text=contact.reply_text,
                interpretation=contact.interpretation,
                answered_at=contact.answered_at,
            )
        )
    return UnclearList(items=items)


@router.post("/contacts/{request_id}/{donor_id}/resolve", tags=["replies"])
def resolve(
    request_id: str, donor_id: str, body: ResolveBody, user: BankStaff, deps: DepsParam
) -> ResolveOut:
    contact = responses.resolve_unclear(request_id, donor_id, body.intent, user, deps)
    return ResolveOut(
        request_id=request_id,
        donor_id=donor_id,
        intent=contact.intent.value,
        needs_staff_review=contact.needs_staff_review,
    )


@router.post("/bookings/{booking_id}/outcome", tags=["bookings"])
def record_outcome(
    booking_id: str, body: OutcomeBody, user: BankStaff, deps: DepsParam
) -> BookingOut:
    booking = bookings.record_outcome(booking_id, body.outcome, user, deps)
    return BookingOut(
        booking_id=booking.booking_id,
        donor_id=booking.donor_id,
        display_name=display_name(deps.repos.donors.get(booking.donor_id)),
        slot_time=booking.slot_time,
        status=booking.status,
        role=ContactRole.PRIMARY,
    )
