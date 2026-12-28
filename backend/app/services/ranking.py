"""Ordering eligible donors by their chance to donate."""

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel

from app.deps import Deps
from app.domain.models import BloodRequest, Donor
from app.ml.features import DonorHistory, build_histories, showup_features
from app.ml.predict import show_up_score, top_reasons
from app.services.areas import AreaMap

logger = logging.getLogger(__name__)


class RankedDonor(BaseModel):
    """An eligible donor with score and explanation."""

    donor: Donor
    score: float
    model_version: str
    features: dict[str, float]
    reasons: list[str]
    past_contacts: int = 0


@dataclass(frozen=True)
class RankContext:
    """Everything ranking needs besides the donors and the request."""

    now: datetime
    areas: AreaMap
    model: dict | None = None
    prior_yes_rate: float = 0.5
    histories: dict[str, DonorHistory] = field(default_factory=dict)

    @classmethod
    def load(cls, deps: Deps) -> "RankContext":
        prior = deps.recruitment.prior_yes_rate
        return cls(
            now=deps.clock.now(),
            areas=deps.areas,
            model=deps.model_store.load("showup"),
            prior_yes_rate=prior,
            histories=build_histories(
                deps.repos.contacts.all_finished(), deps.repos.bookings.all(), prior
            ),
        )

    def history(self, donor_id: str) -> DonorHistory:
        return self.histories.get(donor_id) or DonorHistory(prior_yes_rate=self.prior_yes_rate)


def rank_donors(candidates: list[Donor], req: BloodRequest, ctx: RankContext) -> list[RankedDonor]:
    """Score and sort donors, best first. Equal scores are sorted by donor id.

    ``candidates`` must already have passed the eligibility rules.
    """
    ranked = []
    for donor in candidates:
        history = ctx.history(donor.donor_id)
        features = showup_features(donor, req, ctx.now, history, ctx.areas)
        if any(math.isnan(value) for value in features.values()):
            logger.warning(
                "Donor skipped, a feature is missing request_id=%s donor_id=%s",
                req.request_id,
                donor.donor_id,
            )
            continue
        score, version = show_up_score(features, ctx.model)
        ranked.append(
            RankedDonor(
                donor=donor,
                score=score,
                model_version=version,
                features=features,
                reasons=top_reasons(features, ctx.model),
                past_contacts=history.contacts,
            )
        )
    return sorted(ranked, key=lambda r: (-r.score, r.donor.donor_id))
