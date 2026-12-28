"""Area coordinates, Euclidean distance, and search-radius helpers (OQ-08, OQ-09)."""

import math
from dataclasses import dataclass
from datetime import time
from pathlib import Path
from typing import Any

import yaml

from app.domain.errors import ConfigError
from app.recruitment_config import load_recruitment_config

DEFAULT_CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


@dataclass(frozen=True)
class AreaInfo:
    """Single sub-city or area on the local km grid."""

    id: str
    name: str
    x_km: float
    y_km: float
    adjacent: tuple[str, ...]


@dataclass(frozen=True)
class CentreInfo:
    """Donation centre located in an area with configured time slots."""

    id: str
    name: str
    area_id: str
    slots: tuple[str, ...]

    @property
    def slot_times(self) -> list[tuple[time, time]]:
        """Start and end of each slot. Accepts ``08:00-10:00`` or only ``08:00``."""
        ranges = [slot.replace("\u2013", "-").split("-") for slot in self.slots]
        return [
            (time.fromisoformat(parts[0].strip()), time.fromisoformat(parts[-1].strip()))
            for parts in ranges
        ]


class AreaMap:
    """In-memory lookup for areas, centres, distances, and radius levels."""

    def __init__(
        self,
        areas: dict[str, AreaInfo],
        centres: dict[str, CentreInfo],
        radius_steps_km: list[float],
    ) -> None:
        self.areas = areas
        self.centres = centres
        self.radius_steps_km = list(radius_steps_km)

    def distance_km(self, area_a: str, area_b: str) -> float:
        """Euclidean distance in km between two known areas."""
        if area_a not in self.areas:
            raise KeyError(f"Unknown area_id: {area_a!r}")
        if area_b not in self.areas:
            raise KeyError(f"Unknown area_id: {area_b!r}")
        a = self.areas[area_a]
        b = self.areas[area_b]
        return math.hypot(a.x_km - b.x_km, a.y_km - b.y_km)

    def areas_within(self, centre_id: str, radius_km: float) -> set[str]:
        """Return all area IDs whose centres are within ``radius_km`` of ``centre_id``."""
        if centre_id not in self.centres:
            raise KeyError(f"Unknown centre_id: {centre_id!r}")
        origin = self.centres[centre_id].area_id
        return {area for area in self.areas if self.distance_km(origin, area) <= radius_km}

    def radius_for_level(self, level: int) -> float:
        """Map ``search_radius_level`` to km (clamped to the widest configured step)."""
        if level < 0:
            raise ValueError(f"Radius level must be >= 0, got {level}")
        idx = min(level, len(self.radius_steps_km) - 1)
        return float(self.radius_steps_km[idx])


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"Configuration file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"Expected YAML mapping in {path}")
    return data


def load_area_map(
    areas_path: Path | None = None,
    centres_path: Path | None = None,
    recruitment_path: Path | None = None,
) -> AreaMap:
    """Load ``AreaMap`` from YAML configuration files."""
    areas_data = _load_yaml(areas_path or DEFAULT_CONFIG_DIR / "areas.yaml")
    centres_data = _load_yaml(centres_path or DEFAULT_CONFIG_DIR / "centres.yaml")

    if "areas" not in areas_data or not isinstance(areas_data["areas"], list):
        raise ConfigError("areas.yaml must contain an 'areas' list")
    if "centres" not in centres_data or not isinstance(centres_data["centres"], list):
        raise ConfigError("centres.yaml must contain a 'centres' list")

    areas = {
        item["id"]: AreaInfo(
            id=item["id"],
            name=item["name"],
            x_km=float(item["x_km"]),
            y_km=float(item["y_km"]),
            adjacent=tuple(item.get("adjacent", [])),
        )
        for item in areas_data["areas"]
    }
    centres = {
        item["id"]: CentreInfo(
            id=item["id"],
            name=item["name"],
            area_id=item["area_id"],
            slots=tuple(item.get("slots", [])),
        )
        for item in centres_data["centres"]
    }

    for centre in centres.values():
        if centre.area_id not in areas:
            raise ConfigError(f"Centre {centre.id!r} is in unknown area {centre.area_id!r}")
        try:
            slots_valid = all(start <= end for start, end in centre.slot_times)
        except ValueError:
            slots_valid = False
        if not slots_valid or not centre.slots:
            raise ConfigError(f"Centre {centre.id!r} needs slots like '08:00-10:00'")

    recruitment = load_recruitment_config(recruitment_path)
    return AreaMap(areas=areas, centres=centres, radius_steps_km=recruitment.radius_km_by_level)
