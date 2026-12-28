"""Model store on the local disk, by default in ``var/models``."""

import json
import logging
import os
from pathlib import Path

from app.adapters.versioned_models import VersionedModelStore
from app.ports.clock import Clock
from app.ports.model_store import ModelKind

logger = logging.getLogger(__name__)


class FileModelStore(VersionedModelStore):
    """One folder per kind of model and one file per version."""

    def __init__(self, root: str | Path, clock: Clock) -> None:
        super().__init__(clock)
        self._root = Path(root)

    def _read(self, kind: ModelKind, name: str) -> dict | None:
        path = self._root / kind / f"{name}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            logger.warning("Model file %s cannot be read and is ignored", path.name)
            return None
        return data if isinstance(data, dict) else None

    def _write(self, kind: ModelKind, name: str, data: dict) -> None:
        """Write through a temporary file, so readers never see half a model."""
        path = self._root / kind / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(temporary, path)

    def _names(self, kind: ModelKind) -> set[str]:
        return {path.stem for path in (self._root / kind).glob("*.json")}
