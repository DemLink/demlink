"""Clock port implementations for production, tests, and accelerated demos.

All clocks return timezone-aware UTC datetimes.
"""

import time
from datetime import datetime, timedelta, timezone


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class SystemClock:
    """Real wall-clock time in UTC."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FakeClock:
    """Deterministic controllable clock for unit and integration tests."""

    def __init__(self, start: datetime) -> None:
        self._current = _ensure_utc(start)

    def now(self) -> datetime:
        return self._current

    def advance(self, minutes: float = 0, seconds: float = 0) -> datetime:
        """Advance the clock forward by the given minutes and/or seconds."""
        self._current = self._current + timedelta(minutes=minutes, seconds=seconds)
        return self._current

    def set(self, dt: datetime) -> None:
        """Set the clock to an exact timestamp (converted to UTC)."""
        self._current = _ensure_utc(dt)


class AcceleratedClock:
    """Simulated clock that runs faster than real time for local demos."""

    def __init__(
        self,
        factor: float = 60.0,
        start_real: float | None = None,
        start_sim: datetime | None = None,
    ) -> None:
        if factor <= 0:
            raise ValueError("AcceleratedClock factor must be > 0")
        self._factor = factor
        self._start_real = time.monotonic() if start_real is None else start_real
        self._start_sim = (
            datetime.now(timezone.utc) if start_sim is None else _ensure_utc(start_sim)
        )

    def now(self) -> datetime:
        elapsed_real = time.monotonic() - self._start_real
        return self._start_sim + timedelta(seconds=elapsed_real * self._factor)
