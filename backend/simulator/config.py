"""Typed simulator configuration (``simulator/config.yaml``)."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import BloodType

DEFAULT_SIM_CONFIG_PATH = Path(__file__).resolve().parent / "config.yaml"


class SimConfig(BaseModel):
    """All simulation assumptions in one place."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    blood_type_shares: dict[BloodType, float]
    area_weights: dict[str, float] = Field(default_factory=dict)
    age_min: int
    age_max: int
    past_donations_choices: list[int]
    reliability_alpha: float
    reliability_beta: float
    prefers_morning_prob: float
    distance_scale_km: float = Field(gt=0)
    habit_effect: float
    no_habit_effect: float
    urgent_effect: float
    slot_mismatch_effect: float
    max_showup_prob: float
    yes_multiplier: float
    max_yes_prob: float
    deferral_prob: float
    cancel_share: float
    answer_later_share: float
    no_answer_share: float
    history_days: int = Field(gt=0)
    urgent_share: float
    units_min: int
    units_max: int
    wave_size: int = Field(ge=1)
    campaign_awareness: float = Field(gt=0, le=1)
    campaign_weekend_effect: float
    campaign_fatigue_strength: float
    campaign_fatigue_days: float = Field(gt=0)
    campaign_max_prob: float = Field(gt=0, le=1)
    campaign_two_types_share: float = Field(ge=0, le=1)


def load_sim_config(path: Path | None = None) -> SimConfig:
    """Load the simulation assumptions."""
    text = (path or DEFAULT_SIM_CONFIG_PATH).read_text(encoding="utf-8")
    return SimConfig.model_validate(yaml.safe_load(text))
