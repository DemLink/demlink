"""Show-up score in plain Python (docs/06-ai-ml.md sections 2.6 to 2.8).

The model is a JSON file with one weight per feature. No ML library is needed
to use it. Without a valid model, nearer donors simply score higher.
"""

import logging
import math

from app.ml.features import FEATURE_NAMES

logger = logging.getLogger(__name__)

BASELINE_VERSION = "baseline"
_ARRAYS = ("mean", "scale", "weights")
_MAX_EXPONENT = 60.0


def is_valid_model(model: dict | None) -> bool:
    """Check that the model fits the features this code computes."""
    if not model or model.get("kind") != "showup":
        return False
    if model.get("features") != list(FEATURE_NAMES) or not model.get("version"):
        return False
    try:
        arrays = [[float(value) for value in model[name]] for name in _ARRAYS]
        numbers = [float(model["bias"]), *(value for array in arrays for value in array)]
    except (KeyError, TypeError, ValueError):
        return False
    return (
        all(len(array) == len(FEATURE_NAMES) for array in arrays)
        and all(math.isfinite(number) for number in numbers)
        and all(scale > 0 for scale in arrays[1])
    )


def show_up_score(features: dict[str, float], model: dict | None) -> tuple[float, str]:
    """Return the chance that this donor donates, and the model version used."""
    if not is_valid_model(model):
        if model:
            logger.warning("Show-up model is not valid, using the baseline")
        return 1 / (1 + features["distance_km"]), BASELINE_VERSION
    z = float(model["bias"]) + sum(contributions(features, model).values())
    z = max(-_MAX_EXPONENT, min(_MAX_EXPONENT, z))
    return 1 / (1 + math.exp(-z)), model["version"]


def contributions(features: dict[str, float], model: dict) -> dict[str, float]:
    """How much each feature moves the score up or down."""
    rows = zip(FEATURE_NAMES, model["weights"], model["mean"], model["scale"], strict=True)
    return {name: w * (features[name] - mean) / scale for name, w, mean, scale in rows}


def top_reasons(features: dict[str, float], model: dict | None, k: int = 2) -> list[str]:
    """Explain a score with at most ``k`` short phrases for staff.

    Only facts about the donor are used. Age is never given as a reason, and
    the request's own properties are the same for every donor.
    """
    phrases = _phrases(features)
    if not is_valid_model(model):
        return [phrases["distance_km"]]
    helpful = sorted(
        ((value, name) for name, value in contributions(features, model).items() if value > 0),
        reverse=True,
    )
    reasons = [phrases[name] for _, name in helpful if name in phrases]
    return reasons[:k]


def _phrases(features: dict[str, float]) -> dict[str, str]:
    """Phrases for the features that say something positive about this donor."""
    distance = features["distance_km"]
    phrases = {
        "distance_km": (
            "lives in the centre's area" if distance < 1 else f"lives {distance:.0f} km away"
        )
    }
    donations = int(features["past_donations"])
    if donations:
        phrases["past_donations"] = f"donated {donations} time{'s' if donations > 1 else ''} before"
    if features["past_yes_rate"] > 0.5:
        phrases["past_yes_rate"] = f"said yes to {features['past_yes_rate']:.0%} of past requests"
    if features["days_since_last_contact"] >= 60:
        phrases["days_since_last_contact"] = "not contacted recently"
    return phrases
