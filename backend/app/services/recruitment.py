"""Creating, approving, cancelling and closing blood requests, and their progress."""

import logging
from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field

from app.deps import Deps
from app.domain.enums import (
    ACTIVE_BOOKING_STATUSES,
    TERMINAL_REQUEST_STATUSES,
    BloodType,
    RequestStatus,
    Urgency,
    WaveSlotKind,
)
from app.domain.errors import InvalidState, ValidationFailed
from app.domain.models import AgentDecision, BloodRequest, Contact, StaffUser
from app.rules import buffer_factor_for, confirm_target
from app.services import booking
from app.services.compatibility import accepted_donor_types
from app.services.replies import ReplyStats, count_replies
from app.services.request_changes import change_request, load_request
from app.services.wakeups import trigger_agent

logger = logging.getLogger(__name__)

MIN_NOTICE = timedelta(hours=1)


class CreateRequest(BaseModel):
    """What staff enter for a new request."""

    model_config = ConfigDict(extra="forbid")

    blood_type: BloodType
    units_needed: int = Field(ge=1, le=20)
    deadline: datetime
    centre_id: str
    urgency: Urgency
    cooldown_override: bool = False


class WaveSummary(BaseModel):
    """One group of messages sent together."""

    wave_number: int
    sent_at: datetime
    size: int
    exploit: int
    explore: int
    expected: float


class Progress(ReplyStats):
    """Everything the progress screen shows."""

    request_id: str
    status: RequestStatus
    confirm_target: int
    units_needed: int
    units_donated: int
    current_wave: int
    deadline: datetime
    waves: list[WaveSummary]
    decisions: list[AgentDecision]
    model_version: str | None


def create_request(cmd: CreateRequest, user: StaffUser, deps: Deps) -> BloodRequest:
    """Store a request and wake the agent.

    Urgent requests first wait for staff approval of the proposed donors.
    """
    now = deps.clock.now()
    if cmd.blood_type == BloodType.UNKNOWN:
        raise ValidationFailed("blood_type must be one of the 8 blood types")
    if cmd.centre_id not in deps.centres:
        raise ValidationFailed(f"Unknown centre_id: {cmd.centre_id}")
    if cmd.deadline.tzinfo is None:
        raise ValidationFailed("deadline needs a UTC offset, for example +03:00")
    if cmd.deadline < now + MIN_NOTICE:
        raise ValidationFailed("deadline must be at least 1 hour from now")

    urgent = cmd.urgency == Urgency.URGENT
    buffer = buffer_factor_for(
        cmd.urgency.value,
        cmd.centre_id,
        learned=_learned_buffer(cmd, deps),
        rules_cfg=deps.rules_cfg,
    )
    request = BloodRequest(
        request_id=f"r-{deps.new_id()}",
        requester=user.user_id,
        centre_id=cmd.centre_id,
        blood_type=cmd.blood_type,
        accepted_donor_types=accepted_donor_types(cmd.blood_type),
        units_needed=cmd.units_needed,
        urgency=cmd.urgency,
        buffer_factor=buffer,
        confirm_target=confirm_target(cmd.units_needed, buffer),
        deadline=cmd.deadline,
        status=RequestStatus.AWAITING_APPROVAL if urgent else RequestStatus.RECRUITING,
        cooldown_override=cmd.cooldown_override,
        created_at=now,
        updated_at=now,
    )
    deps.repos.requests.create(request)
    logger.info("Request created request_id=%s status=%s", request.request_id, request.status.value)
    trigger_agent(request.request_id, "propose" if urgent else "check", deps)
    return request


def _learned_buffer(cmd: CreateRequest, deps: Deps) -> float | None:
    """Buffer learned from past show-up rates, if the learning job found one (S15)."""
    learned = deps.model_store.load("buffer") or {}
    return learned.get("buffers", {}).get(cmd.centre_id, {}).get(cmd.urgency.value)


def approve_request(request_id: str, user: StaffUser, deps: Deps) -> BloodRequest:
    """Allow the agent to send the first wave of an urgent request."""

    def approve(request: BloodRequest) -> BloodRequest:
        if request.status != RequestStatus.AWAITING_APPROVAL:
            raise InvalidState(f"A request that is {request.status.value} cannot be approved")
        return request.model_copy(
            update={
                "status": RequestStatus.RECRUITING,
                "approved_by": user.user_id,
                "approved_at": deps.clock.now(),
            }
        )

    request = change_request(deps.repos, request_id, approve)
    logger.info("Request approved request_id=%s", request_id)
    trigger_agent(request_id, "check", deps)
    return request


def cancel_request(
    request_id: str, user: StaffUser, reason: str | None, deps: Deps
) -> BloodRequest:
    """Stop a request and tell the donors who planned to come."""

    def cancel(request: BloodRequest) -> BloodRequest:
        if request.status in TERMINAL_REQUEST_STATUSES:
            raise InvalidState(f"A request that is {request.status.value} cannot be cancelled")
        return request.model_copy(
            update={
                "status": RequestStatus.CANCELLED,
                "cancelled_by": user.user_id,
                "cancelled_at": deps.clock.now(),
                "cancel_reason": reason,
            }
        )

    request = change_request(deps.repos, request_id, cancel)
    logger.info("Request cancelled request_id=%s", request_id)
    deps.scheduler.cancel_for_request(request_id)
    booking.on_request_cancelled(request, deps)
    return request


def close_request(request_id: str, user: StaffUser, deps: Deps) -> BloodRequest:
    """Finish a request by hand after its deadline (OQ-19).

    This is for requests that never got enough donors. Outcomes of booked
    donors must be recorded first, because the show-up model learns from them.
    """
    bookings = deps.repos.bookings.for_request(request_id)
    if any(b.status in ACTIVE_BOOKING_STATUSES for b in bookings):
        raise InvalidState("Record the outcome of every booking before closing the request")

    def close(request: BloodRequest) -> BloodRequest:
        open_statuses = {RequestStatus.RECRUITING, RequestStatus.ESCALATED, RequestStatus.BOOKED}
        if request.status not in open_statuses:
            raise InvalidState(f"A request that is {request.status.value} cannot be closed")
        if deps.clock.now() < request.deadline:
            raise InvalidState("The deadline has not passed yet. Cancel the request instead")
        return request.model_copy(update={"status": RequestStatus.COMPLETED})

    request = change_request(deps.repos, request_id, close)
    logger.info("Request closed request_id=%s by=%s", request_id, user.user_id)
    deps.scheduler.cancel_for_request(request_id)
    return request


def progress(request_id: str, deps: Deps) -> Progress:
    """Collect counts, waves and agent decisions for one request."""
    request = load_request(deps.repos, request_id)
    contacts = deps.repos.contacts.for_request(request_id)
    return Progress(
        request_id=request_id,
        status=request.status,
        confirm_target=request.confirm_target,
        units_needed=request.units_needed,
        units_donated=request.units_donated,
        current_wave=request.current_wave,
        deadline=request.deadline,
        waves=summarise_waves(contacts),
        decisions=[_without_donors(d) for d in deps.repos.decisions.for_request(request_id)],
        model_version=contacts[-1].model_version if contacts else None,
        **count_replies(contacts).model_dump(),
    )


def _without_donors(decision: AgentDecision) -> AgentDecision:
    """Hide who is concerned. Hospital staff see the log, and donor IDs contain chat IDs."""
    facts = {k: v for k, v in decision.facts.items() if k not in {"donor_id", "donor_ids"}}
    return decision.model_copy(update={"facts": facts})


def summarise_waves(contacts: list[Contact]) -> list[WaveSummary]:
    """Group contacts by wave number."""
    waves: dict[int, list[Contact]] = {}
    for contact in contacts:
        waves.setdefault(contact.wave_number, []).append(contact)
    summaries = []
    for number, members in sorted(waves.items()):
        explore = sum(c.wave_slot_kind == WaveSlotKind.EXPLORE for c in members)
        summaries.append(
            WaveSummary(
                wave_number=number,
                sent_at=min(c.sent_at for c in members),
                size=len(members),
                exploit=len(members) - explore,
                explore=explore,
                expected=round(sum(c.show_up_score for c in members), 1),
            )
        )
    return summaries
