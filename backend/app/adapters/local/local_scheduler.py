"""Local SQLite-backed scheduler storage (ADR-019).

Executing due jobs belongs to S11; this adapter only stores, queries,
cancels, and updates scheduled wake-ups.
"""

import sqlite3
import threading
from datetime import datetime, timezone

from app.domain.models import WakeUp


def _to_iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).isoformat()
    return dt.astimezone(timezone.utc).isoformat()


class LocalScheduler:
    """Stores delayed agent wake-ups in the ``local_scheduled_jobs`` table."""

    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock) -> None:
        self._conn = conn
        self._lock = lock

    def schedule(self, job: WakeUp, at: datetime) -> str:
        """Schedule ``job`` at ``at`` using ``job.token`` as an idempotent key."""
        run_at = _to_iso_utc(at)
        doc = job.model_dump_json()
        with self._lock:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO local_scheduled_jobs
                    (job_id, request_id, run_at, status, attempts, last_error, doc)
                VALUES (?, ?, ?, 'pending', 0, NULL, ?)
                """,
                (job.token, job.request_id, run_at, doc),
            )
            self._conn.commit()
        return job.token

    def cancel_for_request(self, request_id: str) -> int:
        """Mark all pending jobs for ``request_id`` as cancelled."""
        with self._lock:
            cursor = self._conn.execute(
                """
                UPDATE local_scheduled_jobs
                SET status = 'cancelled'
                WHERE request_id = ? AND status = 'pending'
                """,
                (request_id,),
            )
            self._conn.commit()
            return cursor.rowcount

    def due(self, now: datetime) -> list[tuple[str, WakeUp]]:
        """Return pending jobs whose ``run_at`` is at or before ``now``."""
        cutoff = _to_iso_utc(now)
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT job_id, doc
                FROM local_scheduled_jobs
                WHERE status = 'pending' AND run_at <= ?
                ORDER BY run_at ASC, job_id ASC
                """,
                (cutoff,),
            ).fetchall()
        return [(job_id, WakeUp.model_validate_json(doc)) for job_id, doc in rows]

    def mark_done(self, job_id: str) -> None:
        """Mark a scheduled job as completed."""
        with self._lock:
            self._conn.execute(
                "UPDATE local_scheduled_jobs SET status = 'done' WHERE job_id = ?",
                (job_id,),
            )
            self._conn.commit()

    def mark_failed(self, job_id: str, error: str) -> None:
        """Record a job failure and increment its attempt counter."""
        with self._lock:
            self._conn.execute(
                """
                UPDATE local_scheduled_jobs
                SET status = 'failed',
                    attempts = attempts + 1,
                    last_error = ?
                WHERE job_id = ?
                """,
                (error, job_id),
            )
            self._conn.commit()
