"""Training of the show-up model (docs/06-ai-ml.md section 2).

``train`` fits a logistic regression, compares it with "nearest donor first"
and with the model in use, and returns the model as plain JSON values.
"""

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.dataset import CSV_COLUMNS
from app.ml.features import FEATURE_NAMES
from app.ml.predict import is_valid_model, show_up_score
from learning.common import TrainingRefused, require_columns, time_split, utc_now_text

MIN_ROWS = 200
TOP_K = 10


def fit(train_df: pd.DataFrame) -> Pipeline:
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    return model.fit(train_df[list(FEATURE_NAMES)].to_numpy(), train_df["donated"])


def train(
    df: pd.DataFrame, current_model: dict | None = None, trained_at: str | None = None
) -> tuple[dict, dict, bool]:
    """Return ``(model, metrics, promoted)``.

    The new model is promoted when it is at least as good as the current one on
    the same test data. A first model must beat the distance baseline.
    """
    require_columns(df, CSV_COLUMNS)
    train_df, test_df = time_split(df, "sent_at")
    for part, name in ((train_df, "training"), (test_df, "test")):
        if part["donated"].nunique() < 2:
            raise TrainingRefused(f"The {name} data needs both donated and not donated rows")

    pipeline = fit(train_df)
    scores = pipeline.predict_proba(test_df[list(FEATURE_NAMES)].to_numpy())[:, 1]
    nearest = -test_df["distance_km"].to_numpy()
    metrics = {
        "test_auc": round(float(roc_auc_score(test_df["donated"], scores)), 4),
        "baseline_auc": round(float(roc_auc_score(test_df["donated"], nearest)), 4),
        "top10_model": round(top_k_donors(test_df, scores), 3),
        "top10_baseline": round(top_k_donors(test_df, nearest), 3),
        "mean_predicted": round(float(scores.mean()), 4),
        "mean_actual": round(float(test_df["donated"].mean()), 4),
        "positive_rate": round(float(df["donated"].mean()), 4),
        "n_train": len(train_df),
        "n_test": len(test_df),
        "low_data": len(df) < MIN_ROWS,
    }
    promoted = metrics["test_auc"] > metrics["baseline_auc"]
    if is_valid_model(current_model):
        current_scores = [
            show_up_score(row, current_model)[0]
            for row in test_df[list(FEATURE_NAMES)].to_dict("records")
        ]
        current_auc = round(float(roc_auc_score(test_df["donated"], current_scores)), 4)
        metrics["current_auc"] = current_auc
        promoted = not metrics["low_data"] and metrics["test_auc"] >= current_auc
    metrics["promoted"] = promoted
    return _export(pipeline, metrics, trained_at or utc_now_text()), metrics, promoted


def top_k_donors(df: pd.DataFrame, scores, k: int = TOP_K) -> float:
    """Mean number of real donors among the ``k`` best scores of each request."""
    ranked = df.assign(score=scores).sort_values("score", ascending=False, kind="stable")
    best = ranked.groupby("request_id").head(k)
    return float(best.groupby("request_id")["donated"].sum().mean())


def _export(pipeline: Pipeline, metrics: dict, trained_at: str) -> dict:
    scaler, regression = pipeline[0], pipeline[-1]
    return {
        "kind": "showup",
        "features": list(FEATURE_NAMES),
        "mean": scaler.mean_.tolist(),
        "scale": scaler.scale_.tolist(),
        "weights": regression.coef_[0].tolist(),
        "bias": float(regression.intercept_[0]),
        "metrics": metrics,
        "trained_at": trained_at,
        "data_source": "simulated",
    }
