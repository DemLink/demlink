"""DynamoDB repositories for donors, requests, contacts, bookings and decisions."""

from datetime import timedelta

from boto3.dynamodb.conditions import Attr, Key

from app.adapters.aws.dynamodb_table import DynamoTable, to_item
from app.domain.enums import TERMINAL_REQUEST_STATUSES
from app.domain.errors import VersionConflict
from app.domain.models import AgentDecision, BloodRequest, Booking, Contact, Donor
from app.localtime import utc_text
from app.ports.clock import Clock

_TERMINAL = {status.value for status in TERMINAL_REQUEST_STATUSES}
_UPDATE_TTL = timedelta(days=7)


class DynamoDonorRepository:
    def __init__(self, table: DynamoTable) -> None:
        self._table = table

    def get(self, donor_id: str) -> Donor | None:
        return self._table.get(Donor, {"donor_id": donor_id})

    def get_by_chat(self, chat_id: int) -> Donor | None:
        return self.get(f"tg-{chat_id}")

    def put(self, donor: Donor) -> None:
        self._table.put(to_item(donor))

    def list_opted_in(self, blood_types: set[str] | None = None) -> list[Donor]:
        condition = Attr("opted_in").eq(True)
        if blood_types is not None:
            if not blood_types:
                return []
            condition &= Attr("blood_type").is_in(sorted(blood_types))
        return self._sorted(self._table.scan(Donor, condition))

    def list_all(self) -> list[Donor]:
        return self._sorted(self._table.scan(Donor))

    @staticmethod
    def _sorted(donors: list[Donor]) -> list[Donor]:
        return sorted(donors, key=lambda donor: donor.donor_id)


class DynamoRequestRepository:
    def __init__(self, table: DynamoTable, clock: Clock) -> None:
        self._table = table
        self._clock = clock

    def get(self, request_id: str) -> BloodRequest | None:
        return self._table.get(BloodRequest, {"request_id": request_id})

    def create(self, req: BloodRequest) -> None:
        created = req.created_at or self._clock.now()
        saved = req.model_copy(
            update={"created_at": created, "updated_at": req.updated_at or created}
        )
        if not self._table.put_new(to_item(saved), "request_id"):
            raise VersionConflict(f"Request {req.request_id} already exists")

    def update(self, req: BloodRequest, expected_version: int) -> BloodRequest:
        saved = req.model_copy(
            update={"version": expected_version + 1, "updated_at": self._clock.now()}
        )
        if not self._table.put(to_item(saved), Attr("version").eq(expected_version)):
            raise VersionConflict(
                f"Version conflict on request {req.request_id} (expected {expected_version})"
            )
        return saved

    def list(self, statuses: set[str] | None = None, limit: int | None = 50) -> list[BloodRequest]:
        condition = Attr("status").is_in(sorted(statuses)) if statuses else None
        found = self._table.scan(BloodRequest, condition)
        found.sort(key=lambda req: req.request_id)
        found.sort(key=lambda req: req.created_at, reverse=True)
        return found[:limit]


class DynamoContactRepository:
    """Key: request and donor. Other questions need a scan, which is fine at demo size."""

    def __init__(self, table: DynamoTable, requests: DynamoRequestRepository) -> None:
        self._table = table
        self._requests = requests

    def get(self, request_id: str, donor_id: str) -> Contact | None:
        return self._table.get(Contact, {"request_id": request_id, "donor_id": donor_id})

    def create(self, contact: Contact) -> bool:
        return self._table.put_new(to_item(contact), "request_id")

    def put(self, contact: Contact) -> None:
        self._table.put(to_item(contact))

    def for_request(self, request_id: str) -> list[Contact]:
        return self._sorted(self._table.query(Contact, Key("request_id").eq(request_id)))

    def open_for_donor(self, donor_id: str) -> list[Contact]:
        """The donor's contacts of running requests, newest first."""
        contacts = self._table.scan(Contact, Attr("donor_id").eq(donor_id))
        running = [
            contact
            for contact in contacts
            if (request := self._requests.get(contact.request_id))
            and request.status.value not in _TERMINAL
        ]
        running.sort(key=lambda contact: contact.request_id)
        running.sort(key=lambda contact: contact.sent_at, reverse=True)
        return running

    def needing_review(self) -> list[Contact]:
        return self._sorted(self._table.scan(Contact, Attr("needs_staff_review").eq(True)))

    def all_finished(self) -> list[Contact]:
        finished = {req.request_id for req in self._requests.list(_TERMINAL, limit=None)}
        contacts = self._table.scan(Contact)
        return self._sorted([c for c in contacts if c.request_id in finished])

    @staticmethod
    def _sorted(contacts: list[Contact]) -> list[Contact]:
        return sorted(contacts, key=lambda contact: (contact.sent_at, contact.donor_id))


class DynamoBookingRepository:
    def __init__(self, table: DynamoTable) -> None:
        self._table = table

    def get(self, booking_id: str) -> Booking | None:
        return self._table.get(Booking, {"booking_id": booking_id})

    def create(self, booking: Booking) -> bool:
        return self._table.put_new(to_item(booking), "booking_id")

    def put(self, booking: Booking) -> None:
        self._table.put(to_item(booking))

    def for_request(self, request_id: str) -> list[Booking]:
        return self._sorted(self._table.scan(Booking, Attr("request_id").eq(request_id)))

    def all(self) -> list[Booking]:
        return self._sorted(self._table.scan(Booking))

    @staticmethod
    def _sorted(bookings: list[Booking]) -> list[Booking]:
        return sorted(bookings, key=lambda booking: booking.booking_id)


class DynamoDecisionRepository:
    """Key: request and time, so a query returns the log in order."""

    def __init__(self, table: DynamoTable) -> None:
        self._table = table

    def add(self, decision: AgentDecision) -> None:
        """Append to the log. Decisions of the same microsecond keep their order."""
        moment = decision.decided_at
        while not self._table.put_new(to_item(decision, decided_at=utc_text(moment)), "request_id"):
            moment += timedelta(microseconds=1)

    def for_request(self, request_id: str) -> list[AgentDecision]:
        return self._table.query(AgentDecision, Key("request_id").eq(request_id))


class DynamoProcessedUpdateRepository:
    def __init__(self, table: DynamoTable, clock: Clock) -> None:
        self._table = table
        self._clock = clock

    def mark_if_new(self, update_id: int) -> bool:
        """Record a Telegram update. Return False when it was seen before.

        DynamoDB deletes old entries itself, some time after ``expires_at``.
        """
        now = self._clock.now()
        return self._table.put_new(
            {
                "update_id": update_id,
                "processed_at": utc_text(now),
                "expires_at": int((now + _UPDATE_TTL).timestamp()),
            },
            "update_id",
        )
