"""Unit tests for environment configuration loading and validation."""

from pathlib import Path

import pytest

from app.config import Settings, load_settings
from app.domain.errors import ConfigError
from app.env_file import read_env_file
from app.recruitment_config import load_recruitment_config

BACKEND = Path(__file__).resolve().parents[2]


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


def test_every_example_setting_is_known_and_example_loads() -> None:
    values = read_env_file(BACKEND / ".env.example")
    assert values
    known = {name.upper() for name in Settings.model_fields}
    assert set(values) <= known
    assert load_settings(values).stage == "local"


def test_env_file_parsing(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("# note\nSTAGE=local   # inline note\nCLOCK='system'\n\n", encoding="utf-8")
    assert read_env_file(env) == {"STAGE": "local", "CLOCK": "system"}
    assert read_env_file(tmp_path / "missing") == {}


def test_error_message_never_contains_the_value() -> None:
    with pytest.raises(ConfigError) as error:
        load_settings({"CLOCK_FACTOR": "secret-looking-value"})
    assert "secret-looking-value" not in str(error.value)
    assert "CLOCK_FACTOR" in str(error.value)


def test_secrets_are_hidden_in_repr() -> None:
    settings = load_settings({"TELEGRAM_BOT_TOKEN": "123:abc"})
    assert "123:abc" not in repr(settings)


def test_recruitment_config_loads_and_rejects_bad_values(tmp_path: Path) -> None:
    config = load_recruitment_config()
    assert (config.min_wave_size, config.max_wave_size) == (5, 40)
    assert config.max_radius_level == 3
    text = (BACKEND / "config" / "recruitment.yaml").read_text(encoding="utf-8")
    bad = tmp_path / "recruitment.yaml"
    bad.write_text(text.replace("min_wave_size: 5 ", "min_wave_size: 50 "), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_recruitment_config(bad)
