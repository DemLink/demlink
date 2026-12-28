"""Typed access to ``config/recruitment.yaml``."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.domain.enums import Urgency
from app.domain.errors import ConfigError

DEFAULT_RECRUITMENT_PATH = Path(__file__).resolve().parents[1] / "config" / "recruitment.yaml"


class RecruitmentConfig(BaseModel):
    """Tunable numbers for waves, waiting, reconfirmation and interpretation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    min_wave_size: int = Field(ge=1)
    max_wave_size: int = Field(ge=1)
    wait_minutes: dict[Urgency, float]
    escalate_before_minutes: float = Field(ge=0)
    response_window_minutes: dict[Urgency, float]
    subtract_pending: bool
    min_missing_for_wave: float = Field(ge=0, lt=1)
    exploration_share: float = Field(ge=0, lt=1)
    exploration_share_urgent: float = Field(ge=0, lt=1)
    explore_max_past_contacts: int = Field(ge=0)
    radius_km_by_level: list[float] = Field(min_length=1)
    reconfirm_hour_local: int = Field(ge=0, le=23)
    reconfirm_window_minutes: float = Field(gt=0)
    reconfirm_short_notice_hours: float = Field(ge=0)
    reconfirm_short_delay_minutes: float = Field(ge=0)
    reconfirm_latest_before_minutes: float = Field(ge=0)
    notify_repeat_minutes: float = Field(ge=0)
    error_retry_minutes: float = Field(gt=0)
    max_consecutive_errors: int = Field(ge=1)
    demo_time_factor: float = Field(gt=0)
    min_interpretation_confidence: float = Field(ge=0, le=1)
    prior_yes_rate: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _check_consistency(self) -> "RecruitmentConfig":
        if self.min_wave_size > self.max_wave_size:
            raise ValueError("min_wave_size must not exceed max_wave_size")
        for name in ("wait_minutes", "response_window_minutes"):
            missing = set(Urgency) - set(getattr(self, name))
            if missing:
                raise ValueError(f"{name} needs a value for: {sorted(u.value for u in missing)}")
        return self

    @property
    def max_radius_level(self) -> int:
        return len(self.radius_km_by_level) - 1

    def share_for(self, urgency: Urgency) -> float:
        """Exploration share of a wave for this urgency."""
        return (
            self.exploration_share_urgent if urgency == Urgency.URGENT else self.exploration_share
        )


def load_recruitment_config(path: Path | None = None) -> RecruitmentConfig:
    """Load and validate the recruitment policy file."""
    target = path or DEFAULT_RECRUITMENT_PATH
    if not target.is_file():
        raise ConfigError(f"Configuration file not found: {target}")
    try:
        return RecruitmentConfig.model_validate(yaml.safe_load(target.read_text(encoding="utf-8")))
    except ValidationError as exc:
        raise ConfigError(f"Invalid {target.name}: {exc}") from exc
