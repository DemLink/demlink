"""The weekly learning job and the model endpoints."""

import pytest
from fastapi.testclient import TestClient

pytest.importorskip("sklearn", reason="needs learning/requirements.txt")

from app.adapters.local.clocks import FakeClock
from app.api.deps import get_deps
from app.api.main import create_app
from app.config import load_settings
from app.container import build_deps
from learning import job
from simulator.campaigns import seed_campaigns
from simulator.simulate import seed_database
from tests.conftest import START

BANK = {"X-Dev-User": "alice:bank_staff"}


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    folder = tmp_path_factory.mktemp("learning")
    settings = load_settings(
        {"SQLITE_PATH": str(folder / "demlink.db"), "MODEL_DIR": str(folder / "models")}
    )
    clock = FakeClock(START)
    deps = build_deps(settings, clock=clock)
    seed_database(deps, 500, 200, seed=42)
    first = job.run_learning(deps)
    clock.advance(minutes=1)
    seed_campaigns(deps, 400, seed=42)
    second = job.run_learning(deps)
    return deps, first, second


@pytest.fixture
def client(world):
    app = create_app()
    app.dependency_overrides[get_deps] = lambda: world[0]
    return TestClient(app)


def test_first_run_without_campaigns(world) -> None:
    _, first, _ = world
    assert first.showup["promoted"]
    assert first.campaign == {}
    assert first.skipped == [
        "campaign: Only 0 campaigns, at least 50 are needed",
        "recommendations: No campaign model is trained yet",
    ]
    assert first.forecasts_written == 8


def test_second_run_trains_everything(world) -> None:
    deps, _, second = world
    assert second.skipped == []
    assert second.campaign["n_train"] == 320
    better = (
        second.campaign["model_top1_hit"] >= second.campaign["rule_top1_hit"]
        and second.campaign["mae"] < second.campaign["m1_mae"]
    )
    assert second.campaign["promoted"] == better
    assert deps.model_store.load("campaign")["version"] == second.campaign["version"]
    assert 1.2 <= second.buffer["bole_centre"]["normal"] <= 2.5
    report = deps.model_store.load("report")
    assert report["showup"]["version"] == second.showup["version"]
    assert "tg-" not in str(report)


def test_a_weaker_campaign_model_is_still_used(world, monkeypatch) -> None:
    deps = world[0]
    train = job.train_campaign.train

    def weaker(*args):
        model, metrics, _ = train(*args)
        metrics["promoted"] = False
        return model, metrics, False

    monkeypatch.setattr(job.train_campaign, "train", weaker)
    result = job.learn_campaign(deps)
    assert result["promoted"] is False
    assert deps.model_store.load("campaign")["version"] == result["version"]


def test_metrics_endpoint(client, world) -> None:
    data = client.get("/model/metrics", headers=BANK).json()
    assert data["showup"]["current_version"] == world[2].showup["version"]
    assert data["showup"]["test_auc"] > data["showup"]["baseline_auc"]
    assert len(data["showup"]["history"]) >= 2
    assert data["campaign"]["mae"] is not None
    assert data["learned_buffer"]["bole_centre"]["normal"]
    forbidden = client.get("/model/metrics", headers={"X-Dev-User": "h:hospital_staff"})
    assert forbidden.status_code == 403


def test_metrics_before_any_training(deps) -> None:
    app = create_app()
    app.dependency_overrides[get_deps] = lambda: deps
    data = TestClient(app).get("/model/metrics", headers=BANK).json()
    assert (data["showup"], data["campaign"], data["learned_buffer"]) == (None, None, {})


def test_retrain_only_in_demo_mode(client, world) -> None:
    deps = world[0]
    before = len(deps.model_store.history("showup"))
    response = client.post("/model/retrain", headers=BANK)
    assert (response.status_code, response.json()) == (202, {"started": True})
    assert len(deps.model_store.history("showup")) == before + 1
    deps.config = deps.config.model_copy(update={"demo_mode": False})
    assert client.post("/model/retrain", headers=BANK).status_code == 403


def test_one_broken_step_does_not_stop_the_others(deps, monkeypatch) -> None:
    def broken(*args) -> None:
        raise RuntimeError("private detail")

    monkeypatch.setattr(job, "learn_buffers", broken)
    report = job.run_learning(deps)  # an empty database
    assert "buffer: failed with RuntimeError" in report.skipped
    assert any(reason.startswith("showup: ") for reason in report.skipped)
    assert report.forecasts_written == 8
    assert "private detail" not in report.model_dump_json()
    assert deps.model_store.load("showup") is None
