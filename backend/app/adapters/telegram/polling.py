"""Receives Telegram updates by long polling, for local use with a dev bot.

Run ``python -m app.adapters.telegram.polling``. No public URL is needed.
"""

import argparse
import logging
import sys
import time
from collections.abc import Callable
from pathlib import Path

from app.adapters.telegram.client import TelegramClient, TelegramError
from app.bot.router import handle_update
from app.config import load_settings
from app.container import build_deps
from app.deps import Deps
from app.domain.errors import ConfigError

logger = logging.getLogger(__name__)

_POLL_SECONDS = 25
_ERROR_PAUSE_SECONDS = 5


class PollingRunner:
    """Fetches updates and passes each one to the router."""

    def __init__(self, client: TelegramClient, deps: Deps, offset_file: Path) -> None:
        self._client = client
        self._deps = deps
        self._offset_file = offset_file

    def prepare(self, delete_webhook: bool) -> None:
        """Telegram does not allow polling while a webhook is set."""
        info = self._client.call("getWebhookInfo", {})
        if not info.get("url"):
            return
        if not delete_webhook:
            raise ConfigError(
                "This bot has a webhook, so polling cannot start. Use a separate dev bot, "
                "or start with --force-delete-webhook."
            )
        self._client.call("deleteWebhook", {})

    def poll_once(self, timeout: int = _POLL_SECONDS) -> int:
        """Fetch and handle one batch. Returns the number of updates."""
        updates = self._client.call(
            "getUpdates",
            {
                "offset": self._read_offset(),
                "timeout": timeout,
                "allowed_updates": ["message", "callback_query"],
            },
            timeout=timeout + 10,
        )
        for update in updates:
            try:
                handle_update(update, self._deps)
            except Exception:  # noqa: BLE001 - one bad update must not stop the bot
                logger.exception("Update could not be handled")
            self._write_offset(update["update_id"] + 1)
        return len(updates)

    def run(self, sleep: Callable[[float], None] = time.sleep) -> None:
        while True:
            try:
                self.poll_once()
            except TelegramError as exc:
                logger.warning("Polling failed: %s", exc)
                sleep(_ERROR_PAUSE_SECONDS)

    def _read_offset(self) -> int:
        try:
            return int(self._offset_file.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return 0

    def _write_offset(self, offset: int) -> None:
        self._offset_file.parent.mkdir(parents=True, exist_ok=True)
        self._offset_file.write_text(str(offset), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the DemLink bot with long polling.")
    parser.add_argument("--force-delete-webhook", action="store_true")
    args = parser.parse_args()
    settings = load_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if settings.messenger != "telegram":
            raise ConfigError("Set MESSENGER=telegram in backend/.env to use the real bot")
        deps = build_deps(settings)
        client = TelegramClient(deps.secrets.get("telegram_token"))
        runner = PollingRunner(
            client, deps, Path(settings.sqlite_path).parent / "telegram_offset.txt"
        )
        runner.prepare(args.force_delete_webhook)
        print("Bot is running. Press Ctrl+C to stop.")
        runner.run()
    except (ConfigError, TelegramError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
