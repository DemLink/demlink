"""Simulated campaign history."""

import csv
import random

import pytest

from app.config import load_settings
from app.container import build_deps
from app.domain.errors import ConfigError, ValidationFailed
from app.ml.campaign_model import CAMPAIGN_FEATURES
from app.ml.features import FEATURE_NAMES
from app.services.weeks import week_of
from simulator.campaigns import _PastView, seed_campaigns, simulate_campaigns
from simulator.donors import load_hidden_traits
from simulator.simulate import TRAITS_NAME, seed_database

SHOWUP_MODEL = {
    "kind": "showup",
    "features": list(FEATURE_NAMES),
    "mean": [0.0] * 8,
    "scale": [1.0] * 8,
    "weights": [-0.1, 0.1, 0, 0, 0, 0, 0, 0],
    "bias": -1.0,
}


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    folder = tmp_path_factory.mktemp("campaigns")
    deps = build_deps(
        load_settings(
            {"SQLITE_PATH": str(folder / "demlink.db"), "MODEL_DIR": str(folder / "models")}
        )
    )
    seed_database(deps, 500, 80, seed=42)
    with pytest.raises(ConfigError, match="train-showup"):
        seed_campaigns(deps, 400, seed=42)
    deps.model_store.save("showup", SHOWUP_MODEL)
    return deps, seed_campaigns(deps, 400, seed=42)


def test_campaigns_are_complete_and_plausible(seeded) -> None:
    deps, summary = seeded
    campaigns = deps.repos.campaigns.all()
    assert len(campaigns) == summary.campaigns == 400
    assert len({week_of(c.date) for c in campaigns}) == 52
    assert max(c.date for c in campaigns) < deps.clock.now().date()
    for campaign in campaigns:
        assert set(CAMPAIGN_FEATURES) < set(campaign.features)
        assert 0 <= campaign.donations <= campaign.features["eligible_donors_type"]
        assert campaign.features["eligible_donors_type"] >= 5
        assert campaign.features["days_since_last_campaign"] <= 180
    in_one_week = {}
    for campaign in campaigns:
        types = in_one_week.setdefault(week_of(campaign.date), campaign.target_blood_types)
        assert types == campaign.target_blood_types


def test_csv_has_no_hidden_traits(seeded) -> None:
    _, summary = seeded
    with summary.csv_path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 400
    assert not {"reliability", "prefers_morning"} & set(rows[0])


def test_same_seed_same_campaigns(seeded) -> None:
    deps, summary = seeded
    traits = load_hidden_traits(summary.csv_path.parent / TRAITS_NAME)
    donors = deps.repos.donors.list_all()
    again = simulate_campaigns(deps, donors, traits, 400, seed=42)
    assert again == deps.repos.campaigns.all()
    assert simulate_campaigns(deps, donors, traits, 400, seed=1) != again


def test_turnout_follows_the_documented_effects(seeded) -> None:
    """Donors of a rested area come more often than right after a campaign."""
    deps, _ = seeded
    from datetime import timedelta

    from simulator.campaigns import _turnout
    from simulator.config import load_sim_config

    traits = load_hidden_traits(deps_folder(deps) / TRAITS_NAME)
    view = _PastView(deps, deps.repos.donors.list_all())
    campaigns = deps.repos.campaigns.all()
    saturday = campaigns[-1].date + timedelta(days=(5 - campaigns[-1].date.weekday()) % 7 + 7)
    monday = saturday - timedelta(days=5)
    ctx = view.context(monday, [])
    busy = view.context(
        monday, [campaigns[-1].model_copy(update={"area_id": "bole", "date": monday})]
    )

    def total(context, day) -> int:
        rng = random.Random(1)
        return sum(
            _turnout(rng, load_sim_config(), context, traits, "bole", ["O+"], day, "morning")
            for _ in range(150)
        )

    assert total(ctx, saturday) > total(ctx, monday) * 1.05
    assert total(ctx, saturday) > total(busy, saturday) * 1.3


def deps_folder(deps):
    from simulator.simulate import data_dir

    return data_dir(deps)


def test_past_view_hides_the_future(seeded) -> None:
    deps, _ = seeded
    donors = deps.repos.donors.list_all()
    monday = deps.repos.campaigns.all()[100].date
    ctx = _PastView(deps, donors).context(monday, [])
    now = {d.donor_id: d for d in donors}
    changed = 0
    for donor in ctx.donors:
        assert donor.last_contacted_at is None or donor.last_contacted_at <= ctx.now
        assert donor.last_donation_date is None or donor.last_donation_date <= monday
        assert donor.past_donations <= now[donor.donor_id].past_donations
        changed += donor.past_donations < now[donor.donor_id].past_donations
    assert changed > 20


def test_second_seed_is_refused(seeded) -> None:
    with pytest.raises(ValidationFailed, match="already"):
        seed_campaigns(seeded[0], 10, seed=1)


def test_needs_donors(deps) -> None:
    with pytest.raises(ConfigError, match="seed command"):
        seed_campaigns(deps, 10, seed=1)
