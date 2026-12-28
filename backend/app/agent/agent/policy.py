"""The agent's decision policy (docs/07-agent.md section 4).

The agent has one goal per request: enough confirmed donors before the
deadline. Every wake-up reads the stored state, does the next useful thing,
logs the decision and plans the next wake-up. No language model takes part in
any decision, and repeating a wake-up is always safe.
"""

import logging
import random
from datetime import timedelta

from app.agent import timing, tools
from app.deps import Deps
from app.domain.enums import (
    TERMINAL_REQUEST_STATUSES,
    AgentStep,
    ContactRole,
    RequestStatus,
    Urgency,
)
from app.domain.models import BloodRequest, WakeUp
from app.services import booking
from app.services.replies import ReplyStats, count_replies, expected_soon
from app.services.request_changes import change_request
from app.services.slots import open_slots
from app.services.waves import WavePick, choose_wave, effective_missing

logger = logging.getLogger(__name__)


def wake_up(job: WakeUp, deps: Deps) -> None:
    """Handle one wake-up. An error is logged and tried again later."""
    request = deps.repos.requests.get(job.request_id)
    if request is None:
        logger.error("Wake-up for an unknown request request_id=%s", job.request_id)
        return
    if request.status in TERMINAL_REQUEST_STATUSES:
        logger.debug("Nothing to do, request is finished request_id=%s", job.request_id)
        return
    step = AgentStep(job.step)
    try:
        _STEPS[step](request, deps)
    except Exception as exc:  # noqa: BLE001 - any failure must lead to a retry
        logger.exception("Agent step failed request_id=%s step=%s", job.request_id, job.step)
        _handle_error(request, step, exc, deps)


def _handle_error(request: BloodRequest, step: AgentStep, exc: Exception, deps: Deps) -> None:
    """Try the step again later. After several errors in a row, ask staff instead."""
    errors_in_a_row = 1
    for decision in reversed(deps.repos.decisions.for_request(request.request_id)):
        if decision.action != "error":
            break
        errors_in_a_row += 1
    facts = {"error": type(exc).__name__, "attempt": errors_in_a_row}
    tools.log_decision(request, step, "error", f"{type(exc).__name__} in {step.value}", deps, facts)
    if errors_in_a_row >= deps.recruitment.max_consecutive_errors:
        tools.notify_staff(request, step, "stopped", "repeated errors", deps, facts)
        return
    at = deps.clock.now() + timedelta(minutes=deps.recruitment.error_retry_minutes)
    tools.schedule_step(request, step.value, at, deps)


# --- One function per step ---


def _propose(request: BloodRequest, deps: Deps) -> None:
    """Prepare the first wave of an urgent request. Sends nothing (DI-04)."""
    if request.status != RequestStatus.AWAITING_APPROVAL or request.proposed_wave is not None:
        return
    request, picks = _pick_wave(request, float(request.confirm_target), AgentStep.PROPOSE, deps)
    proposal = [
        {
            "donor_id": pick.ranked.donor.donor_id,
            "score": pick.ranked.score,
            "kind": pick.kind,
            "reasons": pick.ranked.reasons,
        }
        for pick in picks
    ]

    def save(current: BloodRequest) -> BloodRequest:
        if current.status != RequestStatus.AWAITING_APPROVAL:
            return current  # Staff were faster.
        return current.model_copy(update={"proposed_wave": proposal})

    request = change_request(deps.repos, request.request_id, save)
    if not picks:
        _tell_no_candidates(request, AgentStep.PROPOSE, ReplyStats(), deps)
        return
    expected = sum(pick.ranked.score for pick in picks)
    tools.log_decision(
        request,
        AgentStep.PROPOSE,
        "propose",
        f"first wave of {len(picks)} donors, expected {expected:.1f}",
        deps,
        {"size": len(picks), "expected": round(expected, 2)},
    )


def _check(request: BloodRequest, deps: Deps, step: AgentStep = AgentStep.CHECK) -> None:
    """Count answers and decide: book, wait, escalate or invite more donors."""
    if request.status in {RequestStatus.AWAITING_APPROVAL, RequestStatus.BOOKED}:
        return  # Never send before approval, and nothing to do once booked.

    booking.assign_roles(request.request_id, deps)
    contacts = deps.repos.contacts.for_request(request.request_id)
    stats = count_replies(contacts)
    facts = {"confirmed": stats.confirmed, "standby": stats.standby, "pending": stats.pending}
    if stats.confirmed >= request.confirm_target:
        _book(request, step, facts, deps)
        return

    now = deps.clock.now()
    if now >= request.deadline:
        reason = f"deadline passed with {stats.confirmed} of {request.confirm_target}"
        tools.notify_staff(request, step, "deadline_passed", reason, deps, facts)
        return
    request = _escalate_if_late(request, step, stats, facts, deps)
    if not open_slots(request, deps.centres[request.centre_id], now):
        tools.notify_staff(request, step, "no_slots", "no donation time left", deps, facts)
        tools.schedule_step(request, "check", request.deadline, deps)
        return

    window = deps.recruitment.response_window_minutes[request.urgency]
    pending = expected_soon(contacts, now, window)
    if pending and request.current_wave:
        # A donor's answer can start a check at any time. That must not start a
        # new wave while the last one is still fresh.
        last_wave = max(c.sent_at for c in contacts if c.wave_number == request.current_wave)
        due = last_wave + (timing.next_check(request, deps) - now)
        if now < min(due, request.deadline):
            tools.schedule_step(request, "check", due, deps)
            return

    missing = effective_missing(
        request.confirm_target, stats.confirmed, pending, deps.recruitment.subtract_pending
    )
    if missing < deps.recruitment.min_missing_for_wave:
        reason = f"{len(pending)} open replies are expected to cover the missing confirmations"
        tools.log_decision(request, step, "wait", reason, deps, {**facts, "pending": len(pending)})
        tools.schedule_step(request, "check", timing.next_check(request, deps), deps)
        return
    _invite_more(request, step, missing, stats, deps)


def _promote(request: BloodRequest, deps: Deps) -> None:
    """Fill places that became free after a cancellation."""
    step = AgentStep.PROMOTE
    while booking.promote_standby(request.request_id, deps):
        pass  # Each promotion fills one place and is logged by the booking service.
    contacts = deps.repos.contacts.for_request(request.request_id)
    confirmed = sum(c.role == ContactRole.PRIMARY for c in contacts)
    if (
        request.status == RequestStatus.BOOKED
        and confirmed < request.confirm_target
        and deps.clock.now() < request.deadline
    ):
        request = _set_status(request, RequestStatus.RECRUITING, deps)
        reason = f"confirmed {confirmed} of {request.confirm_target}, no standby left"
        tools.log_decision(request, step, "reopen", reason, deps, {"confirmed": confirmed})
    _check(request, deps, step)


def _reconfirm(request: BloodRequest, deps: Deps) -> None:
    if request.status != RequestStatus.BOOKED:
        return
    asked = booking.request_reconfirmation(request.request_id, deps)
    if asked:
        tools.log_decision(
            request,
            AgentStep.RECONFIRM,
            "reconfirm",
            f"{asked} donors asked",
            deps,
            {"asked": asked},
        )
        at = timing.reconfirm_timeout(request, deps)
        tools.schedule_step(request, "reconfirm_timeout", at, deps)


def _reconfirm_timeout(request: BloodRequest, deps: Deps) -> None:
    """Silent donors keep their booking, but staff should call them (OQ-10)."""
    silent = tools.unreconfirmed_donors(request, deps)
    if silent:
        tools.notify_staff(
            request,
            AgentStep.RECONFIRM_TIMEOUT,
            "unreconfirmed",
            f"{len(silent)} booked donors did not answer",
            deps,
            {"waiting": len(silent), "donor_ids": silent},
        )


_STEPS = {
    AgentStep.PROPOSE: _propose,
    AgentStep.CHECK: _check,
    AgentStep.PROMOTE: _promote,
    AgentStep.RECONFIRM: _reconfirm,
    AgentStep.RECONFIRM_TIMEOUT: _reconfirm_timeout,
}


# --- Parts of a check ---


def _book(request: BloodRequest, step: AgentStep, facts: dict, deps: Deps) -> None:
    request = _set_status(request, RequestStatus.BOOKED, deps)
    reason = f"confirmed {facts['confirmed']} of {request.confirm_target}"
    tools.log_decision(request, step, "book", reason, deps, facts)
    tools.schedule_step(request, "reconfirm", timing.reconfirm_time(request, deps), deps)


def _escalate_if_late(
    request: BloodRequest, step: AgentStep, stats: ReplyStats, facts: dict, deps: Deps
) -> BloodRequest:
    """Tell staff once when time runs out. The agent keeps inviting donors."""
    limit = timedelta(minutes=deps.recruitment.escalate_before_minutes)
    if request.status == RequestStatus.ESCALATED:
        return request
    if request.deadline - deps.clock.now() >= limit:
        return request
    request = _set_status(request, RequestStatus.ESCALATED, deps)
    hours = limit.total_seconds() / 3600
    reason = f"only {stats.confirmed} of {request.confirm_target} confirmed near the deadline"
    tools.log_decision(request, step, "escalate", reason, deps, {**facts, "hours": hours})
    return request


def _invite_more(
    request: BloodRequest, step: AgentStep, missing: float, stats: ReplyStats, deps: Deps
) -> None:
    """Send the approved first wave, or choose and send a new one."""
    picks = _approved_picks(request, deps)
    result = tools.send_wave(request, picks, deps) if picks else None
    if result is None or not result.sent:
        request, picks = _pick_wave(request, missing, step, deps)
        if not picks:
            _tell_no_candidates(request, step, stats, deps)
            tools.schedule_step(request, "check", timing.next_check(request, deps), deps)
            return
        result = tools.send_wave(request, picks, deps)
    tools.log_decision(
        request,
        step,
        "send_wave",
        f"missing={missing:.1f}, expected from wave={result.expected:.1f}",
        deps,
        {
            **result.model_dump(),
            "missing": request.confirm_target - stats.confirmed,
            "effective_missing": round(missing, 2),
            "confirmed": stats.confirmed,
            "model_version": picks[0].ranked.model_version,
        },
    )
    tools.schedule_step(request, "check", timing.next_check(request, deps), deps)


def _approved_picks(request: BloodRequest, deps: Deps) -> list[WavePick]:
    """The donors staff approved. Features are computed again at sending time."""
    if not request.proposed_wave:
        return []
    kinds = {entry["donor_id"]: entry["kind"] for entry in request.proposed_wave}
    donors = [donor for donor_id in kinds if (donor := deps.repos.donors.get(donor_id))]
    ranked = tools.rank_donors(donors, request, deps)
    return [WavePick(ranked=r, kind=kinds[r.donor.donor_id]) for r in ranked]


def _pick_wave(
    request: BloodRequest, missing: float, step: AgentStep, deps: Deps
) -> tuple[BloodRequest, list[WavePick]]:
    """Choose donors. When nobody is left nearby, widen the search area."""
    candidates = tools.find_potential_donors(request, deps)
    while not candidates and request.search_radius_level < deps.recruitment.max_radius_level:
        request = change_request(
            deps.repos,
            request.request_id,
            lambda current: current.model_copy(
                update={"search_radius_level": current.search_radius_level + 1}
            ),
        )
        candidates = tools.find_potential_donors(request, deps)
        radius = deps.areas.radius_for_level(request.search_radius_level)
        tools.log_decision(
            request,
            step,
            "widen_area",
            f"no candidates, radius now {radius:.0f} km",
            deps,
            {"radius_km": radius, "level": request.search_radius_level},
        )
    if not candidates:
        return request, []
    ranked = tools.rank_donors(candidates, request, deps)
    # The same request and wave always give the same random choice, so a
    # repeated wake-up selects the same donors.
    rng = random.Random(f"{request.request_id}:{request.current_wave + 1}")
    urgent = request.urgency == Urgency.URGENT
    return request, choose_wave(ranked, missing, deps.recruitment, urgent, rng)


def _tell_no_candidates(
    request: BloodRequest, step: AgentStep, stats: ReplyStats, deps: Deps
) -> None:
    tools.notify_staff(
        request,
        step,
        "no_candidates",
        f"no eligible donors left, {stats.confirmed} of {request.confirm_target} confirmed",
        deps,
        {"confirmed": stats.confirmed},
    )


def _set_status(request: BloodRequest, status: RequestStatus, deps: Deps) -> BloodRequest:
    """Change the status unless staff finished the request in the meantime."""

    def change(current: BloodRequest) -> BloodRequest:
        if current.status in TERMINAL_REQUEST_STATUSES:
            return current
        return current.model_copy(update={"status": status})

    return change_request(deps.repos, request.request_id, change)
