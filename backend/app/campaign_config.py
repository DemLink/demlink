"""Typed access to ``config/campaign_rules.yaml``."""

from datetime import time
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.domain.errors import ConfigError

DEFAULT_CAMPAIGN_RULES_PATH = Path(__file__).resolve().parents[1] / "config" / "campaign_rules.yaml"

FACTORS = ("donor_supply", "past_turnout_rate", "engagement", "campaign_recency", "availability")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
Slot = Literal["morning", "afternoon"]


class CampaignRulesConfig(BaseModel):
    """Weights, limits and default times for campaign recommendations."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    weights: dict[str, float]
    recency_cap_days: float = Field(gt=0)
    availability_window_days: float = Field(gt=0)
    min_donors_for_campaign: int = Field(ge=1)
    top_n: int = Field(ge=1)
    target_types_count: int = Field(ge=1)
    default_day: Literal[WEEKDAYS]
    default_time: time
    slots: dict[Slot, time]

    @model_validator(mode="after")
    def _check(self) -> "CampaignRulesConfig":
        if set(self.weights) != set(FACTORS):
            raise ValueError(f"weights needs exactly these factors: {', '.join(FACTORS)}")
        if any(weight < 0 for weight in self.weights.values()):
            raise ValueError("weights must not be negative")
        if abs(sum(self.weights.values()) - 1) > 0.001:
            raise ValueError("weights must add up to 1")
        if len(self.slots) != 2 or self.default_time not in self.slots.values():
            raise ValueError("slots needs morning and afternoon, and default_time must be one")
        return self

    @property
    def default_slot(self) -> Slot:
        return next(name for name, start in self.slots.items() if start == self.default_time)

    @property
    def default_weekday(self) -> int:
        """Monday is 0, as in ``date.weekday()``."""
        return WEEKDAYS.index(self.default_day)


def load_campaign_rules(path: Path | None = None) -> CampaignRulesConfig:
    target = path or DEFAULT_CAMPAIGN_RULES_PATH
    if not target.is_file():
        raise ConfigError(f"Configuration file not found: {target}")
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8"))
        return CampaignRulesConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"Invalid {target.name}: {exc}") from exc
