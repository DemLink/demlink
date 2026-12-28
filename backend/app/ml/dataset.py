"""Training rows for the show-up model, read from finished requests.

Features come from the values stored on each contact when its message was
sent. They are never recomputed, which rules out leakage from later events.
"""

import csv
from pathlib import Path

from app.domain.enums import (
    BookingStatus,
    ContactRole,
    DeliveryStatus,
    Intent,
    RequestStatus,
)
from app.domain.models import Contact
from app.localtime import to_utc
from app.ml.features import FEATURE_NAMES
from app.ports.repositories import Repositories

CSV_COLUMNS: tuple[str, ...] = ("request_id", "donor_id", "sent_at", *FEATURE_NAMES, "donated")


def _has_known_outcome(contact: Contact) -> bool:
    """False when the donor never had the chance to donate.

    A message that was not delivered, or a standby donor who said yes but was
    never needed, says nothing about whether the donor would have come.
    """
    never_needed = contact.intent == Intent.YES and contact.role == ContactRole.STANDBY
    return contact.delivery_status == DeliveryStatus.SENT and not never_needed


def build_training_rows(repos: Repositories) -> list[dict[str, object]]:
    """One row per contact of a completed request, oldest first."""
    donated = {
        (booking.request_id, booking.donor_id)
        for booking in repos.bookings.all()
        if booking.status == BookingStatus.DONATED
    }
    completed: dict[str, bool] = {}
    rows: list[dict[str, object]] = []
    for contact in repos.contacts.all_finished():
        if contact.request_id not in completed:
            request = repos.requests.get(contact.request_id)
            completed[contact.request_id] = (
                request is not None and request.status == RequestStatus.COMPLETED
            )
        if not completed[contact.request_id] or not _has_known_outcome(contact):
            continue
        if any(contact.features.get(name) is None for name in FEATURE_NAMES):
            continue
        rows.append(
            {
                "request_id": contact.request_id,
                "donor_id": contact.donor_id,
                "sent_at": to_utc(contact.sent_at).isoformat(),
                **{name: float(contact.features[name]) for name in FEATURE_NAMES},
                "donated": int((contact.request_id, contact.donor_id) in donated),
            }
        )
    rows.sort(key=lambda row: (row["sent_at"], row["request_id"], row["donor_id"]))
    return rows


def export_history_csv(repos: Repositories, path: str | Path) -> int:
    """Write the training rows to ``path`` and return how many were written."""
    rows = build_training_rows(repos)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
