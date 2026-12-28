"""SQLite integration tests running the shared repository contract suite."""

import sqlite3
import threading
from datetime import datetime, timezone

import pytest

from app.adapters.local.clocks import FakeClock
from app.adapters.local.sqlite_store import SqliteStore
from app.domain.errors import ConfigError
from app.domain.models import Donor
from tests.integration.repository_suite import run_repository_suite

NOW = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)


def _make_memory_repos():
    store = SqliteStore(":memory:", FakeClock(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)))
    store.create_schema()
    return store.repositories


def test_sqlite_passes_shared_repository_suite() -> None:
    run_repository_suite(_make_memory_repos)


def test_create_schema_is_idempotent(tmp_path) -> None:
    db_file = tmp_path / "demlink.db"
    clock = FakeClock(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))
    store = SqliteStore(str(db_file), clock)
    store.create_schema()
    donor = Donor(donor_id="tg-1", telegram_chat_id=1, opted_in=True)
    store.repositories.donors.put(donor)
    store.create_schema()
    assert store.repositories.donors.get("tg-1") == donor
    store.close()


def test_old_database_is_refused_with_a_clear_message(tmp_path) -> None:
    db_file = tmp_path / "old.db"
    with sqlite3.connect(db_file) as conn:
        conn.execute("CREATE TABLE donors (donor_id TEXT PRIMARY KEY)")
    store = SqliteStore(str(db_file), FakeClock(NOW))
    with pytest.raises(ConfigError, match="reset-db"):
        store.create_schema()
    store.close()


def test_corrupt_document_names_the_record_but_not_its_content() -> None:
    store = SqliteStore(":memory:", FakeClock(NOW))
    store.create_schema()
    store.database.execute(
        "INSERT INTO donors (donor_id, opted_in, doc) VALUES (?, 1, ?)",
        ("tg-1", '{"full_name": "Private Name"}'),
    )
    with pytest.raises(ValueError, match="donors for key tg-1") as error:
        store.repositories.donors.get("tg-1")
    assert "Private Name" not in str(error.value)
    store.close()


def test_write_waits_for_another_process(tmp_path) -> None:
    """A short lock held by another connection must not lose the write."""
    db_file = str(tmp_path / "demlink.db")
    store = SqliteStore(db_file, FakeClock(NOW))
    store.create_schema()
    other = sqlite3.connect(db_file, check_same_thread=False, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    release = threading.Timer(0.2, lambda: other.execute("COMMIT"))
    release.start()
    store.repositories.donors.put(Donor(donor_id="tg-1", telegram_chat_id=1))
    release.join()
    assert store.repositories.donors.get("tg-1") is not None
    other.close()
    store.close()
