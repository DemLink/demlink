"""Show-up score, model checks and explanations."""

import copy
import json
import math
from pathlib import Path

import pytest

from app.ml.features import FEATURE_NAMES
from app.ml.predict import is_valid_model, show_up_score, top_reasons

FIXTURE = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "showup_model_test.json").read_text()
)
MODEL = FIXTURE["model"]


def _features(**changes) -> dict[str, float]:
    base = dict(zip(FEATURE_NAMES, (2.0, 3.0, 0.8, 0.0, 365.0, 1.0, 1.0, 30.0), strict=True))
    return {**base, **changes}


def test_scores_equal_the_scikit_learn_reference() -> None:
    assert len(FIXTURE["rows"]) == 20
    for row in FIXTURE["rows"]:
        score, version = show_up_score(row["features"], MODEL)
        assert score == pytest.approx(row["probability"], abs=1e-4)
        assert version == MODEL["version"]


def test_baseline_without_model() -> None:
    assert show_up_score(_features(distance_km=1.0), None) == (0.5, "baseline")
    assert show_up_score(_features(distance_km=0.0), None) == (1.0, "baseline")


@pytest.mark.parametrize(
    "damage",
    [
        {"kind": "campaign"},
        {"features": list(FEATURE_NAMES[:-1])},
        {"weights": [0.1]},
        {"bias": math.nan},
        {"scale": [0.0] * 8},
        {"mean": None},
        {"version": ""},
    ],
)
def test_damaged_model_falls_back_to_baseline(damage) -> None:
    model = {**copy.deepcopy(MODEL), **damage}
    assert not is_valid_model(model)
    assert show_up_score(_features(distance_km=1.0), model) == (0.5, "baseline")


def test_extreme_values_stay_between_0_and_1() -> None:
    score, _ = show_up_score(_features(past_donations=1e9), MODEL)
    assert 0.0 <= score <= 1.0


def test_reasons_are_true_and_never_mention_age() -> None:
    model = {
        **MODEL,
        "mean": [5.0, 1.0, 0.5, 0.1, 100.0, 0.5, 0.5, 20.0],
        "scale": [1.0] * 8,
        "weights": [-1.0, 0.5, 5.0, -0.1, 0.0, 9.0, 9.0, 9.0],
    }
    assert top_reasons(_features(), model) == [
        "lives 2 km away",
        "said yes to 80% of past requests",
    ]
    new_donor = _features(past_donations=0, past_yes_rate=0.5)
    assert "donated 0 times before" not in top_reasons(new_donor, model, k=5)
    assert top_reasons(_features(distance_km=0.0), None) == ["lives in the centre's area"]
