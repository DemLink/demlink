"""Plays one Telegram user by building the updates Telegram would send."""

import itertools
import time
from collections.abc import Callable, Iterator


class FakeDonorDriver:
    """Sends updates for one chat to ``send``, normally the bot router."""

    def __init__(
        self,
        chat_id: int,
        send: Callable[[dict], None],
        update_ids: Iterator[int] | None = None,
    ) -> None:
        self.chat_id = chat_id
        self._send = send
        # Starting at the current time keeps ids unique across program runs.
        self._update_ids = update_ids or itertools.count(int(time.time() * 1000))

    def text(self, text: str) -> dict:
        return self._message({"text": text})

    def contact(self, phone: str, user_id: int | None = None) -> dict:
        owner = self.chat_id if user_id is None else user_id
        return self._message({"contact": {"phone_number": phone, "user_id": owner}})

    def tap(self, data: str) -> dict:
        return self._emit(
            {
                "callback_query": {
                    "id": f"cb-{data}",
                    "from": {"id": self.chat_id},
                    "message": {"chat": self._chat()},
                    "data": data,
                }
            }
        )

    def register(
        self,
        blood_type: str = "O-",
        area: str = "bole",
        birth_date: str = "12/04/1999",
        name: str = "Test Donor",
        phone: str = "+251900000001",
    ) -> None:
        """Walk through the whole registration form."""
        self.text("/start")
        for data in ("reg:agree", "reg:lang:en"):
            self.tap(data)
        self.text(name)
        self.tap("reg:gender:male")
        self.tap(f"reg:bt:{blood_type}")
        self.text(birth_date)
        self.tap("reg:w:45_or_more")
        self.tap("reg:ld:never")
        self.tap(f"reg:area:{area}")
        self.contact(phone)
        self.tap("reg:confirm")

    def _message(self, content: dict) -> dict:
        return self._emit(
            {"message": {"from": {"id": self.chat_id}, "chat": self._chat(), **content}}
        )

    def _chat(self) -> dict:
        return {"id": self.chat_id, "type": "private"}

    def _emit(self, update: dict) -> dict:
        update = {"update_id": next(self._update_ids), **update}
        self._send(update)
        return update
