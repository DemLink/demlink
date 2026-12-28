"""Shared SQLite connection: locking, retries, and JSON conversion.

Repositories use this class instead of the raw connection, so every write
gets the same thread lock and the same retry when another process holds the
file. Document contents are never logged: they contain names and phones.
"""

import json
import sqlite3
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from app.adapters.local.sqlite_schema import SCHEMA_SQL, SCHEMA_VERSION
from app.domain.errors import ConfigError

T = TypeVar("T", bound=BaseModel)

_LOCK_RETRIES = 3
_LOCK_WAIT_SECONDS = 0.05


def dump_model(model: BaseModel) -> str:
    return json.dumps(model.model_dump(mode="json"))


def load_model(model_cls: type[T], doc: str, table: str, key: str) -> T:
    """Rebuild a model, naming the table and key when the stored JSON is bad."""
    try:
        return model_cls.model_validate_json(doc)
    except ValueError:
        # The original message is dropped because it can repeat personal data.
        raise ValueError(f"Corrupt JSON document in {table} for key {key}") from None


class SqliteDatabase:
    """One SQLite connection shared by all local repositories."""

    def __init__(self, path: str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")

    def create_schema(self) -> None:
        """Create missing tables. Refuse a file made by an older version."""
        with self._lock:
            version = self._conn.execute("PRAGMA user_version").fetchone()[0]
            has_tables = self._conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'donors'"
            ).fetchone()
            if has_tables and version != SCHEMA_VERSION:
                raise ConfigError(
                    f"{self._path} was created by another DemLink version. "
                    "Run 'python -m app.cli reset-db' to recreate it (this deletes its data)."
                )
            self._conn.executescript(SCHEMA_SQL)
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self._conn.commit()

    def load_copy_of(self, path: Path) -> None:
        """Fill this (empty) database with the data of another file."""
        source = sqlite3.connect(path)
        try:
            with self._lock:
                source.backup(self._conn)
        finally:
            source.close()

    def query(self, sql: str, params: Sequence[object] = ()) -> list[tuple]:
        """Run a read and return all rows."""
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def execute(self, sql: str, params: Sequence[object] = ()) -> int:
        """Run one write in its own transaction and return the affected rows."""
        for attempt in range(_LOCK_RETRIES + 1):
            try:
                with self._lock, self._conn:
                    return self._conn.execute(sql, params).rowcount
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() or attempt == _LOCK_RETRIES:
                    raise
                time.sleep(_LOCK_WAIT_SECONDS)
        raise AssertionError("unreachable")

    def insert_if_absent(self, sql: str, params: Sequence[object]) -> bool:
        """Run an ``INSERT``. Return False when the key already exists."""
        try:
            self.execute(sql, params)
        except sqlite3.IntegrityError:
            return False
        return True

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def placeholders(values: Sequence[object]) -> str:
    """``?,?,?`` for an SQL ``IN`` list."""
    return ",".join("?" for _ in values)
