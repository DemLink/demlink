"""SQLite repositories for donors, requests, contacts, bookings and decisions."""

from app.adapters.local.sqlite_database import (
    SqliteDatabase,
    dump_model,
    load_model,
    placeholders,
)
from app.domain.enums import TERMINAL_REQUEST_STATUSES
from app.domain.errors import VersionConflict
from app.domain.models import AgentDecision, BloodRequest, Booking, Contact, Donor
from app.localtime import utc_text
from app.ports.clock import Clock

_TERMINAL = tuple(sorted(status.value for status in TERMINAL_REQUEST_STATUSES))
_UPDATE_TTL_SECONDS = 7 * 24 * 3600


class SqliteDonorRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    def get(self, donor_id: str) -> Donor | None:
        rows = self._db.query("SELECT doc FROM donors WHERE donor_id = ?", (donor_id,))
        return load_model(Donor, rows[0][0], "donors", donor_id) if rows else None

    def get_by_chat(self, chat_id: int) -> Donor | None:
        return self.get(f"tg-{chat_id}")

    def put(self, donor: Donor) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO donors (donor_id, blood_type, opted_in, doc)"
            " VALUES (?, ?, ?, ?)",
            (
                donor.donor_id,
                donor.blood_type.value if donor.blood_type else None,
                int(donor.opted_in),
                dump_model(donor),
            ),
        )

    def list_opted_in(self, blood_types: set[str] | None = None) -> list[Donor]:
        if blood_types is None:
            return self._select("WHERE opted_in = 1")
        types = sorted(blood_types)
        return self._select(f"WHERE opted_in = 1 AND blood_type IN ({placeholders(types)})", types)

    def list_all(self) -> list[Donor]:
        return self._select("")

    def _select(self, where: str, params: list[str] | None = None) -> list[Donor]:
        rows = self._db.query(
            f"SELECT donor_id, doc FROM donors {where} ORDER BY donor_id", params or ()
        )
        return [load_model(Donor, doc, "donors", key) for key, doc in rows]


class SqliteRequestRepository:
    def __init__(self, db: SqliteDatabase, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    def get(self, request_id: str) -> BloodRequest | None:
        rows = self._db.query("SELECT doc FROM requests WHERE request_id = ?", (request_id,))
        return load_model(BloodRequest, rows[0][0], "requests", request_id) if rows else None

    def create(self, req: BloodRequest) -> None:
        """Insert a new request. Raises ``sqlite3.IntegrityError`` if it exists."""
        created = req.created_at or self._clock.now()
        saved = req.model_copy(
            update={"created_at": created, "updated_at": req.updated_at or created}
        )
        self._db.execute(
            "INSERT INTO requests (request_id, status, version, created_at, doc)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                saved.request_id,
                saved.status.value,
                saved.version,
                utc_text(created),
                dump_model(saved),
            ),
        )

    def update(self, req: BloodRequest, expected_version: int) -> BloodRequest:
        saved = req.model_copy(
            update={"version": expected_version + 1, "updated_at": self._clock.now()}
        )
        changed = self._db.execute(
            "UPDATE requests SET status = ?, version = ?, doc = ?"
            " WHERE request_id = ? AND version = ?",
            (
                saved.status.value,
                saved.version,
                dump_model(saved),
                saved.request_id,
                expected_version,
            ),
        )
        if changed == 0:
            raise VersionConflict(
                f"Version conflict on request {req.request_id} (expected {expected_version})"
            )
        return saved

    def list(self, statuses: set[str] | None = None, limit: int = 50) -> list[BloodRequest]:
        wanted = sorted(statuses) if statuses else []
        where = f"WHERE status IN ({placeholders(wanted)})" if wanted else ""
        rows = self._db.query(
            f"SELECT request_id, doc FROM requests {where}"
            " ORDER BY created_at DESC, request_id LIMIT ?",
            (*wanted, limit),
        )
        return [load_model(BloodRequest, doc, "requests", key) for key, doc in rows]


class SqliteContactRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    def get(self, request_id: str, donor_id: str) -> Contact | None:
        found = self._select("WHERE c.request_id = ? AND c.donor_id = ?", (request_id, donor_id))
        return found[0] if found else None

    def create(self, contact: Contact) -> bool:
        return self._db.insert_if_absent(
            "INSERT INTO contacts (request_id, donor_id, sent_at, needs_staff_review, doc)"
            " VALUES (?, ?, ?, ?, ?)",
            self._row(contact),
        )

    def put(self, contact: Contact) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO contacts"
            " (request_id, donor_id, sent_at, needs_staff_review, doc) VALUES (?, ?, ?, ?, ?)",
            self._row(contact),
        )

    def for_request(self, request_id: str) -> list[Contact]:
        return self._select("WHERE c.request_id = ? ORDER BY c.sent_at, c.donor_id", (request_id,))

    def open_for_donor(self, donor_id: str) -> list[Contact]:
        return self._select(
            "JOIN requests r ON r.request_id = c.request_id WHERE c.donor_id = ?"
            f" AND r.status NOT IN ({placeholders(_TERMINAL)})"
            " ORDER BY c.sent_at DESC, c.request_id",
            (donor_id, *_TERMINAL),
        )

    def needing_review(self) -> list[Contact]:
        return self._select("WHERE c.needs_staff_review = 1 ORDER BY c.sent_at, c.donor_id")

    def all_finished(self) -> list[Contact]:
        return self._select(
            "JOIN requests r ON r.request_id = c.request_id"
            f" WHERE r.status IN ({placeholders(_TERMINAL)}) ORDER BY c.sent_at, c.donor_id",
            _TERMINAL,
        )

    def _select(self, clause: str, params: tuple = ()) -> list[Contact]:
        rows = self._db.query(
            f"SELECT c.request_id, c.donor_id, c.doc FROM contacts c {clause}", params
        )
        return [load_model(Contact, doc, "contacts", f"{req}/{donor}") for req, donor, doc in rows]

    @staticmethod
    def _row(contact: Contact) -> tuple:
        return (
            contact.request_id,
            contact.donor_id,
            utc_text(contact.sent_at),
            int(contact.needs_staff_review),
            dump_model(contact),
        )


class SqliteBookingRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    def get(self, booking_id: str) -> Booking | None:
        rows = self._db.query("SELECT doc FROM bookings WHERE booking_id = ?", (booking_id,))
        return load_model(Booking, rows[0][0], "bookings", booking_id) if rows else None

    def create(self, booking: Booking) -> bool:
        return self._db.insert_if_absent(
            "INSERT INTO bookings (booking_id, request_id, doc) VALUES (?, ?, ?)",
            self._row(booking),
        )

    def put(self, booking: Booking) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO bookings (booking_id, request_id, doc) VALUES (?, ?, ?)",
            self._row(booking),
        )

    def for_request(self, request_id: str) -> list[Booking]:
        return self._select("WHERE request_id = ?", (request_id,))

    def all(self) -> list[Booking]:
        return self._select("")

    def _select(self, where: str, params: tuple = ()) -> list[Booking]:
        rows = self._db.query(
            f"SELECT booking_id, doc FROM bookings {where} ORDER BY booking_id", params
        )
        return [load_model(Booking, doc, "bookings", key) for key, doc in rows]

    @staticmethod
    def _row(booking: Booking) -> tuple:
        return (booking.booking_id, booking.request_id, dump_model(booking))


class SqliteDecisionRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    def add(self, decision: AgentDecision) -> None:
        self._db.execute(
            "INSERT INTO agent_decisions (request_id, decided_at, doc) VALUES (?, ?, ?)",
            (decision.request_id, utc_text(decision.decided_at), dump_model(decision)),
        )

    def for_request(self, request_id: str) -> list[AgentDecision]:
        rows = self._db.query(
            "SELECT decided_at, doc FROM agent_decisions WHERE request_id = ?"
            " ORDER BY decided_at, seq",
            (request_id,),
        )
        return [
            load_model(AgentDecision, doc, "agent_decisions", f"{request_id}/{decided_at}")
            for decided_at, doc in rows
        ]


class SqliteProcessedUpdateRepository:
    def __init__(self, db: SqliteDatabase, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    def mark_if_new(self, update_id: int) -> bool:
        """Record a Telegram update. Return False when it was seen before."""
        now = self._clock.now()
        self._db.execute(
            "DELETE FROM processed_updates WHERE expires_at < ?", (int(now.timestamp()),)
        )
        return self._db.insert_if_absent(
            "INSERT INTO processed_updates (update_id, processed_at, expires_at) VALUES (?, ?, ?)",
            (update_id, utc_text(now), int(now.timestamp()) + _UPDATE_TTL_SECONDS),
        )
