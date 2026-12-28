"""Where and when to hold donation campaigns (docs/06-ai-ml.md section 3).

Three methods exist. R is a transparent weighted score. M1 adds up show-up
scores. M2 is a model trained on past campaigns. Only M2 recommends. R is kept
for comparison and never replaces it (ADR-022). Without a trained M2 there are
no recommendations. The system only recommends. Staff decide.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from app.campaign_config import Slot
from app.deps import Deps
from app.domain.enums import RecommendationMethod, RecommendationStatus
from app.domain.errors import InvalidState, NotFound, ValidationFailed
from app.domain.models import Campaign, CampaignRecommendation, StaffUser
from app.localtime import local_date
from app.ml.campaign_model import contributions, is_valid_campaign_model, m2_predict
from app.ml.features import build_histories
from app.services.campaign_features import CampaignContext
from app.services.campaign_scoring import (
    AreaCandidate,
    ScoredCandidate,
    rule_factors,
    rule_scores,
)
from app.services.forecasting import expected_shortage
from app.services.weeks import monday_of

logger = logging.getLogger(__name__)

NO_MODEL = "No campaign model is trained yet"

_FACTOR_PHRASES: dict[str, Callable[[dict[str, float]], str]] = {
    "donor_supply": lambda f: f"{f['eligible_donors_type']:.0f} donors there may donate now",
    "past_turnout_rate": lambda f: (
        f"past campaigns reached {f['past_turnout_rate']:.0%} of the eligible donors"
    ),
    "engagement": lambda f: f"these donors say yes to {f['engagement']:.0%} of requests",
    "campaign_recency": lambda f: (
        "no campaign there for a long time"
        if f["days_since_last_campaign"] >= 90
        else f"the last campaign there was {f['days_since_last_campaign']:.0f} days ago"
    ),
    "availability": lambda f: f"{f['availability']:.0%} of them were not contacted recently",
}
_MODEL_PHRASES: dict[str, Callable[[dict[str, float]], str]] = {
    "eligible_donors_type": _FACTOR_PHRASES["donor_supply"],
    "eligible_donors_all": lambda f: f"{f['eligible_donors_all']:.0f} eligible donors in total",
    "m1_expected": lambda f: "many of these donors are likely to come",
    "past_turnout_mean": lambda f: (
        f"past campaigns there brought {f['past_turnout_mean']:.1f} donations on average"
    ),
    "days_since_last_campaign": _FACTOR_PHRASES["campaign_recency"],
    "is_weekend": lambda f: "weekend campaigns bring more donors",
}


@dataclass(frozen=True)
class _Plan:
    """The best day and slot found for one area."""

    day: date
    slot: Slot
    features: dict[str, float]
    expected: float


def load_context(deps: Deps) -> CampaignContext:
    """Donors and campaign history as they are now."""
    prior = deps.recruitment.prior_yes_rate
    return CampaignContext(
        now=deps.clock.now(),
        areas=deps.areas,
        cfg=deps.campaign_rules,
        rules_cfg=deps.rules_cfg,
        prior_yes_rate=prior,
        model=deps.model_store.load("showup"),
        donors=deps.repos.donors.list_opted_in(),
        histories=build_histories(
            deps.repos.contacts.all_finished(), deps.repos.bookings.all(), prior
        ),
        past=deps.repos.campaigns.all(),
    )


def recommend(week: str, deps: Deps, top_n: int | None = None) -> list[CampaignRecommendation]:
    """Compute and save the recommendations for ``week``.

    Earlier proposals for the week are replaced. Recommendations that staff
    already accepted, rejected or completed stay as they are. Raises
    ``InvalidState`` and changes nothing when there is no trained model.
    """
    days = _open_days(week, deps)
    model = deps.model_store.load("campaign")
    if not is_valid_campaign_model(model):
        raise InvalidState(NO_MODEL)
    top_n = top_n or deps.campaign_rules.top_n
    ctx = load_context(deps)

    proposals = []
    for blood_type in target_blood_types(week, ctx, deps):
        proposals.extend(_recommend_type(week, blood_type, days, ctx, model, deps)[:top_n])

    decided = set()
    for old in deps.repos.recommendations.list(week=week):
        if old.status == RecommendationStatus.PROPOSED:
            deps.repos.recommendations.delete(old.rec_id)
        else:
            decided.add(old.rec_id)
    saved = [rec for rec in proposals if rec.rec_id not in decided]
    for rec in saved:
        deps.repos.recommendations.put(rec)
    logger.info("Campaign recommendations saved week=%s count=%d", week, len(saved))
    return saved


def target_blood_types(week: str, ctx: CampaignContext, deps: Deps) -> list[str]:
    """Blood types with the largest expected shortage that a campaign can help with."""
    shortage = expected_shortage(week, deps)
    short = sorted((t for t in shortage if shortage[t] > 0), key=lambda t: (-shortage[t], t))
    possible = [t for t in short if ctx.candidate_areas([t])]
    for blood_type in set(short) - set(possible):
        logger.info("No area has enough %s donors for a campaign", blood_type)
    if not possible:
        logger.info("No campaign is recommended for week %s", week)
    return possible[: deps.campaign_rules.target_types_count]


def decide(
    rec_id: str, accept: bool, location: str | None, user: StaffUser, deps: Deps
) -> CampaignRecommendation:
    """Staff accept or reject a proposal. Nothing is scheduled automatically."""
    rec = _get(rec_id, deps)
    if rec.status != RecommendationStatus.PROPOSED:
        raise InvalidState(f"This recommendation is already {rec.status.value}")
    status = RecommendationStatus.ACCEPTED if accept else RecommendationStatus.REJECTED
    rec = rec.model_copy(
        update={
            "status": status,
            "location": location,
            "decided_by": user.user_id,
            "decided_at": deps.clock.now(),
        }
    )
    deps.repos.recommendations.put(rec)
    return rec


def record_result(rec_id: str, actual_donations: int, deps: Deps) -> CampaignRecommendation:
    """Save how many people donated. The campaign becomes training data."""
    rec = _get(rec_id, deps)
    if rec.status != RecommendationStatus.ACCEPTED:
        raise InvalidState("Only an accepted campaign can get a result")
    if local_date(deps.clock.now()) < rec.suggested_date:
        raise InvalidState("The campaign has not taken place yet")
    is_morning = int(rec.suggested_time[:2]) < 12
    deps.repos.campaigns.add(
        Campaign(
            campaign_id=f"cmp-{rec.rec_id}",
            area_id=rec.area_id,
            date=rec.suggested_date,
            slot="morning" if is_morning else "afternoon",
            target_blood_types=[rec.blood_type],
            features=rec.features,
            donations=actual_donations,
            source=f"recommendation:{rec.rec_id}",
        )
    )
    rec = rec.model_copy(
        update={"status": RecommendationStatus.DONE, "actual_donations": actual_donations}
    )
    deps.repos.recommendations.put(rec)
    return rec


def _get(rec_id: str, deps: Deps) -> CampaignRecommendation:
    rec = deps.repos.recommendations.get(rec_id)
    if rec is None:
        raise NotFound(f"Recommendation {rec_id} does not exist")
    return rec


def _open_days(week: str, deps: Deps) -> list[date]:
    """Days of the week that are still ahead."""
    monday, today = monday_of(week), local_date(deps.clock.now())
    days = [monday + timedelta(days=n) for n in range(7)]
    ahead = [day for day in days if day > today]
    if not ahead:
        raise ValidationFailed(f"Week {week} is over")
    return ahead


def _recommend_type(
    week: str,
    blood_type: str,
    days: list[date],
    ctx: CampaignContext,
    model: dict,
    deps: Deps,
) -> list[CampaignRecommendation]:
    """All candidate areas for one blood type, best first."""
    plans = {
        area_id: _best_plan_by_model(area_id, blood_type, days, ctx, model)
        for area_id in ctx.candidate_areas([blood_type])
    }
    # The rule score is only shown next to the recommendation, for comparison.
    scored = rule_scores(
        [AreaCandidate(a, rule_factors(plan.features, ctx.cfg)) for a, plan in plans.items()],
        ctx.cfg,
    )
    scored.sort(key=lambda s: (-plans[s.area_id].expected, s.area_id))

    registered = {
        area_id: sum(d.area_id == area_id and d.blood_type.value == blood_type for d in ctx.donors)
        for area_id in plans
    }
    recommendations = []
    for candidate in scored:
        plan = plans[candidate.area_id]
        area_name = deps.areas.areas[candidate.area_id].name
        donors = registered[candidate.area_id]
        recommendations.append(
            CampaignRecommendation(
                rec_id=f"c-{week}-{blood_type}-{candidate.area_id}",
                week=week,
                blood_type=blood_type,
                area_id=candidate.area_id,
                suggested_date=plan.day,
                suggested_time=f"{ctx.cfg.slots[plan.slot]:%H:%M}",
                donors_registered=donors,
                expected_donors=round(plan.expected, 1),
                rule_score=round(candidate.score, 4),
                method=RecommendationMethod.M2_MODEL,
                factors=candidate.factors,
                features=plan.features,
                reason=(
                    f"{donors} {blood_type} donors live in {area_name}. About "
                    f"{plan.expected:.0f} are expected to come on {plan.day:%A} {plan.slot}. "
                    f"{_reasons(candidate, plan.features, model)}"
                ),
            )
        )
    return recommendations


def _best_plan_by_model(
    area_id: str, blood_type: str, days: list[date], ctx: CampaignContext, model: dict
) -> _Plan:
    """Let M2 judge every day and slot. The earliest one wins a tie."""
    plans = []
    for day in days:
        for slot in ctx.cfg.slots:
            features = ctx.snapshot(area_id, [blood_type], day, slot == "morning")
            plans.append(_Plan(day, slot, features, m2_predict(features, model)))
    return max(plans, key=lambda plan: round(plan.expected, 6))


def _reasons(candidate: ScoredCandidate, features: dict[str, float], model: dict) -> str:
    """The two features that raised the prediction most.

    When none did, facts about the area follow, but not as reasons of the model.
    """
    parts = contributions(features, model)
    helpful = sorted((n for n in _MODEL_PHRASES if parts[n] > 0), key=lambda n: -parts[n])
    phrases = [
        _MODEL_PHRASES[name](features)
        for name in helpful
        if name != "is_weekend" or features["is_weekend"]
    ]
    if phrases:
        return f"Main reasons: {'; '.join(phrases[:2])}."
    facts = [_FACTOR_PHRASES[name](features) for name in candidate.top_factors()]
    return f"About the area: {'; '.join(facts)}."
