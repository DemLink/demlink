"""Rule-based campaign score R (docs/06-ai-ml.md section 3.3).

Every factor is scaled to 0..1 across the compared areas, multiplied by its
weight and added up. The parts are kept, so staff can see why an area leads.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from app.campaign_config import FACTORS, CampaignRulesConfig


@dataclass(frozen=True)
class AreaCandidate:
    """One area with the raw value of every factor."""

    area_id: str
    factors: Mapping[str, float]


@dataclass(frozen=True)
class ScoredCandidate:
    area_id: str
    score: float
    factors: dict[str, dict[str, float]]  # value, normalized, weight and contribution

    def top_factors(self, k: int = 2) -> list[str]:
        """Names of the factors that added most to the score."""
        ordered = sorted(FACTORS, key=lambda name: -self.factors[name]["contribution"])
        return [name for name in ordered if self.factors[name]["contribution"] > 0][:k]


def rule_factors(features: Mapping[str, float], cfg: CampaignRulesConfig) -> dict[str, float]:
    """Raw factor values from a campaign feature snapshot."""
    return {
        "donor_supply": features["eligible_donors_type"],
        "past_turnout_rate": features["past_turnout_rate"],
        "engagement": features["engagement"],
        "campaign_recency": min(features["days_since_last_campaign"], cfg.recency_cap_days),
        "availability": features["availability"],
    }


def rule_scores(candidates: list[AreaCandidate], cfg: CampaignRulesConfig) -> list[ScoredCandidate]:
    """Score the areas against each other, best first."""
    if not candidates:
        return []
    normalized = {name: _normalize([c.factors[name] for c in candidates]) for name in FACTORS}
    scored = []
    for index, candidate in enumerate(candidates):
        factors = {
            name: {
                "value": float(candidate.factors[name]),
                "normalized": normalized[name][index],
                "weight": cfg.weights[name],
                "contribution": cfg.weights[name] * normalized[name][index],
            }
            for name in FACTORS
        }
        score = min(1.0, sum(part["contribution"] for part in factors.values()))
        scored.append(ScoredCandidate(candidate.area_id, score, factors))
    return sorted(scored, key=lambda s: (-s.score, s.area_id))


def _normalize(values: list[float]) -> list[float]:
    """Scale to 0..1. Equal values say nothing, so all of them become 0.5."""
    low, high = min(values), max(values)
    if high - low < 1e-12:
        return [0.5] * len(values)
    return [(value - low) / (high - low) for value in values]
