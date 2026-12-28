"""Model store port interface for versioned JSON ML artifacts."""

from typing import Literal, Protocol

# "buffer" holds the learned confirmation buffers and "report" the last learning report.
ModelKind = Literal["showup", "campaign", "buffer", "report"]


class ModelStore(Protocol):
    def load(self, kind: ModelKind) -> dict | None:
        """Return the current model, or ``None`` when there is none."""
        ...

    def save(self, kind: ModelKind, model: dict, make_current: bool = True) -> str:
        """Store a new version and return its name."""
        ...

    def rollback(self, kind: ModelKind) -> str:
        """Make the version before the current one current again."""
        ...

    def history(self, kind: ModelKind) -> list[dict]:
        """Version, training time and metrics of every saved version, oldest first."""
        ...
