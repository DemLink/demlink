"""Environment-driven runtime configuration for DemLink.

No secrets are hard-coded here. Adapter selection is validated early so
misconfigured environments fail immediately with ``ConfigError``.
"""

import os
from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ValidationError, model_validator

from app.domain.errors import ConfigError


class Settings(BaseModel):
    """Typed application settings loaded from environment variables."""

    stage: Literal["local", "dev", "prod"] = "local"
    store: Literal["sqlite", "dynamodb"] = "sqlite"
    sqlite_path: str = "./var/demlink.db"
    model_store: Literal["file", "s3"] = "file"
    model_dir: str = "./var/models"
    llm_provider: Literal["fake", "bedrock"] = "fake"
    messenger: Literal["console", "telegram"] = "console"
    scheduler: Literal["local", "eventbridge"] = "local"
    clock: Literal["system", "accelerated"] = "system"
    auth_mode: Literal["dev", "cognito"] = "dev"
    agent_trigger: Literal["local", "lambda"] = "local"
    agent_inline: bool = False
    secrets_provider: Literal["env", "ssm"] = "env"
    demo_mode: bool = True
    timezone: str = "Africa/Addis_Ababa"

    # Optional external provider settings (required only when selected)
    telegram_token: str | None = None
    telegram_secret: str | None = None
    aws_region: str | None = None
    bedrock_model_id: str | None = None
    cognito_user_pool_id: str | None = None
    cognito_client_id: str | None = None
    s3_model_bucket: str | None = None

    @model_validator(mode="after")
    def _guard_dev_auth(self) -> "Settings":
        # ADR-021: the development auth stub must never run outside local stage.
        if self.auth_mode == "dev" and self.stage != "local":
            raise ValueError("AUTH_MODE=dev is only allowed when STAGE=local")
        return self


def _parse_bool(value: str, var_name: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"Invalid boolean value for {var_name}: {value!r}")


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Build and validate ``Settings`` from ``env`` (defaults to ``os.environ``)."""
    source = os.environ if env is None else env
    raw: dict[str, object] = {}

    str_keys = {
        "STAGE": "stage",
        "STORE": "store",
        "SQLITE_PATH": "sqlite_path",
        "MODEL_STORE": "model_store",
        "MODEL_DIR": "model_dir",
        "LLM_PROVIDER": "llm_provider",
        "MESSENGER": "messenger",
        "SCHEDULER": "scheduler",
        "CLOCK": "clock",
        "AUTH_MODE": "auth_mode",
        "AGENT_TRIGGER": "agent_trigger",
        "SECRETS_PROVIDER": "secrets_provider",
        "TZ": "timezone",
        "TELEGRAM_TOKEN": "telegram_token",
        "TELEGRAM_SECRET": "telegram_secret",
        "AWS_REGION": "aws_region",
        "BEDROCK_MODEL_ID": "bedrock_model_id",
        "COGNITO_USER_POOL_ID": "cognito_user_pool_id",
        "COGNITO_CLIENT_ID": "cognito_client_id",
        "S3_MODEL_BUCKET": "s3_model_bucket",
    }
    for env_key, field_name in str_keys.items():
        if env_key in source and source[env_key] != "":
            raw[field_name] = source[env_key]

    for bool_key, field_name in (
        ("AGENT_INLINE", "agent_inline"),
        ("DEMO_MODE", "demo_mode"),
    ):
        if bool_key in source and source[bool_key] != "":
            raw[field_name] = _parse_bool(source[bool_key], bool_key)

    try:
        return Settings(**raw)
    except ValidationError as exc:
        raise ConfigError(f"Invalid configuration: {exc}") from exc
