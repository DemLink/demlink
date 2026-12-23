"""Unit tests for LocalScheduler and LocalAgentTrigger."""

from datetime import datetime, timedelta, timezone

from app.adapters.local.clocks import FakeClock
from app.adapters.local.local_agent_trigger import LocalAgentTrigger
from app.adapters.local.local_scheduler import LocalScheduler
from app.adapters.local.sqlite_store import SqliteStore
from app.domain.models import WakeUp


def _make_scheduler():
    clock = FakeClock(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))
    store = SqliteStore(":memory:", clock)
    store.create_schema()
    return LocalScheduler(store.conn, store.lock), clock


def test_scheduler_idempotent_due_and_cancel() -> None:
    scheduler, clock = _make_scheduler()
    t0 = clock.now()
    j1 = WakeUp(request_id="r-1", step="check", token="r-1:check:1")
    j2 = WakeUp(request_id="r-1", step="check", token="r-1:check:2")

    assert scheduler.schedule(j1, t0 - timedelta(minutes=1)) == j1.token
    assert scheduler.schedule(j1, t0 - timedelta(minutes=1)) == j1.token
    scheduler.schedule(j2, t0 + timedelta(minutes=1))

    due = scheduler.due(t0)
    assert due == [(j1.token, j1)]

    scheduler.mark_done(j1.token)
    assert scheduler.due(t0) == []

    assert scheduler.cancel_for_request("r-1") == 1
    assert scheduler.due(t0 + timedelta(minutes=10)) == []


def test_local_agent_trigger_schedules_at_now() -> None:
    scheduler, clock = _make_scheduler()
    trigger = LocalAgentTrigger(scheduler, clock)
    job = WakeUp(request_id="r-2", step="propose", token="r-2:propose:1")
    trigger.trigger(job)
    assert scheduler.due(clock.now()) == [(job.token, job)]
