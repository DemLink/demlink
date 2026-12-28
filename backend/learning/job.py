"""Weekly learning job (docs/03-data-flows.md section 8).

Each step is independent. When one fails, the others still run and the models
in use stay in use.
"""

import json
import logging
from collections.abc import Callable
from datetime import datetime

import pandas as pd
from pydantic import BaseModel, Field

from app.deps import Deps
from app.domain.errors import InvalidState
from app.ml.dataset import CSV_COLUMNS, build_training_rows
from app.services.buffers import learn_buffers
from app.services.campaigns import recommend
from app.services.forecasting import update_forecasts
from app.services.weeks import current_week, shift_week
from learning import train_campaign, train_showup
from learning.common import TrainingRefused

logger = logging.getLogger(__name__)


class LearningReport(BaseModel):
    """What one run did. Contains totals only, never donor data."""

    started_at: datetime
    finished_at: datetime
    showup: dict = Field(default_factory=dict)
    campaign: dict = Field(default_factory=dict)
    buffer: dict = Field(default_factory=dict)
    forecasts_written: int = 0
    recommendations_written: int = 0
    skipped: list[str] = Field(default_factory=list)


def run_learning(deps: Deps) -> LearningReport:
    """Retrain the models, learn the buffers, and refresh forecasts and recommendations."""
    started = deps.clock.now()
    skipped: list[str] = []
    next_week = shift_week(current_week(started), 1)

    def run(name: str, step: Callable[[], object], default: object) -> object:
        try:
            return step()
        except (TrainingRefused, InvalidState) as exc:
            skipped.append(f"{name}: {exc}")
        except Exception as exc:  # noqa: BLE001 - later steps must still run
            logger.exception("Learning step failed: %s", name)
            skipped.append(f"{name}: failed with {type(exc).__name__}")
        return default

    showup = run("showup", lambda: learn_showup(deps), {})
    campaign = run("campaign", lambda: learn_campaign(deps), {})
    buffer = run("buffer", lambda: _learn_buffer(deps), {})
    forecasts = run("forecasts", lambda: update_forecasts(next_week, deps), 0)
    recommendations = run("recommendations", lambda: len(recommend(next_week, deps)), 0)

    report = LearningReport(
        started_at=started,
        finished_at=deps.clock.now(),
        showup=showup,
        campaign=campaign,
        buffer=buffer,
        forecasts_written=forecasts,
        recommendations_written=recommendations,
        skipped=skipped,
    )
    deps.model_store.save("report", {"kind": "report", **report.model_dump(mode="json")})
    return report


def learn_showup(deps: Deps, df: pd.DataFrame | None = None) -> dict:
    """Train the show-up model and store it. Returns version and metrics."""
    if df is None:
        df = pd.DataFrame(build_training_rows(deps.repos), columns=CSV_COLUMNS)
    current = deps.model_store.load("showup")
    model, metrics, promoted = train_showup.train(df, current, _now_text(deps))
    version = deps.model_store.save("showup", model, make_current=promoted)
    return {"version": version, **metrics}


def learn_campaign(deps: Deps) -> dict:
    """Train the campaign model and store it.

    The newest model is always used (ADR-022). ``promoted`` in the metrics only
    says whether it did better than the simpler methods.
    """
    df = train_campaign.campaigns_to_frame(deps.repos.campaigns.all())
    model, metrics, _ = train_campaign.train(df, deps.campaign_rules, _now_text(deps))
    version = deps.model_store.save("campaign", model)
    return {"version": version, **metrics}


def _learn_buffer(deps: Deps) -> dict:
    learned = {**learn_buffers(deps.repos), "trained_at": _now_text(deps)}
    deps.model_store.save("buffer", learned)
    return learned["buffers"]


def _now_text(deps: Deps) -> str:
    return deps.clock.now().isoformat(timespec="seconds")


def handler(event: dict, context: object) -> dict:
    """Entry point of the learning function on AWS."""
    from app.config import load_settings
    from app.container import build_deps

    settings = load_settings()
    logging.getLogger().setLevel(settings.log_level)
    report = run_learning(build_deps(settings))
    return json.loads(report.model_dump_json())
