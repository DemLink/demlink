"""Clock port interface so core logic never calls ``datetime.now()`` directly."""

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...
