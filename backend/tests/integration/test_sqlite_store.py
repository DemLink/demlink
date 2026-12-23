"""SQLite integration tests running the shared repository contract suite."""

from datetime import datetime, timezone

from app.adapters.local.clocks import FakeClock
from app.adapters.local.sqlite_store import SqliteStore
from app.domain.models import Donor
from tests.integration.repository_suite import run_repository_suite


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
