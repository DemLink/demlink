"""Agent trigger port interface for immediate asynchronous wake-ups."""

from typing import Protocol

from app.domain.models import WakeUp


class AgentTrigger(Protocol):
    def trigger(self, job: WakeUp) -> None: ...
