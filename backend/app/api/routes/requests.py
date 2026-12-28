"""Blood request endpoints."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import BANK_STAFF, AnyStaff, BankStaff, DepsParam
from app.api.schemas import (
    BookingList,
    BookingOut,
    CancelBody,
    ProposedDonor,
    ProposedWave,
    RequestList,
    RequestOut,
    RequestSummary,
)
from app.domain.enums import ContactRole, RequestStatus
from app.domain.errors import Forbidden
from app.services import recruitment
from app.services.names import display_name
from app.services.recruitment import CreateRequest, Progress
from app.services.replies import count_replies
from app.services.request_changes import load_request

router = APIRouter(prefix="/requests", tags=["requests"])


@router.post("", status_code=201)
def create_request(body: CreateRequest, user: AnyStaff, deps: DepsParam) -> RequestOut:
    if body.cooldown_override and BANK_STAFF not in user.groups:
        raise Forbidden("Only blood bank staff can allow contact within the cooldown period")
    return RequestOut.of(recruitment.create_request(body, user, deps))


@router.get("")
def list_requests(
    user: AnyStaff,
    deps: DepsParam,
    status: Annotated[list[RequestStatus] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> RequestList:
    statuses = {s.value for s in status} if status else None
    return RequestList(
        items=[
            RequestSummary.with_counts(
                request, count_replies(deps.repos.contacts.for_request(request.request_id))
            )
            for request in deps.repos.requests.list(statuses, limit)
        ]
    )


@router.get("/{request_id}")
def get_request(request_id: str, user: AnyStaff, deps: DepsParam) -> RequestOut:
    return RequestOut.of(load_request(deps.repos, request_id))


@router.get("/{request_id}/progress")
def get_progress(request_id: str, user: AnyStaff, deps: DepsParam) -> Progress:
    return recruitment.progress(request_id, deps)


@router.get("/{request_id}/proposed-wave")
def get_proposed_wave(request_id: str, user: BankStaff, deps: DepsParam) -> ProposedWave:
    """Donors the agent wants to invite first. Empty when nothing waits for approval."""
    request = load_request(deps.repos, request_id)
    donors = []
    for entry in request.proposed_wave or []:
        donor = deps.repos.donors.get(entry["donor_id"])
        donors.append(
            ProposedDonor(
                donor_id=entry["donor_id"],
                display_name=display_name(donor),
                area_id=donor.area_id if donor else None,
                score=round(entry["score"], 3),
                kind=entry["kind"],
                top_reasons=entry.get("reasons", []),
            )
        )
    return ProposedWave(
        request_id=request_id,
        donors=donors,
        expected_total=round(sum(d.score for d in donors), 1),
    )


@router.post("/{request_id}/approve")
def approve(request_id: str, user: BankStaff, deps: DepsParam) -> RequestOut:
    return RequestOut.of(recruitment.approve_request(request_id, user, deps))


@router.post("/{request_id}/cancel")
def cancel(request_id: str, body: CancelBody, user: BankStaff, deps: DepsParam) -> RequestOut:
    return RequestOut.of(recruitment.cancel_request(request_id, user, body.reason, deps))


@router.post("/{request_id}/close")
def close(request_id: str, user: BankStaff, deps: DepsParam) -> RequestOut:
    return RequestOut.of(recruitment.close_request(request_id, user, deps))


@router.get("/{request_id}/bookings", tags=["bookings"])
def list_bookings(request_id: str, user: BankStaff, deps: DepsParam) -> BookingList:
    load_request(deps.repos, request_id)
    items = []
    bookings = deps.repos.bookings.for_request(request_id)
    for booking in sorted(bookings, key=lambda b: (b.slot_time, b.booking_id)):
        contact = deps.repos.contacts.get(request_id, booking.donor_id)
        items.append(
            BookingOut(
                booking_id=booking.booking_id,
                donor_id=booking.donor_id,
                display_name=display_name(deps.repos.donors.get(booking.donor_id)),
                slot_time=booking.slot_time,
                status=booking.status,
                role=contact.role if contact else ContactRole.NONE,
            )
        )
    return BookingList(items=items)
