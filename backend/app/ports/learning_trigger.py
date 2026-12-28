"""Learning trigger port interface."""

from typing import Protocol


class LearningTrigger(Protocol):
    def start(self) -> None:
        """Start the learning job. On AWS this returns before the job is done."""
        ...
