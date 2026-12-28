"""Runs the learning job inside the local process."""

from typing import TYPE_CHECKING

from app.domain.errors import ConfigError

if TYPE_CHECKING:
    from app.deps import Deps


class LocalLearningTrigger:
    def __init__(self) -> None:
        self._deps: Deps | None = None

    def connect(self, deps: "Deps") -> None:
        """Give access to the application, which itself holds this trigger."""
        self._deps = deps

    def start(self) -> None:
        try:
            from learning.job import run_learning
        except ImportError:
            raise ConfigError(
                "Training needs extra packages: pip install -r learning/requirements.txt"
            ) from None
        run_learning(self._deps)
