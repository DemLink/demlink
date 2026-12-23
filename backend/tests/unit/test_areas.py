"""Unit tests for Addis Ababa area map, distance, and radius helpers (OQ-08, OQ-09)."""

from pathlib import Path

import pytest

from app.services.areas import load_area_map

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_default_config_loads_11_addis_ababa_sub_cities() -> None:
    area_map = load_area_map()
    assert len(area_map.areas) == 11
    assert area_map.radius_for_level(0) == 5.0
    assert area_map.radius_for_level(1) == 10.0
    assert area_map.radius_for_level(2) == 20.0
    assert area_map.radius_for_level(3) == 1000.0
    assert area_map.radius_for_level(9) == 1000.0


def test_distance_and_areas_within() -> None:
    area_map = load_area_map(
        areas_path=FIXTURES / "areas_test.yaml",
        centres_path=FIXTURES / "centres_test.yaml",
    )
    assert area_map.distance_km("bole", "bole") == 0.0
    assert area_map.distance_km("bole", "yeka") == pytest.approx(5.0)
    assert area_map.distance_km("bole", "yeka") == area_map.distance_km("yeka", "bole")
    assert area_map.areas_within("bole_centre", 5.0) == {"bole", "yeka"}
    assert area_map.areas_within("bole_centre", 20.0) == {"bole", "yeka", "far"}


def test_unknown_area_and_negative_level() -> None:
    area_map = load_area_map(
        areas_path=FIXTURES / "areas_test.yaml",
        centres_path=FIXTURES / "centres_test.yaml",
    )
    with pytest.raises(KeyError):
        area_map.distance_km("bole", "nonexistent")
    with pytest.raises(ValueError):
        area_map.radius_for_level(-1)
