"""Training of the show-up model: export, comparison and promotion."""

import random

import pytest

pytest.importorskip("sklearn", reason="needs learning/requirements.txt")
import pandas as pd

from app.config import load_settings
from app.container import build_deps
from app.ml.dataset import CSV_COLUMNS, build_training_rows
from app.ml.features import FEATURE_NAMES
from app.ml.predict import is_valid_model, show_up_score
from learning.common import TrainingRefused, time_split
from learning.train_showup import fit, top_k_donors, train
from simulator.simulate import seed_database


@pytest.fixture(scope="module")
def history(tmp_path_factory) -> pd.DataFrame:
    """The history that ``seed --donors 500 --requests 200 --seed 42`` creates."""
    path = tmp_path_factory.mktemp("seed") / "demlink.db"
    deps = build_deps(load_settings({"SQLITE_PATH": str(path)}))
    seed_database(deps, 500, 200, seed=42)
    return pd.DataFrame(build_training_rows(deps.repos), columns=CSV_COLUMNS)


def _with_version(model: dict) -> dict:
    return {**model, "version": "showup-test"}


def test_model_beats_the_distance_baseline(history) -> None:
    model, metrics, promoted = train(history)
    assert is_valid_model(_with_version(model))
    assert metrics["test_auc"] > metrics["baseline_auc"]
    assert metrics["top10_model"] > metrics["top10_baseline"]
    assert (promoted, metrics["low_data"]) == (True, False)
    assert model["metrics"] == metrics and model["data_source"] == "simulated"
    # Wave sizes use the sum of the scores, so their level must be about right.
    assert metrics["mean_predicted"] == pytest.approx(metrics["mean_actual"], abs=0.08)


def test_learned_directions_make_sense(history) -> None:
    model, _, _ = train(history)
    weights = dict(zip(FEATURE_NAMES, model["weights"], strict=True))
    assert weights["distance_km"] < 0 < weights["past_yes_rate"]
    assert weights["past_donations"] > 0


def test_plain_python_scores_equal_scikit_learn(history) -> None:
    model, _, _ = train(history)
    pipeline = fit(time_split(history, "sent_at")[0])
    rows = history.sample(20, random_state=1)[list(FEATURE_NAMES)]
    expected = pipeline.predict_proba(rows.to_numpy())[:, 1]
    actual = [show_up_score(row, _with_version(model))[0] for row in rows.to_dict("records")]
    assert actual == pytest.approx(list(expected), abs=1e-4)


def test_split_is_by_time(history) -> None:
    train_df, test_df = time_split(history.sample(frac=1, random_state=3), "sent_at")
    assert train_df["sent_at"].max() <= test_df["sent_at"].min()
    assert len(train_df) == int(len(history) * 0.8)


def test_promotion_depends_on_the_current_model(history) -> None:
    good, good_metrics, _ = train(history)
    shuffled = history.assign(donated=history["donated"].sample(frac=1, random_state=5).to_numpy())
    bad, _, _ = train(shuffled)

    _, metrics, promoted = train(history, _with_version(bad))
    assert promoted and metrics["current_auc"] < metrics["test_auc"]

    weak = history.assign(**{name: 1.0 for name in FEATURE_NAMES if name != "age"})
    _, metrics, promoted = train(weak.assign(sent_at=history["sent_at"]), None)
    assert metrics["test_auc"] < good_metrics["test_auc"]

    # Labels in the training part are shuffled, the test part is real.
    cut = int(len(history) * 0.8)
    ordered = history.sort_values("sent_at", kind="stable").reset_index(drop=True)
    labels = ordered["donated"].tolist()
    head = labels[:cut]
    random.Random(1).shuffle(head)
    worse = ordered.assign(donated=head + labels[cut:])
    _, metrics, promoted = train(worse, _with_version(good))
    assert metrics["test_auc"] < metrics["current_auc"]
    assert promoted is False


def test_same_data_gives_a_model_that_is_as_good(history) -> None:
    model, _, _ = train(history)
    _, metrics, promoted = train(history, _with_version(model))
    assert metrics["test_auc"] == metrics["current_auc"] and promoted


def test_little_data_never_replaces_a_model(history) -> None:
    model, _, _ = train(history)
    _, metrics, promoted = train(history.head(150), _with_version(model))
    assert metrics["low_data"] and not promoted


def test_unusable_data_is_refused(history) -> None:
    with pytest.raises(TrainingRefused, match="age"):
        train(history.drop(columns=["age"]))
    with pytest.raises(TrainingRefused, match="donated"):
        train(history.assign(donated=0))
    with pytest.raises(TrainingRefused):
        train(history.head(0))


def test_top_k() -> None:
    df = pd.DataFrame({"request_id": ["a", "a", "a", "b"], "donated": [1, 0, 1, 1]})
    assert top_k_donors(df, [0.9, 0.8, 0.1, 0.5], k=2) == 1.0
    assert top_k_donors(df, [0.9, 0.1, 0.8, 0.5], k=2) == 1.5
