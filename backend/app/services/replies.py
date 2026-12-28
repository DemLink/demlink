"""Counting donor answers for one request."""

from collections.abc import Iterable
from datetime import datetime, timedelta

from pydantic import BaseModel

from app.domain.enums import ContactRole, DeliveryStatus, Intent
from app.domain.models import Contact


class ReplyStats(BaseModel):
    """How donors answered so far."""

    confirmed: int = 0  # primary donors
    standby: int = 0
    pending: int = 0  # delivered, no answer yet
    declined: int = 0
    unclear: int = 0  # waiting for staff review
    yes_unassigned: int = 0  # said yes, no role yet


def count_replies(contacts: Iterable[Contact]) -> ReplyStats:
    stats = ReplyStats()
    for contact in contacts:
        if contact.needs_staff_review:
            stats.unclear += 1
        if contact.role == ContactRole.PRIMARY:
            stats.confirmed += 1
        elif contact.role == ContactRole.STANDBY:
            stats.standby += 1
        elif contact.intent == Intent.YES:
            stats.yes_unassigned += 1
        elif contact.intent == Intent.NO:
            stats.declined += 1
        elif contact.intent == Intent.NONE and contact.delivery_status == DeliveryStatus.SENT:
            stats.pending += 1
    return stats


def expected_soon(
    contacts: Iterable[Contact], now: datetime, window_minutes: float
) -> list[Contact]:
    """Donors who may still confirm (DI-03).

    These are donors who have not answered yet, and donors who said yes but
    have not chosen a time. Both count only inside the response window.
    """
    oldest = now - timedelta(minutes=window_minutes)
    return [
        contact
        for contact in contacts
        if contact.role == ContactRole.NONE
        and contact.delivery_status == DeliveryStatus.SENT
        and (
            (contact.intent == Intent.NONE and contact.sent_at >= oldest)
            or (
                contact.intent == Intent.YES
                and contact.chosen_slot is None
                and (contact.answered_at or contact.sent_at) >= oldest
            )
        )
    ]
