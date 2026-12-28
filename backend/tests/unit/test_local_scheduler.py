"""Unit tests for LocalScheduler and LocalAgentTrigger."""

from datetime import datetime, timedelta, timezone

from app.adapters.local.clocks import FakeClock
from app.adapters.local.local_agent_trigger import InlineAgentTrigger, LocalAgentTrigger
from app.adapters.local.local_scheduler import LocalScheduler, run_due_jobs
from app.adapters.local.sqlite_store import SqliteStore
from app.domain.models import WakeUp


def _make_scheduler():
    clock = FakeClock(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))
    store = SqliteStore(":memory:", clock)
    store.create_schema()
    return LocalScheduler(store.database), clock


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


def test_token_can_be_planned_again_after_it_ran() -> None:
    """An answer in the same minute as a finished check must not be lost."""
    scheduler, clock = _make_scheduler()
    job = WakeUp(request_id="r-1", step="check", token="r-1:check:1")
    scheduler.schedule(job, clock.now())
    scheduler.mark_done(job.token)
    scheduler.schedule(job, clock.now())
    assert scheduler.due(clock.now()) == [(job.token, job)]


def test_due_compares_times_across_utc_offsets() -> None:
    scheduler, clock = _make_scheduler()  # 09:00 UTC
    addis = timezone(timedelta(hours=3))
    later = WakeUp(request_id="r-1", step="check", token="later")
    earlier = WakeUp(request_id="r-1", step="check", token="earlier")
    scheduler.schedule(later, datetime(2026, 12, 23, 12, 30, tzinfo=addis))  # 09:30 UTC
    scheduler.schedule(earlier, datetime(2026, 12, 23, 11, 30, tzinfo=addis))  # 08:30 UTC
    assert [job_id for job_id, _ in scheduler.due(clock.now())] == ["earlier"]
    assert scheduler.next_run_at() == datetime(2026, 12, 23, 8, 30, tzinfo=timezone.utc)


def test_failed_job_is_retried_three_times_and_does_not_block_others() -> None:
    scheduler, clock = _make_scheduler()
    bad = WakeUp(request_id="r-bad", step="check", token="a-bad")
    good = WakeUp(request_id="r-good", step="check", token="b-good")
    scheduler.schedule(bad, clock.now())
    scheduler.schedule(good, clock.now())
    calls: list[str] = []

    def wake_up(job: WakeUp) -> None:
        calls.append(job.token)
        if job is not good and job.token == "a-bad":
            raise RuntimeError("boom")

    for _ in range(5):
        run_due_jobs(scheduler, clock.now(), wake_up)
        clock.advance(minutes=2)
    assert calls.count("a-bad") == 3
    assert calls.count("b-good") == 1


def test_inline_trigger_runs_at_once() -> None:
    ran: list[WakeUp] = []
    job = WakeUp(request_id="r-1", step="check", token="t")
    InlineAgentTrigger(ran.append).trigger(job)
    assert ran == [job]
