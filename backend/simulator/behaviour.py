"""How a simulated donor behaves (docs/06-ai-ml.md section 5).

Both the simulated history and the live simulation use these functions.
"""

import math
import random
from dataclasses import dataclass

from app.domain.enums import Intent, Urgency
from app.domain.models import BloodRequest, Donor
from app.localtime import to_local
from app.services.areas import AreaMap
from simulator.config import SimConfig
from simulator.donors import HiddenTraits


@dataclass(frozen=True)
class Behaviour:
    """Everything a donor will do for one request, decided when it is sent."""

    answer: Intent  # yes, no, later, or none for no reply
    came: bool
    deferred: bool
    cancels: bool  # said yes, will not come, and tells us beforehand


def show_up_probability(
    donor: Donor, hidden: HiddenTraits, req: BloodRequest, areas: AreaMap, cfg: SimConfig
) -> float:
    """Hidden chance that this donor comes to the centre when invited."""
    distance = areas.distance_km(donor.area_id, areas.centres[req.centre_id].area_id)
    is_morning = to_local(req.deadline).hour < 12
    probability = hidden.reliability * math.exp(-distance / cfg.distance_scale_km)
    probability *= cfg.habit_effect if donor.past_donations > 0 else cfg.no_habit_effect
    if req.urgency == Urgency.URGENT:
        probability *= cfg.urgent_effect
    if is_morning != hidden.prefers_morning:
        probability *= cfg.slot_mismatch_effect
    return min(probability, cfg.max_showup_prob)


def simulate_contact(probability: float, rng: random.Random, cfg: SimConfig) -> Behaviour:
    """Draw the donor's answer and what happens afterwards."""
    yes_probability = min(probability * cfg.yes_multiplier, cfg.max_yes_prob)
    if rng.random() >= yes_probability:
        answer = rng.choices(
            [Intent.NONE, Intent.LATER, Intent.NO],
            weights=[
                cfg.no_answer_share,
                cfg.answer_later_share,
                1 - cfg.no_answer_share - cfg.answer_later_share,
            ],
        )[0]
        return Behaviour(answer=answer, came=False, deferred=False, cancels=False)

    came = rng.random() < probability / yes_probability
    return Behaviour(
        answer=Intent.YES,
        came=came,
        deferred=came and rng.random() < cfg.deferral_prob,
        cancels=not came and rng.random() < cfg.cancel_share,
    )
