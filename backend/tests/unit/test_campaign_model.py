"""Campaign turnout model M2 and its training."""

import random
from datetime import date, timedelta

import pytest

from app.ml.campaign_model import (
    CAMPAIGN_FEATURES,
    is_valid_campaign_model,
    m2_predict,
    time_features,
)

FEATURES = {
    "eligible_donors_type": 20.0,
    "eligible_donors_all": 50.0,
    "m1_expected": 6.0,
    "past_turnout_mean": 2.0,
    "days_since_last_campaign": 40.0,
    **time_features(date(2026, 12, 26), is_morning=True),
}


def _model(**changes) -> dict:
    size = len(CAMPAIGN_FEATURES)
    base = {
        "kind": "campaign",
        "features": list(CAMPAIGN_FEATURES),
        "mean": [0.0] * size,
        "scale": [1.0] * size,
        "coef": [0.0] * size,
        "intercept": 1.0,
    }
    return {**base, **changes}


def test_time_features() -> None:
    assert FEATURES["is_weekend"] == 1.0
    assert (FEATURES["month_sin"], FEATURES["month_cos"]) == (0.0, 1.0)
    assert time_features(date(2026, 12, 25), False)["is_weekend"] == pytest.approx(0)


def test_prediction_and_its_limit() -> None:
    assert m2_predict(FEATURES, _model()) == pytest.approx(2.71828, abs=1e-4)
    assert m2_predict(FEATURES, _model(intercept=5000.0)) == 20.0


@pytest.mark.parametrize(
    "changes",
    [
        {"kind": "showup"},
        {"features": ["age"]},
        {"coef": [1.0]},
        {"scale": [0.0] * len(CAMPAIGN_FEATURES)},
        {"intercept": float("nan")},
        {"intercept": None},
    ],
)
def test_invalid_models(changes) -> None:
    assert is_valid_campaign_model(_model())
    assert not is_valid_campaign_model(_model(**changes))
    assert not is_valid_campaign_model(None)


# --- Training ---


def _frame(weekend_effect: float, weeks: int = 40):
    """Campaigns whose turnout depends on the weekend, which M1 and R cannot see."""
    pd = pytest.importorskip("pandas")
    from learning.train_campaign import COLUMNS

    rng = random.Random(4)
    rows = []
    for number in range(weeks * 6):
        day = date(2026, 1, 5) + timedelta(weeks=number // 6, days=number % 6 + 1)
        eligible = rng.randint(20, 40)
        weekend = float(day.weekday() >= 5)
        rows.append(
            {
                "campaign_id": f"c{number}",
                "week": f"w{number // 6:02d}",
                "date": day.isoformat(),
                "area_id": f"a{number % 6}",
                "eligible_donors_type": eligible,
                "eligible_donors_all": eligible * 2,
                "m1_expected": eligible * 0.3,
                "past_turnout_mean": rng.uniform(2, 3),
                "days_since_last_campaign": rng.randint(5, 180),
                **time_features(day, rng.random() < 0.5),
                "past_turnout_rate": rng.uniform(0.1, 0.2),
                "engagement": rng.uniform(0.4, 0.6),
                "availability": rng.uniform(0.5, 1),
                "donations": round(eligible * 0.1 * (1 + weekend * weekend_effect)),
            }
        )
    return pd.DataFrame(rows, columns=COLUMNS)


def test_plain_python_equals_scikit_learn() -> None:
    df = _frame(3)
    from learning.common import time_split
    from learning.train_campaign import fit, train

    model, _, _ = train(df)
    rows = df.sample(20, random_state=1)[list(CAMPAIGN_FEATURES)]
    expected = fit(time_split(df, "date")[0]).predict(rows.to_numpy())
    actual = [m2_predict(row, model) for row in rows.to_dict("records")]
    assert actual == pytest.approx(list(expected), abs=1e-4)
    assert is_valid_campaign_model(model)


def test_promoted_only_when_better() -> None:
    from learning.train_campaign import train

    _, metrics, promoted = train(_frame(3))
    assert promoted
    assert metrics["mae"] < metrics["m1_mae"]
    assert metrics["model_top1_hit"] >= metrics["rule_top1_hit"]

    no_signal = _frame(0)
    no_signal["donations"] = [round(v) for v in no_signal["m1_expected"]]
    _, metrics, promoted = train(no_signal)
    assert not promoted and metrics["promoted"] is False


def test_too_few_campaigns() -> None:
    df = _frame(1, weeks=8)
    from learning.common import TrainingRefused
    from learning.train_campaign import train

    with pytest.raises(TrainingRefused, match="at least 50"):
        train(df)


def test_ranking_measures() -> None:
    pd = pytest.importorskip("pandas")
    from learning.train_campaign import mean_spearman, top1_hit_rate

    df = pd.DataFrame({"week": ["a", "a", "a", "b", "b", "c"], "donations": [3, 2, 1, 5, 6, 9]})
    assert top1_hit_rate(df, [3, 2, 1, 9, 1, 0]) == 0.5  # week c has nothing to compare
    assert mean_spearman(df, [3, 2, 1, 9, 1, 0]) == pytest.approx(0)
