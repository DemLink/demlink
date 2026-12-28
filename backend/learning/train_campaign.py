"""Training of the campaign turnout model M2 (docs/06-ai-ml.md section 3.4).

``train`` fits a Poisson regression and compares three methods on the newest
20% of the campaigns: the rule score R, the show-up sum M1, and M2.
"""

from collections.abc import Callable

import numpy as np
import pandas as pd
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import mean_absolute_error, mean_poisson_deviance
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from app.campaign_config import CampaignRulesConfig, load_campaign_rules
from app.domain.models import Campaign
from app.ml.campaign_model import CAMPAIGN_FEATURES
from app.services.campaign_scoring import AreaCandidate, rule_factors, rule_scores
from app.services.weeks import week_of
from learning.common import TrainingRefused, require_columns, time_split, utc_now_text

MIN_CAMPAIGNS = 50
RULE_COLUMNS = ("past_turnout_rate", "engagement", "availability")
COLUMNS = ("campaign_id", "week", "date", "area_id", *CAMPAIGN_FEATURES, *RULE_COLUMNS, "donations")
_MIN_PREDICTION = 0.05  # the Poisson deviance is not defined for a prediction of 0


def campaigns_to_frame(campaigns: list[Campaign]) -> pd.DataFrame:
    """Campaigns with a complete feature snapshot as a table."""
    names = (*CAMPAIGN_FEATURES, *RULE_COLUMNS)
    rows = [
        {
            "campaign_id": c.campaign_id,
            "week": week_of(c.date),
            "date": c.date.isoformat(),
            "area_id": c.area_id,
            **{name: float(c.features[name]) for name in names},
            "donations": c.donations,
        }
        for c in campaigns
        if all(name in c.features for name in names)
    ]
    return pd.DataFrame(rows, columns=COLUMNS)


def fit(train_df: pd.DataFrame) -> Pipeline:
    model = make_pipeline(StandardScaler(), PoissonRegressor(alpha=1.0, max_iter=1000))
    return model.fit(train_df[list(CAMPAIGN_FEATURES)].to_numpy(), train_df["donations"])


def train(
    df: pd.DataFrame, rules: CampaignRulesConfig | None = None, trained_at: str | None = None
) -> tuple[dict, dict, bool]:
    """Return ``(model, metrics, promoted)``.

    ``promoted`` is true when M2 picks the best area at least as often as R and
    its error is smaller than that of M1. It is a quality note for staff. The
    newest model is used either way (ADR-022).
    """
    require_columns(df, COLUMNS)
    if len(df) < MIN_CAMPAIGNS:
        raise TrainingRefused(f"Only {len(df)} campaigns, at least {MIN_CAMPAIGNS} are needed")
    train_df, test_df = time_split(df, "date")
    if train_df["donations"].sum() == 0:
        raise TrainingRefused("No campaign in the training data has a donation")

    pipeline = fit(train_df)
    actual = test_df["donations"].to_numpy()
    eligible = test_df["eligible_donors_type"].to_numpy()
    predicted = pipeline.predict(test_df[list(CAMPAIGN_FEATURES)].to_numpy())
    m2 = np.clip(np.minimum(predicted, eligible), _MIN_PREDICTION, None)
    # M1 assumes a personal invitation. The ratio corrects it to campaign turnout.
    ratio = float(train_df["donations"].sum() / train_df["m1_expected"].sum())
    m1 = np.clip(test_df["m1_expected"].to_numpy() * ratio, _MIN_PREDICTION, None)
    rule = _rule_scores(test_df, rules or load_campaign_rules())

    metrics = {
        "mae": _rounded(mean_absolute_error(actual, m2)),
        "m1_mae": _rounded(mean_absolute_error(actual, m1)),
        "poisson_deviance": _rounded(mean_poisson_deviance(actual, m2)),
        "m1_poisson_deviance": _rounded(mean_poisson_deviance(actual, m1)),
        "m1_turnout_ratio": _rounded(ratio),
        "n_train": len(train_df),
        "n_test": len(test_df),
        "test_weeks": int(_weeks(test_df).ngroups),
    }
    for name, scores in (("rule", rule), ("m1", m1), ("model", m2)):
        metrics[f"{name}_top1_hit"] = _rounded(top1_hit_rate(test_df, scores))
        metrics[f"{name}_spearman"] = _rounded(mean_spearman(test_df, scores))
    promoted = (
        metrics["model_top1_hit"] >= metrics["rule_top1_hit"] and metrics["mae"] < metrics["m1_mae"]
    )
    metrics["promoted"] = promoted
    return _export(pipeline, metrics, trained_at or utc_now_text()), metrics, promoted


def top1_hit_rate(df: pd.DataFrame, scores) -> float:
    """Share of weeks in which the first choice had the highest turnout."""

    def hit(week: pd.DataFrame) -> float:
        chosen = week.loc[week["score"].idxmax(), "donations"]
        return float(chosen == week["donations"].max())

    return _mean_per_week(df, scores, hit)


def mean_spearman(df: pd.DataFrame, scores) -> float:
    """Mean rank correlation between score and turnout. 1 is a perfect order."""

    def correlation(week: pd.DataFrame) -> float:
        return week["score"].rank().corr(week["donations"].rank())

    return _mean_per_week(df, scores, correlation)


def _mean_per_week(df: pd.DataFrame, scores, measure: Callable[[pd.DataFrame], float]) -> float:
    values = [measure(week) for _, week in _weeks(df.assign(score=scores)) if len(week) > 1]
    return float(np.nanmean(values)) if values else float("nan")


def _weeks(df: pd.DataFrame):
    return df.groupby("week")


def _rule_scores(df: pd.DataFrame, rules: CampaignRulesConfig) -> np.ndarray:
    """R compares the campaigns of one week with each other."""
    scores = pd.Series(0.0, index=df.index)
    for _, week in _weeks(df):
        candidates = [
            AreaCandidate(str(index), rule_factors(row, rules))
            for index, row in week.to_dict("index").items()
        ]
        for candidate in rule_scores(candidates, rules):
            scores[int(candidate.area_id)] = candidate.score
    return scores.to_numpy()


def _export(pipeline: Pipeline, metrics: dict, trained_at: str) -> dict:
    scaler, regression = pipeline[0], pipeline[-1]
    return {
        "kind": "campaign",
        "features": list(CAMPAIGN_FEATURES),
        "mean": scaler.mean_.tolist(),
        "scale": scaler.scale_.tolist(),
        "coef": regression.coef_.tolist(),
        "intercept": float(regression.intercept_),
        "metrics": metrics,
        "trained_at": trained_at,
        "data_source": "simulated",
    }


def _rounded(value: float) -> float:
    return round(float(value), 4)
