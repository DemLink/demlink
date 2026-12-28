"""Local scheduler: agent wake-ups stored in SQLite (ADR-019).

``run_due_jobs`` executes whatever is due. The CLI calls it once (``tick``)
or in a loop (``run-scheduler``). On AWS, EventBridge Scheduler does this job.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from app.adapters.local.sqlite_database import SqliteDatabase
from app.domain.models import WakeUp
from app.localtime import utc_text

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
RETRY_DELAY = timedelta(minutes=1)


class LocalScheduler:
    """Stores wake-ups in the ``local_scheduled_jobs`` table."""

    def __init__(self, database: SqliteDatabase) -> None:
        self._db = database

    def schedule(self, job: WakeUp, at: datetime) -> str:
        """Plan ``job`` at ``at``. The token is the key.

        Planning a token that is still pending changes nothing. A token whose
        earlier run has finished is planned again, so an event that arrives in
        the same minute as that run is not lost.
        """
        self._db.execute(
            """
            INSERT INTO local_scheduled_jobs (job_id, request_id, run_at, status, doc)
            VALUES (?, ?, ?, 'pending', ?)
            ON CONFLICT(job_id) DO UPDATE
                SET status = 'pending', run_at = excluded.run_at, attempts = 0, last_error = NULL
                WHERE local_scheduled_jobs.status <> 'pending'
            """,
            (job.token, job.request_id, utc_text(at), job.model_dump_json()),
        )
        return job.token

    def cancel_for_request(self, request_id: str) -> int:
        """Cancel all pending jobs of a request and return how many there were."""
        return self._db.execute(
            "UPDATE local_scheduled_jobs SET status = 'cancelled'"
            " WHERE request_id = ? AND status = 'pending'",
            (request_id,),
        )

    def due(self, now: datetime) -> list[tuple[str, WakeUp]]:
        """Pending jobs whose time has come, oldest first."""
        rows = self._db.query(
            "SELECT job_id, doc FROM local_scheduled_jobs"
            " WHERE status = 'pending' AND run_at <= ? ORDER BY run_at, job_id",
            (utc_text(now),),
        )
        return [(job_id, WakeUp.model_validate_json(doc)) for job_id, doc in rows]

    def next_run_at(self) -> datetime | None:
        """Time of the earliest pending job."""
        rows = self._db.query(
            "SELECT MIN(run_at) FROM local_scheduled_jobs WHERE status = 'pending'"
        )
        return datetime.fromisoformat(rows[0][0]) if rows[0][0] else None

    def mark_done(self, job_id: str) -> None:
        self._db.execute(
            "UPDATE local_scheduled_jobs SET status = 'done' WHERE job_id = ?", (job_id,)
        )

    def mark_failed(self, job_id: str, error: str, retry_at: datetime | None = None) -> None:
        """Record a failure. With ``retry_at`` the job runs again, up to MAX_ATTEMPTS times."""
        self._db.execute(
            """
            UPDATE local_scheduled_jobs
            SET attempts = attempts + 1,
                last_error = ?,
                status = CASE WHEN ? IS NOT NULL AND attempts + 1 < ?
                    THEN 'pending' ELSE 'failed' END,
                run_at = COALESCE(?, run_at)
            WHERE job_id = ?
            """,
            (
                error,
                utc_text(retry_at) if retry_at else None,
                MAX_ATTEMPTS,
                utc_text(retry_at) if retry_at else None,
                job_id,
            ),
        )


def run_due_jobs(
    scheduler: LocalScheduler, now: datetime, wake_up: Callable[[WakeUp], None]
) -> int:
    """Run every due job once. One failing job never stops the others."""
    due = scheduler.due(now)
    for job_id, job in due:
        # Marked first: work planned under the same token during the run stays pending.
        scheduler.mark_done(job_id)
        try:
            wake_up(job)
        except Exception as exc:  # noqa: BLE001 - the loop must survive any job error
            logger.exception("Wake-up failed for request_id=%s step=%s", job.request_id, job.step)
            scheduler.mark_failed(job_id, type(exc).__name__, retry_at=now + RETRY_DELAY)
    return len(due)
