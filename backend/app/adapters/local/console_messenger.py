"""Prints bot messages to the terminal instead of sending them."""

import sys
from typing import TextIO

from app.domain.models import Button, SendResult


class ConsoleMessenger:
    """Messenger for local runs without Telegram."""

    def __init__(self, stream: TextIO | None = None) -> None:
        self._stream = stream

    def send_text(
        self, chat_id: int, text: str, buttons: list[list[Button]] | None = None
    ) -> SendResult:
        self._print(f"[bot -> {chat_id}] {text}")
        for row in buttons or []:
            self._print("    " + "   ".join(f"[{b.label}] tap {b.data}" for b in row))
        return SendResult(ok=True)

    def request_contact(self, chat_id: int, text: str) -> SendResult:
        self._print(f"[bot -> {chat_id}] {text}")
        self._print("    [Share my phone number] contact +2519...")
        return SendResult(ok=True)

    def answer_callback(self, callback_id: str) -> None:
        """Telegram-only acknowledgement, nothing to show."""

    def _print(self, line: str) -> None:
        print(line, file=self._stream or sys.stdout, flush=True)


class RecordingMessenger:
    """Keeps every message in memory. Used by tests and simulations.

    ``fail_for`` and ``blocked_for`` hold chat ids whose sends should fail.
    """

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.answered_callbacks: list[str] = []
        self.fail_for: set[int] = set()
        self.blocked_for: set[int] = set()

    def send_text(
        self, chat_id: int, text: str, buttons: list[list[Button]] | None = None
    ) -> SendResult:
        return self._record(chat_id, text, buttons or [], contact=False)

    def request_contact(self, chat_id: int, text: str) -> SendResult:
        return self._record(chat_id, text, [], contact=True)

    def answer_callback(self, callback_id: str) -> None:
        self.answered_callbacks.append(callback_id)

    def to(self, chat_id: int) -> list[dict]:
        """Messages sent to one chat, oldest first."""
        return [message for message in self.sent if message["chat_id"] == chat_id]

    def last_text(self, chat_id: int) -> str:
        return self.to(chat_id)[-1]["text"]

    def last_buttons(self, chat_id: int) -> list[str]:
        """Callback data of the buttons on the last message to a chat."""
        return [button.data for row in self.to(chat_id)[-1]["buttons"] for button in row]

    def _record(
        self, chat_id: int, text: str, buttons: list[list[Button]], contact: bool
    ) -> SendResult:
        if chat_id in self.blocked_for:
            return SendResult(ok=False, blocked=True, error="blocked by the user")
        if chat_id in self.fail_for:
            return SendResult(ok=False, error="simulated failure")
        self.sent.append(
            {"chat_id": chat_id, "text": text, "buttons": buttons, "request_contact": contact}
        )
        return SendResult(ok=True)
