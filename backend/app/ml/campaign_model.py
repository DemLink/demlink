"""Campaign turnout model M2 in plain Python (docs/06-ai-ml.md section 3.4).

A Poisson regression with a log link, so the expected number of donations is
``exp(intercept + sum of coefficient * scaled feature)``.
"""

import logging
import math
from datetime import date

logger = logging.getLogger(__name__)

CAMPAIGN_FEATURES: tuple[str, ...] = (
    "eligible_donors_type",
    "eligible_donors_all",
    "m1_expected",
    "past_turnout_mean",
    "days_since_last_campaign",
    "is_weekend",
    "is_morning",
    "month_sin",
    "month_cos",
)
MAX_DAYS_SINCE_CAMPAIGN = 180.0
_ARRAYS = ("mean", "scale", "coef")
_MAX_EXPONENT = 60.0


def time_features(day: date, is_morning: bool) -> dict[str, float]:
    """The part of the features that depends only on when the campaign is held."""
    angle = 2 * math.pi * day.month / 12
    return {
        "is_weekend": float(day.weekday() >= 5),
        "is_morning": float(is_morning),
        "month_sin": round(math.sin(angle), 6),
        "month_cos": round(math.cos(angle), 6),
    }


def is_valid_campaign_model(model: dict | None) -> bool:
    """Check that the model fits the features this code computes."""
    if not model or model.get("kind") != "campaign":
        return False
    if model.get("features") != list(CAMPAIGN_FEATURES):
        return False
    try:
        arrays = [[float(value) for value in model[name]] for name in _ARRAYS]
        numbers = [float(model["intercept"]), *(value for array in arrays for value in array)]
    except (KeyError, TypeError, ValueError):
        return False
    return (
        all(len(array) == len(CAMPAIGN_FEATURES) for array in arrays)
        and all(math.isfinite(number) for number in numbers)
        and all(scale > 0 for scale in arrays[1])
    )


def contributions(features: dict[str, float], model: dict) -> dict[str, float]:
    """How much each feature raises or lowers the prediction (log scale)."""
    rows = zip(CAMPAIGN_FEATURES, model["coef"], model["mean"], model["scale"], strict=True)
    return {name: c * (features[name] - mean) / scale for name, c, mean, scale in rows}


def m2_predict(features: dict[str, float], model: dict) -> float:
    """Expected donations. Never more than the number of eligible donors."""
    z = float(model["intercept"]) + sum(contributions(features, model).values())
    expected = math.exp(min(z, _MAX_EXPONENT))
    return min(expected, float(features["eligible_donors_type"]))
