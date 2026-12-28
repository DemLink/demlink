"""Clock implementations. All return timezone-aware UTC times."""

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.localtime import to_utc


class SystemClock:
    """Real time."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FakeClock:
    """A clock that moves only when told to. Used by tests and simulations."""

    def __init__(self, start: datetime) -> None:
        self._current = to_utc(start)

    def now(self) -> datetime:
        return self._current

    def advance(self, minutes: float = 0, seconds: float = 0) -> datetime:
        self._current += timedelta(minutes=minutes, seconds=seconds)
        return self._current

    def set(self, dt: datetime) -> None:
        self._current = to_utc(dt)


class AcceleratedClock:
    """Simulated time that runs ``factor`` times faster than real time.

    Simulated time is computed from an anchor: a pair of real and simulated
    moments. Processes that share the anchor always agree on the time.
    """

    def __init__(
        self,
        factor: float = 60.0,
        start_real: float | None = None,
        start_sim: datetime | None = None,
    ) -> None:
        if factor <= 0:
            raise ValueError("AcceleratedClock factor must be > 0")
        self._factor = factor
        self._start_real = time.time() if start_real is None else start_real
        self._start_sim = (
            datetime.fromtimestamp(self._start_real, timezone.utc)
            if start_sim is None
            else to_utc(start_sim)
        )

    def now(self) -> datetime:
        elapsed_real = time.time() - self._start_real
        return self._start_sim + timedelta(seconds=elapsed_real * self._factor)

    @classmethod
    def shared(cls, factor: float, anchor_file: Path) -> "AcceleratedClock":
        """Use the anchor in ``anchor_file``, creating it on first use.

        The API, the bot and the scheduler run as separate processes. Reading
        one anchor keeps them on the same simulated time. ``reset-db`` removes
        the file, which starts again from the real time.
        """
        try:
            anchor = json.loads(anchor_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            anchor = None
        if anchor and anchor["factor"] == factor:
            return cls(factor, anchor["start_real"], datetime.fromisoformat(anchor["start_sim"]))

        real_now = time.time()
        sim_now = (
            cls(
                anchor["factor"], anchor["start_real"], datetime.fromisoformat(anchor["start_sim"])
            ).now()
            if anchor
            else datetime.fromtimestamp(real_now, timezone.utc)
        )
        anchor_file.parent.mkdir(parents=True, exist_ok=True)
        anchor_file.write_text(
            json.dumps(
                {"factor": factor, "start_real": real_now, "start_sim": sim_now.isoformat()}
            ),
            encoding="utf-8",
        )
        return cls(factor, real_now, sim_now)
