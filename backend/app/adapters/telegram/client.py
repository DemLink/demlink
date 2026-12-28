"""Telegram Bot API client.

The bot token is part of every URL. Errors are therefore logged only by type,
never with the URL or the original message.
"""

import logging

import requests

from app.bot.templates import t
from app.domain.models import Button, SendResult

logger = logging.getLogger(__name__)

_API = "https://api.telegram.org"
_TIMEOUT_SECONDS = 10


class TelegramError(Exception):
    """A Bot API call failed. The message never contains the token."""

    def __init__(self, description: str, status: int | None = None) -> None:
        super().__init__(description)
        self.status = status


class TelegramClient:
    """Thin wrapper around the HTTP API, shared by messenger and polling."""

    def __init__(self, token: str, session: requests.Session | None = None) -> None:
        self._base = f"{_API}/bot{token}"
        self._session = session or requests.Session()

    def call(self, method: str, payload: dict, timeout: float = _TIMEOUT_SECONDS) -> object:
        """Call one API method and return its ``result``."""
        try:
            response = self._session.post(f"{self._base}/{method}", json=payload, timeout=timeout)
            body = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise TelegramError(type(exc).__name__) from None
        if not body.get("ok"):
            raise TelegramError(
                str(body.get("description", "unknown error")), status=response.status_code
            )
        return body.get("result")


class TelegramMessenger:
    """Messenger port on top of the Bot API."""

    def __init__(self, token: str, session: requests.Session | None = None) -> None:
        self._client = TelegramClient(token, session)

    def send_text(
        self, chat_id: int, text: str, buttons: list[list[Button]] | None = None
    ) -> SendResult:
        payload: dict = {"chat_id": chat_id, "text": text}
        if buttons:
            payload["reply_markup"] = {
                "inline_keyboard": [
                    [{"text": b.label, "callback_data": b.data} for b in row] for row in buttons
                ]
            }
        return self._send(payload)

    def request_contact(self, chat_id: int, text: str) -> SendResult:
        button = {"text": t("phone_button"), "request_contact": True}
        return self._send(
            {
                "chat_id": chat_id,
                "text": text,
                "reply_markup": {
                    "keyboard": [[button]],
                    "one_time_keyboard": True,
                    "resize_keyboard": True,
                },
            }
        )

    def answer_callback(self, callback_id: str) -> None:
        try:
            self._client.call("answerCallbackQuery", {"callback_query_id": callback_id})
        except TelegramError as exc:
            # Only stops the loading sign on the button, so a failure is harmless.
            logger.info("answerCallbackQuery failed: %s", exc)

    def _send(self, payload: dict) -> SendResult:
        try:
            self._client.call("sendMessage", payload)
        except TelegramError as exc:
            blocked = exc.status == 403
            logger.warning(
                "sendMessage failed donor_id=tg-%s blocked=%s: %s", payload["chat_id"], blocked, exc
            )
            return SendResult(ok=False, blocked=blocked, error=str(exc))
        return SendResult(ok=True)
