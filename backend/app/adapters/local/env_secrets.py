"""Secrets from environment settings, for local use."""

from app.config import Settings
from app.domain.errors import ConfigError


class EnvSecretProvider:
    """Serves the Telegram secrets that ``load_settings`` read from ``.env``."""

    def __init__(self, settings: Settings) -> None:
        self._values = {
            "telegram_token": ("TELEGRAM_BOT_TOKEN", settings.telegram_bot_token),
            "telegram_secret": ("TELEGRAM_WEBHOOK_SECRET", settings.telegram_webhook_secret),
        }

    def get(self, name: str) -> str:
        variable, value = self._values.get(name, (name, None))
        if not value or value == "replace-me":
            raise ConfigError(f"Secret {name!r} is not set. Fill in {variable} in backend/.env")
        return value
