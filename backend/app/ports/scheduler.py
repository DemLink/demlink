"""Scheduler port interface for delayed agent wake-ups."""

from datetime import datetime
from typing import Protocol

from app.domain.models import WakeUp


class Scheduler(Protocol):
    def schedule(self, job: WakeUp, at: datetime) -> str: ...

    def cancel_for_request(self, request_id: str) -> int: ...
