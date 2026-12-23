"""Unit tests for Clock adapters."""

from datetime import datetime, timezone

from app.adapters.local.clocks import AcceleratedClock, FakeClock, SystemClock


def test_system_clock_returns_utc() -> None:
    now = SystemClock().now()
    assert now.tzinfo == timezone.utc


def test_fake_clock_advance_and_set() -> None:
    start = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)
    clock = FakeClock(start)
    assert clock.now() == start
    clock.advance(minutes=30)
    assert clock.now() == datetime(2026, 12, 23, 9, 30, tzinfo=timezone.utc)
    new_time = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    clock.set(new_time)
    assert clock.now() == new_time


def test_accelerated_clock_scales_elapsed_time(monkeypatch) -> None:
    now_real = 100.0
    monkeypatch.setattr("app.adapters.local.clocks.time.monotonic", lambda: now_real)
    start_sim = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)
    clock = AcceleratedClock(factor=60.0, start_real=100.0, start_sim=start_sim)
    now_real = 101.0  # +1 real second
    assert clock.now() == datetime(2026, 12, 23, 9, 1, tzinfo=timezone.utc)
