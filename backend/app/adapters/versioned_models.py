"""Versioned model documents, shared by the disk and the S3 model store.

Layout: ``<kind>/<version>.json`` for every version and ``<kind>/current.json``
with the name of the version in use (docs/06-ai-ml.md section 2.6).
"""

from abc import ABC, abstractmethod

from app.domain.errors import NotFound
from app.ports.clock import Clock
from app.ports.model_store import ModelKind

_POINTER = "current"


class VersionedModelStore(ABC):
    """Version names, the current version, rollback and history.

    A subclass only reads, writes and lists JSON documents.
    """

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    @abstractmethod
    def _read(self, kind: ModelKind, name: str) -> dict | None:
        """One JSON object. A missing or damaged one counts as no model."""

    @abstractmethod
    def _write(self, kind: ModelKind, name: str, data: dict) -> None: ...

    @abstractmethod
    def _names(self, kind: ModelKind) -> set[str]:
        """Names of all stored documents of a kind."""

    def load(self, kind: ModelKind) -> dict | None:
        version = self._current_version(kind)
        return self._read(kind, version) if version else None

    def save(self, kind: ModelKind, model: dict, make_current: bool = True) -> str:
        taken = self._names(kind)
        base = f"{kind}-{self._clock.now():%Y-%m-%dT%H-%M-%S}"
        version, number = base, 1
        while version in taken:
            number += 1
            version = f"{base}-{number:02d}"
        self._write(kind, version, {**model, "version": version})
        if make_current:
            self._write(kind, _POINTER, {"version": version})
        return version

    def rollback(self, kind: ModelKind) -> str:
        current = self._current_version(kind)
        # Versions that were never promoted must not become current through a rollback.
        usable = [
            entry["version"]
            for entry in self.history(kind)
            if entry["metrics"].get("promoted", True)
        ]
        earlier = [version for version in usable if current and version < current]
        if not earlier:
            raise NotFound(f"There is no earlier {kind} model to go back to")
        self._write(kind, _POINTER, {"version": earlier[-1]})
        return earlier[-1]

    def history(self, kind: ModelKind) -> list[dict]:
        entries = []
        for name in sorted(self._names(kind) - {_POINTER}):
            if model := self._read(kind, name):
                entries.append(
                    {
                        "version": model["version"],
                        "trained_at": model.get("trained_at"),
                        "metrics": model.get("metrics", {}),
                    }
                )
        return entries

    def _current_version(self, kind: ModelKind) -> str | None:
        pointer = self._read(kind, _POINTER)
        return pointer.get("version") if pointer else None
