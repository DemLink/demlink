"""Unit tests for environment configuration loading and validation."""

import pytest

from app.config import load_settings
from app.domain.errors import ConfigError


def test_settings_defaults() -> None:
    settings = load_settings({})
    assert settings.stage == "local"
    assert settings.store == "sqlite"
    assert settings.llm_provider == "fake"
    assert settings.auth_mode == "dev"
    assert settings.messenger == "console"
    assert settings.scheduler == "local"
    assert settings.demo_mode is True


def test_settings_dev_auth_guard() -> None:
    with pytest.raises(ConfigError):
        load_settings({"STAGE": "dev", "AUTH_MODE": "dev"})

    with pytest.raises(ConfigError):
        load_settings({"STAGE": "prod", "AUTH_MODE": "dev"})


def test_settings_rejects_invalid_enum_and_bool() -> None:
    with pytest.raises(ConfigError):
        load_settings({"STORE": "postgres"})

    with pytest.raises(ConfigError):
        load_settings({"DEMO_MODE": "maybe"})
