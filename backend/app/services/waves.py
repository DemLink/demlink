"""How many donors to message, and which ones (docs/03-data-flows.md section 4).

A wave mixes two groups (ADR-020). "Exploit" donors have the best scores.
"Explore" donors have little history. They are chosen at random, so the model
keeps learning and the same people are not asked every time.
"""

import math
import random
from typing import Literal

from pydantic import BaseModel

from app.domain.enums import Urgency
from app.domain.models import Contact
from app.recruitment_config import RecruitmentConfig
from app.services.ranking import RankedDonor


class WavePick(BaseModel):
    """One donor chosen for a wave."""

    ranked: RankedDonor
    kind: Literal["exploit", "explore"]


def effective_missing(
    confirm_target: int, confirmed: int, pending: list[Contact], subtract_pending: bool
) -> float:
    """Confirmations still needed, minus those we expect from open messages (DI-03)."""
    missing = float(confirm_target - confirmed)
    if subtract_pending:
        missing -= sum(contact.show_up_score for contact in pending)
    return missing


def choose_wave(
    ranked: list[RankedDonor],
    missing: float,
    cfg: RecruitmentConfig,
    urgent: bool,
    rng: random.Random,
) -> list[WavePick]:
    """Pick donors until their scores add up to ``missing``.

    With an exploration share of 0, this is the guide's rule: best donors
    first, at least ``min_wave_size``, at most ``max_wave_size``.
    """
    if missing <= 0 or not ranked:
        return []
    share = cfg.share_for(Urgency.URGENT if urgent else Urgency.NORMAL)
    exploit = _take_best(ranked, missing * (1 - share), cfg, share)
    explore = _take_explorers(ranked[len(exploit) :], len(exploit), cfg, share, rng)

    picks = [WavePick(ranked=r, kind="exploit") for r in exploit]
    picks += [WavePick(ranked=r, kind="explore") for r in explore]
    chosen = {pick.ranked.donor.donor_id for pick in picks}
    for candidate in ranked[len(exploit) :]:
        if len(picks) >= cfg.min_wave_size:
            break
        if candidate.donor.donor_id not in chosen:
            picks.append(WavePick(ranked=candidate, kind="exploit"))
    return picks


def _take_best(
    ranked: list[RankedDonor], needed: float, cfg: RecruitmentConfig, share: float
) -> list[RankedDonor]:
    """Best donors first, leaving room for explorers within the maximum size."""
    minimum = math.ceil(cfg.min_wave_size * (1 - share))
    maximum = cfg.max_wave_size - round(cfg.max_wave_size * share)
    chosen: list[RankedDonor] = []
    total = 0.0
    for candidate in ranked:
        if len(chosen) >= maximum or (total >= needed and len(chosen) >= minimum):
            break
        chosen.append(candidate)
        total += candidate.score
    return chosen


def _take_explorers(
    rest: list[RankedDonor],
    exploit_count: int,
    cfg: RecruitmentConfig,
    share: float,
    rng: random.Random,
) -> list[RankedDonor]:
    """Random donors with little history, at least one in a wave of five or more."""
    if share <= 0:
        return []
    wanted = max(1, round(exploit_count * share / (1 - share)))
    if exploit_count + wanted < 5:
        return []
    pool = [r for r in rest if r.past_contacts <= cfg.explore_max_past_contacts]
    wanted = min(wanted, len(pool), cfg.max_wave_size - exploit_count)
    return rng.sample(pool, wanted)
