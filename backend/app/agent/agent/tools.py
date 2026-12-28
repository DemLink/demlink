"""Actions the agent can take. Each one is safe to repeat (docs/07-agent.md section 5)."""

import logging
from datetime import datetime, timedelta

from pydantic import BaseModel

from app.bot import keyboards
from app.bot.templates import t
from app.deps import Deps
from app.domain.enums import (
    AgentStep,
    BookingStatus,
    DeliveryStatus,
    RequestStatus,
    WaveSlotKind,
)
from app.domain.errors import InvalidState
from app.domain.models import BloodRequest, Contact, Donor
from app.rules import EligibilityContext
from app.rules import find_potential_donors as apply_rules
from app.services import ranking
from app.services.booking import slot_text
from app.services.decisions import log_decision
from app.services.ranking import RankContext, RankedDonor
from app.services.request_changes import change_request
from app.services.wakeups import Step, make_job
from app.services.waves import WavePick

logger = logging.getLogger(__name__)

_SENDING_STATUSES = frozenset({RequestStatus.RECRUITING, RequestStatus.ESCALATED})


class WaveResult(BaseModel):
    """What happened when a wave was sent."""

    wave_number: int
    sent: int = 0
    failed: int = 0
    skipped: int = 0
    exploit: int = 0
    explore: int = 0
    expected: float = 0.0


def find_potential_donors(req: BloodRequest, deps: Deps) -> list[Donor]:
    """Donors who pass every eligibility rule right now."""
    return apply_rules(deps.repos, req, deps.clock.now(), deps.areas, deps.rules_cfg)


def rank_donors(donors: list[Donor], req: BloodRequest, deps: Deps) -> list[RankedDonor]:
    return ranking.rank_donors(donors, req, RankContext.load(deps))


def send_wave(req: BloodRequest, picks: list[WavePick], deps: Deps) -> WaveResult:
    """Invite the chosen donors.

    The rules are checked again for each donor just before sending, because a
    donor may have sent STOP in the meantime. The contact record is created
    first and can exist only once, so nobody is invited twice.
    """
    if req.status not in _SENDING_STATUSES:
        raise InvalidState(f"No invitations while a request is {req.status.value}")
    result = WaveResult(wave_number=req.current_wave + 1)
    checks = EligibilityContext.build(deps.repos, req, deps.areas)
    for pick in picks:
        donor = deps.repos.donors.get(pick.ranked.donor.donor_id)
        reason = "missing"
        if donor is not None:
            reason = checks.evaluate(donor, req, deps.clock.now(), deps.rules_cfg)[1]
        if reason != "ok" or not _create_contact(req, pick, result.wave_number, deps):
            logger.info(
                "Donor skipped at sending request_id=%s donor_id=%s reason=%s",
                req.request_id,
                pick.ranked.donor.donor_id,
                reason,
            )
            result.skipped += 1
            continue
        if _invite(donor, req, deps):
            result.sent += 1
            result.expected += pick.ranked.score
        else:
            result.failed += 1
        if pick.kind == "explore":
            result.explore += 1
        else:
            result.exploit += 1

    if result.sent or result.failed:
        change_request(
            deps.repos,
            req.request_id,
            lambda current: current.model_copy(
                update={
                    "current_wave": max(current.current_wave, result.wave_number),
                    "proposed_wave": None,
                }
            ),
        )
    result.expected = round(result.expected, 2)
    return result


def _create_contact(req: BloodRequest, pick: WavePick, wave_number: int, deps: Deps) -> bool:
    """Store who is invited and why. Returns False if the donor was invited before."""
    ranked = pick.ranked
    return deps.repos.contacts.create(
        Contact(
            request_id=req.request_id,
            donor_id=ranked.donor.donor_id,
            wave_number=wave_number,
            wave_slot_kind=WaveSlotKind(pick.kind),
            sent_at=deps.clock.now(),
            show_up_score=ranked.score,
            model_version=ranked.model_version,
            features=ranked.features,
        )
    )


def _invite(donor: Donor, req: BloodRequest, deps: Deps) -> bool:
    """Send the invitation and record whether it was delivered."""
    text = t(
        "request_invite",
        donor.language,
        blood_type=req.blood_type.value,
        centre=deps.centres[req.centre_id].name,
        deadline=slot_text(req.deadline),
    )
    buttons = keyboards.invite(donor.language, req.request_id)
    outcome = deps.messenger.send_text(donor.telegram_chat_id, text, buttons)
    if outcome.ok:
        deps.repos.donors.put(donor.model_copy(update={"last_contacted_at": deps.clock.now()}))
        return True
    contact = deps.repos.contacts.get(req.request_id, donor.donor_id)
    deps.repos.contacts.put(contact.model_copy(update={"delivery_status": DeliveryStatus.FAILED}))
    if outcome.blocked:
        deps.repos.donors.put(donor.model_copy(update={"reachable": False}))
    return False


def notify_staff(
    req: BloodRequest, step: AgentStep, topic: str, reason: str, deps: Deps, facts: dict
) -> None:
    """Put a notice for staff in the decision log.

    A notice that says the same as the last one on its topic is not repeated.
    One with new numbers waits at least ``notify_repeat_minutes``.
    """
    earlier = [
        d
        for d in deps.repos.decisions.for_request(req.request_id)
        if d.action == "notify_staff" and d.facts.get("topic") == topic
    ]
    if earlier:
        pause = timedelta(minutes=deps.recruitment.notify_repeat_minutes)
        if earlier[-1].reason == reason or deps.clock.now() - earlier[-1].decided_at < pause:
            return
    log_decision(
        req, step, "notify_staff", reason, deps, {**facts, "topic": topic}, explain_as=topic
    )


def schedule_step(req: BloodRequest, step: Step, at: datetime, deps: Deps) -> None:
    """Plan the next wake-up. Planning the same step and minute twice is harmless."""
    deps.scheduler.schedule(make_job(req.request_id, step, at), at)


def unreconfirmed_donors(req: BloodRequest, deps: Deps) -> list[str]:
    """Booked donors who did not answer the reconfirmation question."""
    return [
        booking.donor_id
        for booking in deps.repos.bookings.for_request(req.request_id)
        if booking.status == BookingStatus.BOOKED
    ]
