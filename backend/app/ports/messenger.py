"""Messenger port interface for outbound donor messaging."""

from typing import Protocol

from app.domain.models import Button, SendResult


class Messenger(Protocol):
    def send_text(
        self,
        chat_id: int,
        text: str,
        buttons: list[list[Button]] | None = None,
    ) -> SendResult: ...

    def request_contact(self, chat_id: int, text: str) -> SendResult: ...

    def answer_callback(self, callback_id: str) -> None: ...
