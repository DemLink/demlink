"""Model store port interface for versioned JSON ML artifacts."""

from typing import Literal, Protocol


class ModelStore(Protocol):
    def load(self, kind: Literal["showup", "campaign"]) -> dict | None: ...

    def save(self, kind: Literal["showup", "campaign"], model: dict) -> str: ...

    def history(self, kind: str) -> list[dict]: ...
