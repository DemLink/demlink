"""Unit tests for the synthetic donor simulator and ML feature builder (S04)."""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from app.services.areas import load_area_map
from simulator.simulate import (
    CSV_COLUMNS,
    HiddenTraits,
    export_history_csv,
    load_sim_config,
    save_hidden_traits,
    show_up_probability,
    simulate_history,
)

_AREAS_PATH = Path(__file__).parent.parent / "fixtures" / "areas_test.yaml"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_simulation_is_deterministic(tmp_path: Path) -> None:
    area_map = load_area_map(_AREAS_PATH)
    res1 = simulate_history(n_donors=100, n_requests=40, seed=42, area_map=area_map)
    res2 = simulate_history(n_donors=100, n_requests=40, seed=42, area_map=area_map)

    p1 = export_history_csv(res1.rows, tmp_path / "run1.csv")
    p2 = export_history_csv(res2.rows, tmp_path / "run2.csv")
    assert _sha256(p1) == _sha256(p2)


def test_blood_type_shares_within_tolerance() -> None:
    area_map = load_area_map(_AREAS_PATH)
    cfg = load_sim_config()
    res = simulate_history(n_donors=1000, n_requests=1, seed=7, area_map=area_map, config=cfg)

    counts = Counter(d.blood_type.value for d in res.donors if d.blood_type)
    for bt, expected_share in cfg["blood_type_shares"].items():
        actual_share = counts[bt] / len(res.donors)
        assert abs(actual_share - expected_share) <= 0.03, f"{bt}: {actual_share} vs {expected_share}"


def test_deferral_rate_within_tolerance() -> None:
    area_map = load_area_map(_AREAS_PATH)
    cfg = load_sim_config()
    res = simulate_history(n_donors=500, n_requests=400, seed=99, area_map=area_map, config=cfg)

    came_rows = [r for r in res.rows if r["intent"] == "yes"]
    assert len(came_rows) > 100
    deferred = sum(1 for r in came_rows if r["outcome"] == "deferred")
    rate = deferred / len(came_rows)
    assert abs(rate - cfg["deferral_prob"]) <= 0.03, f"deferral rate {rate:.3f}"


def test_show_up_probability_bounds_and_distance_effect() -> None:
    cfg = load_sim_config()
    high_traits = HiddenTraits(reliability=1.0, prefers_morning=True)
    low_traits = HiddenTraits(reliability=0.0, prefers_morning=False)

    p_high = show_up_probability(high_traits, 0.0, True, True, 10, cfg)
    p_low = show_up_probability(low_traits, 50.0, True, False, 0, cfg)
    assert 0.0 <= p_low <= p_high <= 0.95
    assert p_high == 0.95
    assert p_low == 0.0

    p_near = show_up_probability(high_traits, 1.0, True, False, 1, cfg)
    p_far = show_up_probability(high_traits, 20.0, True, False, 1, cfg)
    assert p_near > p_far


def test_no_hidden_trait_leakage_and_csv_header(tmp_path: Path) -> None:
    area_map = load_area_map(_AREAS_PATH)
    res = simulate_history(n_donors=50, n_requests=20, seed=11, area_map=area_map)

    assert "reliability" not in CSV_COLUMNS
    assert "prefers_morning" not in CSV_COLUMNS
    for contact in res.contacts:
        assert "reliability" not in contact.features
        assert "prefers_morning" not in contact.features

    csv_path = export_history_csv(res.rows, tmp_path / "hist.csv")
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
    assert header == CSV_COLUMNS

    traits_path = save_hidden_traits(res.hidden_traits, tmp_path / "traits.json")
    loaded = json.loads(traits_path.read_text(encoding="utf-8"))
    assert len(loaded) == len(res.donors)
