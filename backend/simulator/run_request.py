"""Runs one request from creation to its end in simulated time.

The clock jumps from one event to the next, so a full day takes a moment.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.adapters.local.clocks import FakeClock
from app.adapters.local.local_scheduler import LocalScheduler, run_due_jobs
from app.agent.policy import wake_up
from app.deps import Deps
from app.domain.enums import TERMINAL_REQUEST_STATUSES, RequestStatus
from app.domain.models import BloodRequest
from app.services.recruitment import (
    CreateRequest,
    approve_request,
    close_request,
    create_request,
)
from simulator.live import SIMULATED_STAFF, LiveDonors

_MAX_EVENTS = 10_000


@dataclass(frozen=True)
class RequestResult:
    """Outcome of one simulated request."""

    request: BloodRequest
    messages: int  # invitations sent
    donations: int
    minutes_to_booked: float | None  # None when the target was never reached
    escalated: bool


def run_request(
    deps: Deps, live: LiveDonors, clock: FakeClock, cmd: CreateRequest, auto_approve: bool = True
) -> RequestResult:
    """Create a request, let the agent and the donors act, and record outcomes."""
    created_at = clock.now()
    request = create_request(cmd, SIMULATED_STAFF, deps)
    _run_until(deps, live, clock, created_at + timedelta(seconds=1))
    if request.status == RequestStatus.AWAITING_APPROVAL and auto_approve:
        approve_request(request.request_id, SIMULATED_STAFF, deps)
    _run_until(deps, live, clock, cmd.deadline + timedelta(minutes=30))

    live.record_outcomes(request.request_id)
    request = deps.repos.requests.get(request.request_id)
    if request.status not in TERMINAL_REQUEST_STATUSES | {RequestStatus.AWAITING_APPROVAL}:
        request = close_request(request.request_id, SIMULATED_STAFF, deps)

    decisions = deps.repos.decisions.for_request(request.request_id)
    booked = next((d.decided_at for d in decisions if d.action == "book"), None)
    return RequestResult(
        request=request,
        messages=len(deps.repos.contacts.for_request(request.request_id)),
        donations=request.units_donated,
        minutes_to_booked=(booked - created_at).total_seconds() / 60 if booked else None,
        escalated=any(d.action == "escalate" for d in decisions),
    )


def _run_until(deps: Deps, live: LiveDonors, clock: FakeClock, end: datetime) -> None:
    """Process donor answers and agent wake-ups in time order until ``end``."""
    scheduler = deps.scheduler
    assert isinstance(scheduler, LocalScheduler)
    for _ in range(_MAX_EVENTS):
        upcoming = [t for t in (live.next_event_time(), scheduler.next_run_at()) if t]
        if not upcoming or min(upcoming) > end:
            clock.set(max(clock.now(), end))
            return
        clock.set(max(clock.now(), min(upcoming)))
        live.step()
        run_due_jobs(scheduler, clock.now(), lambda job: wake_up(job, deps))
    raise RuntimeError("The simulation does not come to an end")
