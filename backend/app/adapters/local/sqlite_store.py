"""SQLite-backed local repository implementations (ADR-017, ADR-023).

Each entity table stores primary/filter columns alongside a ``doc`` JSON column
so queries stay indexed while full Pydantic models round-trip cleanly.
Document contents are never logged because they may contain donor names/phones.
"""

import json
import sqlite3
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from app.domain.enums import RequestStatus
from app.domain.errors import VersionConflict
from app.domain.models import (
    AgentDecision,
    BloodRequest,
    Booking,
    Campaign,
    CampaignRecommendation,
    Contact,
    DemandForecast,
    Donor,
)
from app.ports.clock import Clock
from app.ports.repositories import Repositories

T = TypeVar("T", bound=BaseModel)

_TERMINAL_REQUEST_STATUSES = {
    RequestStatus.COMPLETED.value,
    RequestStatus.CANCELLED.value,
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS donors (
    donor_id TEXT PRIMARY KEY,
    blood_type TEXT,
    opted_in INTEGER NOT NULL DEFAULT 0,
    area_id TEXT,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_donors_bt ON donors(blood_type, opted_in);

CREATE TABLE IF NOT EXISTS requests (
    request_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    version INTEGER NOT NULL,
    created_at TEXT,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_requests_status ON requests(status, created_at);

CREATE TABLE IF NOT EXISTS contacts (
    request_id TEXT NOT NULL,
    donor_id TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    needs_staff_review INTEGER NOT NULL DEFAULT 0,
    doc TEXT NOT NULL,
    PRIMARY KEY (request_id, donor_id)
);
CREATE INDEX IF NOT EXISTS idx_contacts_donor ON contacts(donor_id, sent_at);
CREATE INDEX IF NOT EXISTS idx_contacts_review ON contacts(needs_staff_review);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    donor_id TEXT NOT NULL,
    status TEXT NOT NULL,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bookings_request ON bookings(request_id);

CREATE TABLE IF NOT EXISTS agent_decisions (
    request_id TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_decisions_request ON agent_decisions(request_id, decided_at);

CREATE TABLE IF NOT EXISTS processed_updates (
    update_id INTEGER PRIMARY KEY,
    processed_at TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS campaign_recommendations (
    rec_id TEXT PRIMARY KEY,
    week TEXT NOT NULL,
    status TEXT NOT NULL,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_recs_week_status ON campaign_recommendations(week, status);

CREATE TABLE IF NOT EXISTS campaigns (
    campaign_id TEXT PRIMARY KEY,
    area_id TEXT NOT NULL,
    date TEXT NOT NULL,
    doc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS demand_forecasts (
    blood_type TEXT NOT NULL,
    week TEXT NOT NULL,
    doc TEXT NOT NULL,
    PRIMARY KEY (blood_type, week)
);

CREATE TABLE IF NOT EXISTS local_scheduled_jobs (
    job_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    run_at TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    doc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_status_run ON local_scheduled_jobs(status, run_at);
"""


def _retry_locked(fn: Callable[[], T]) -> T:
    """Retry transient SQLite locked errors up to 3 times (50 ms backoff)."""
    for attempt in range(4):
        try:
            return fn()
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt == 3:
                raise
            time.sleep(0.05)
    raise RuntimeError("Unreachable")


def _dump(model: BaseModel) -> str:
    return json.dumps(model.model_dump(mode="json"))


def _load(model_cls: type[T], doc: str, table: str, key: str) -> T:
    try:
        return model_cls.model_validate(json.loads(doc))
    except Exception as exc:
        raise ValueError(f"Corrupt JSON document in {table} for key {key}: {exc}") from exc


class SqliteDonorRepository:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock) -> None:
        self._conn = conn
        self._lock = lock

    def get(self, donor_id: str) -> Donor | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT doc FROM donors WHERE donor_id = ?", (donor_id,)
            ).fetchone()
        return _load(Donor, row[0], "donors", donor_id) if row else None

    def get_by_chat(self, chat_id: int) -> Donor | None:
        return self.get(f"tg-{chat_id}")

    def put(self, donor: Donor) -> None:
        bt = donor.blood_type.value if donor.blood_type else None
        doc = _dump(donor)

        def _op() -> None:
            with self._lock:
                self._conn.execute(
                    """
                    INSERT OR REPLACE INTO donors (donor_id, blood_type, opted_in, area_id, doc)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (donor.donor_id, bt, int(donor.opted_in), donor.area_id, doc),
                )
                self._conn.commit()

        _retry_locked(_op)

    def list_opted_in(self, blood_types: set[str] | None = None) -> list[Donor]:
        with self._lock:
            if blood_types is None:
                rows = self._conn.execute(
                    "SELECT donor_id, doc FROM donors WHERE opted_in = 1"
                ).fetchall()
            else:
                if not blood_types:
                    return []
                placeholders = ",".join("?" for _ in blood_types)
                rows = self._conn.execute(
                    f"SELECT donor_id, doc FROM donors WHERE opted_in = 1 AND blood_type IN ({placeholders})",
                    tuple(blood_types),
                ).fetchall()
        return [_load(Donor, doc, "donors", key) for key, doc in rows]

    def list_all(self) -> list[Donor]:
        with self._lock:
            rows = self._conn.execute("SELECT donor_id, doc FROM donors").fetchall()
        return [_load(Donor, doc, "donors", key) for key, doc in rows]


class SqliteRequestRepository:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock, clock: Clock) -> None:
        self._conn = conn
        self._lock = lock
        self._clock = clock

    def get(self, request_id: str) -> BloodRequest | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT doc FROM requests WHERE request_id = ?", (request_id,)
            ).fetchone()
        return _load(BloodRequest, row[0], "requests", request_id) if row else None

    def create(self, req: BloodRequest) -> None:
        created = req.created_at or self._clock.now()
        to_save = req.model_copy(update={"created_at": created, "updated_at": created})
        doc = _dump(to_save)

        def _op() -> None:
            with self._lock:
                self._conn.execute(
                    """
                    INSERT INTO requests (request_id, status, version, created_at, doc)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        to_save.request_id,
                        to_save.status.value,
                        to_save.version,
                        created.isoformat(),
                        doc,
                    ),
                )
                self._conn.commit()

        _retry_locked(_op)

    def update(self, req: BloodRequest, expected_version: int) -> BloodRequest:
        updated = req.model_copy(
            update={"version": expected_version + 1, "updated_at": self._clock.now()}
        )
        doc = _dump(updated)

        def _op() -> int:
            with self._lock:
                cur = self._conn.execute(
                    """
                    UPDATE requests
                    SET status = ?, version = ?, doc = ?
                    WHERE request_id = ? AND version = ?
                    """,
                    (
                        updated.status.value,
                        updated.version,
                        doc,
                        updated.request_id,
                        expected_version,
                    ),
                )
                self._conn.commit()
                return cur.rowcount

        rows_changed = _retry_locked(_op)
        if rows_changed == 0:
            raise VersionConflict(
                f"Version conflict on request {req.request_id} (expected {expected_version})"
            )
        return updated

    def list(self, statuses: set[str] | None = None, limit: int = 50) -> list[BloodRequest]:
        with self._lock:
            if statuses:
                placeholders = ",".join("?" for _ in statuses)
                rows = self._conn.execute(
                    f"""
                    SELECT request_id, doc FROM requests
                    WHERE status IN ({placeholders})
                    ORDER BY created_at DESC LIMIT ?
                    """,
                    (*statuses, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT request_id, doc FROM requests ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [_load(BloodRequest, doc, "requests", key) for key, doc in rows]


class SqliteContactRepository:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock) -> None:
        self._conn = conn
        self._lock = lock

    def get(self, request_id: str, donor_id: str) -> Contact | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT doc FROM contacts WHERE request_id = ? AND donor_id = ?",
                (request_id, donor_id),
            ).fetchone()
        return _load(Contact, row[0], "contacts", f"{request_id}/{donor_id}") if row else None

    def create(self, contact: Contact) -> bool:
        doc = _dump(contact)
        with self._lock:
            try:
                self._conn.execute(
                    """
                    INSERT INTO contacts (request_id, donor_id, sent_at, needs_staff_review, doc)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        contact.request_id,
                        contact.donor_id,
                        contact.sent_at.isoformat(),
                        int(contact.needs_staff_review),
                        doc,
                    ),
                )
                self._conn.commit()
                return True
            except sqlite3.IntegrityError:
                return False

    def put(self, contact: Contact) -> None:
        doc = _dump(contact)

        def _op() -> None:
            with self._lock:
                self._conn.execute(
                    """
                    INSERT OR REPLACE INTO contacts
                        (request_id, donor_id, sent_at, needs_staff_review, doc)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        contact.request_id,
                        contact.donor_id,
                        contact.sent_at.isoformat(),
                        int(contact.needs_staff_review),
                        doc,
                    ),
                )
                self._conn.commit()

        _retry_locked(_op)

    def for_request(self, request_id: str) -> list[Contact]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT donor_id, doc FROM contacts WHERE request_id = ? ORDER BY sent_at ASC",
                (request_id,),
            ).fetchall()
        return [_load(Contact, doc, "contacts", f"{request_id}/{d}") for d, doc in rows]

    def open_for_donor(self, donor_id: str) -> list[Contact]:
        placeholders = ",".join("?" for _ in _TERMINAL_REQUEST_STATUSES)
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT c.request_id, c.doc
                FROM contacts c
                JOIN requests r ON r.request_id = c.request_id
                WHERE c.donor_id = ? AND r.status NOT IN ({placeholders})
                ORDER BY c.sent_at DESC
                """,
                (donor_id, *_TERMINAL_REQUEST_STATUSES),
            ).fetchall()
        return [_load(Contact, doc, "contacts", f"{r}/{donor_id}") for r, doc in rows]

    def needing_review(self) -> list[Contact]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT request_id, donor_id, doc FROM contacts WHERE needs_staff_review = 1"
            ).fetchall()
        return [_load(Contact, doc, "contacts", f"{r}/{d}") for r, d, doc in rows]

    def all_finished(self) -> list[Contact]:
        placeholders = ",".join("?" for _ in _TERMINAL_REQUEST_STATUSES)
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT c.request_id, c.donor_id, c.doc
                FROM contacts c
                JOIN requests r ON r.request_id = c.request_id
                WHERE r.status IN ({placeholders})
                """,
                tuple(_TERMINAL_REQUEST_STATUSES),
            ).fetchall()
        return [_load(Contact, doc, "contacts", f"{r}/{d}") for r, d, doc in rows]


class SqliteBookingRepository:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock) -> None:
        self._conn = conn
        self._lock = lock

    def get(self, booking_id: str) -> Booking | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT doc FROM bookings WHERE booking_id = ?", (booking_id,)
            ).fetchone()
        return _load(Booking, row[0], "bookings", booking_id) if row else None

    def create(self, booking: Booking) -> bool:
        doc = _dump(booking)
        with self._lock:
            try:
                self._conn.execute(
                    """
                    INSERT INTO bookings (booking_id, request_id, donor_id, status, doc)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        booking.booking_id,
                        booking.request_id,
                        booking.donor_id,
                        booking.status.value,
                        doc,
                    ),
                )
                self._conn.commit()
                return True
            except sqlite3.IntegrityError:
                return False

    def put(self, booking: Booking) -> None:
        doc = _dump(booking)

        def _op() -> None:
            with self._lock:
                self._conn.execute(
                    """
                    INSERT OR REPLACE INTO bookings (booking_id, request_id, donor_id, status, doc)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        booking.booking_id,
                        booking.request_id,
                        booking.donor_id,
                        booking.status.value,
                        doc,
                    ),
                )
                self._conn.commit()

        _retry_locked(_op)

    def for_request(self, request_id: str) -> list[Booking]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT booking_id, doc FROM bookings WHERE request_id = ?", (request_id,)
            ).fetchall()
        return [_load(Booking, doc, "bookings", key) for key, doc in rows]

    def all(self) -> list[Booking]:
        with self._lock:
            rows = self._conn.execute("SELECT booking_id, doc FROM bookings").fetchall()
        return [_load(Booking, doc, "bookings", key) for key, doc in rows]


class SqliteDecisionRepository:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock) -> None:
        self._conn = conn
        self._lock = lock

    def add(self, decision: AgentDecision) -> None:
        doc = _dump(decision)
        with self._lock:
            self._conn.execute(
                "INSERT INTO agent_decisions (request_id, decided_at, doc) VALUES (?, ?, ?)",
                (decision.request_id, decision.decided_at.isoformat(), doc),
            )
            self._conn.commit()

    def for_request(self, request_id: str) -> list[AgentDecision]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT decided_at, doc FROM agent_decisions
                WHERE request_id = ?
                ORDER BY decided_at ASC, seq ASC
                """,
                (request_id,),
            ).fetchall()
        return [_load(AgentDecision, doc, "agent_decisions", f"{request_id}/{ts}") for ts, doc in rows]


class SqliteProcessedUpdateRepository:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock, clock: Clock) -> None:
        self._conn = conn
        self._lock = lock
        self._clock = clock

    def mark_if_new(self, update_id: int) -> bool:
        now = self._clock.now().astimezone(timezone.utc)
        expires_at = int(now.timestamp()) + 7 * 24 * 3600
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO processed_updates (update_id, processed_at, expires_at)
                VALUES (?, ?, ?)
                """,
                (update_id, now.isoformat(), expires_at),
            )
            self._conn.commit()
            return cur.rowcount == 1


class SqliteCampaignRecommendationRepository:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock) -> None:
        self._conn = conn
        self._lock = lock

    def put(self, rec: CampaignRecommendation) -> None:
        doc = _dump(rec)
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO campaign_recommendations (rec_id, week, status, doc)
                VALUES (?, ?, ?, ?)
                """,
                (rec.rec_id, rec.week, rec.status.value, doc),
            )
            self._conn.commit()

    def get(self, rec_id: str) -> CampaignRecommendation | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT doc FROM campaign_recommendations WHERE rec_id = ?", (rec_id,)
            ).fetchone()
        return _load(CampaignRecommendation, row[0], "campaign_recommendations", rec_id) if row else None

    def list(
        self, week: str | None = None, status: str | None = None
    ) -> list[CampaignRecommendation]:
        clauses: list[str] = []
        params: list[str] = []
        if week is not None:
            clauses.append("week = ?")
            params.append(week)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT rec_id, doc FROM campaign_recommendations {where}",
                tuple(params),
            ).fetchall()
        return [_load(CampaignRecommendation, doc, "campaign_recommendations", k) for k, doc in rows]


class SqliteCampaignHistoryRepository:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock) -> None:
        self._conn = conn
        self._lock = lock

    def add(self, campaign: Campaign) -> None:
        doc = _dump(campaign)
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO campaigns (campaign_id, area_id, date, doc) VALUES (?, ?, ?, ?)",
                (campaign.campaign_id, campaign.area_id, campaign.date.isoformat(), doc),
            )
            self._conn.commit()

    def all(self) -> list[Campaign]:
        with self._lock:
            rows = self._conn.execute("SELECT campaign_id, doc FROM campaigns").fetchall()
        return [_load(Campaign, doc, "campaigns", k) for k, doc in rows]


class SqliteForecastRepository:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock) -> None:
        self._conn = conn
        self._lock = lock

    def put(self, f: DemandForecast) -> None:
        doc = _dump(f)
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO demand_forecasts (blood_type, week, doc) VALUES (?, ?, ?)",
                (f.blood_type.value, f.week, doc),
            )
            self._conn.commit()

    def list(self, blood_type: str | None = None) -> list[DemandForecast]:
        with self._lock:
            if blood_type is not None:
                rows = self._conn.execute(
                    "SELECT blood_type, week, doc FROM demand_forecasts WHERE blood_type = ?",
                    (blood_type,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT blood_type, week, doc FROM demand_forecasts"
                ).fetchall()
        return [_load(DemandForecast, doc, "demand_forecasts", f"{bt}/{w}") for bt, w, doc in rows]


class SqliteStore:
    """Owns the shared SQLite connection, schema lifecycle, and repository bundle."""

    def __init__(self, db_path: str, clock: Clock) -> None:
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.lock = threading.Lock()
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.repositories = Repositories(
            donors=SqliteDonorRepository(self.conn, self.lock),
            requests=SqliteRequestRepository(self.conn, self.lock, clock),
            contacts=SqliteContactRepository(self.conn, self.lock),
            bookings=SqliteBookingRepository(self.conn, self.lock),
            decisions=SqliteDecisionRepository(self.conn, self.lock),
            processed_updates=SqliteProcessedUpdateRepository(self.conn, self.lock, clock),
            recommendations=SqliteCampaignRecommendationRepository(self.conn, self.lock),
            campaigns=SqliteCampaignHistoryRepository(self.conn, self.lock),
            forecasts=SqliteForecastRepository(self.conn, self.lock),
        )

    def create_schema(self) -> None:
        """Create all tables and indexes idempotently."""
        with self.lock:
            self.conn.executescript(SCHEMA_SQL)
            self.conn.commit()

    def close(self) -> None:
        with self.lock:
            self.conn.close()
