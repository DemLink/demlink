"""Environment-driven runtime configuration for DemLink.

No secrets are hard-coded here. Values are validated early, so a wrong
setting stops the application at start-up with a ``ConfigError``.
Variable names follow ``docs/10-local-development.md`` section 4.
"""

import os
from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.domain.errors import ConfigError
from app.env_file import read_env_file


class Settings(BaseModel):
    """Typed application settings loaded from environment variables."""

    # General
    stage: Literal["local", "dev", "demo"] = "local"
    demo_mode: bool = True
    timezone: Literal["Africa/Addis_Ababa"] = "Africa/Addis_Ababa"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Adapter selection
    store: Literal["sqlite", "dynamodb"] = "sqlite"
    sqlite_path: str = "var/demlink.db"
    messenger: Literal["console", "telegram"] = "console"
    scheduler: Literal["local", "eventbridge"] = "local"
    agent_trigger: Literal["local", "lambda", "noop"] = "local"
    agent_inline: bool = False
    llm_provider: Literal["fake", "bedrock"] = "fake"
    llm_explain: bool = False
    llm_max_calls_per_hour: int = Field(default=10, ge=0)
    model_store: Literal["file", "s3"] = "file"
    model_dir: str = "var/models"
    clock: Literal["system", "accelerated"] = "system"
    clock_factor: float = Field(default=60.0, gt=0)
    auth_mode: Literal["dev", "cognito"] = "dev"
    secrets_provider: Literal["env", "ssm"] = "env"
    cors_origins: str = "http://localhost:5173"

    # Telegram (needed only when the Telegram adapter or webhook is used)
    telegram_bot_token: str | None = Field(default=None, repr=False)
    telegram_webhook_secret: str | None = Field(default=None, repr=False)

    # AWS (needed only when an AWS adapter is selected)
    aws_region: str | None = None
    table_prefix: str = "demlink-dev-"
    model_bucket: str | None = None
    bedrock_model_id: str | None = None
    user_pool_id: str | None = None
    user_pool_client_id: str | None = None
    agent_function_arn: str | None = None
    learning_function_name: str | None = None
    scheduler_role_arn: str | None = None

    @model_validator(mode="after")
    def _guard_dev_auth(self) -> "Settings":
        # ADR-021: the development auth stub must never run outside local stage.
        if self.auth_mode == "dev" and self.stage != "local":
            raise ValueError("AUTH_MODE=dev is only allowed when STAGE=local")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        """Allowed browser origins, from a comma-separated setting."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


_BOOLEAN_WORDS = {
    **dict.fromkeys(("1", "true", "yes", "on"), True),
    **dict.fromkeys(("0", "false", "no", "off"), False),
}


def _parse_bool(value: str, var_name: str) -> bool:
    try:
        return _BOOLEAN_WORDS[value.strip().lower()]
    except KeyError:
        raise ConfigError(f"Invalid boolean value for {var_name}: {value!r}") from None


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Build and validate ``Settings``.

    Without ``env``, values come from ``backend/.env`` and then from the real
    environment, which wins. Every field reads the variable with the same name
    in upper case. Empty values count as "not set".
    """
    source = {**read_env_file(), **os.environ} if env is None else env
    raw: dict[str, object] = {}
    for field_name, field in Settings.model_fields.items():
        var_name = field_name.upper()
        value = source.get(var_name, "")
        if value == "":
            continue
        raw[field_name] = _parse_bool(value, var_name) if field.annotation is bool else value

    try:
        return Settings(**raw)
    except ValidationError as exc:
        # Only names and messages are reported, never the values (they may be secrets).
        problems = "; ".join(
            f"{'.'.join(str(part) for part in err['loc']).upper() or 'SETTINGS'}: {err['msg']}"
            for err in exc.errors()
        )
        raise ConfigError(f"Invalid configuration: {problems}") from exc
