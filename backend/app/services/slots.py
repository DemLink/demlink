"""Donation times that donors can choose for a request."""

from datetime import date, datetime, time, timedelta

from app.domain.models import BloodRequest
from app.localtime import LOCAL_TZ, to_local, to_utc
from app.services.areas import CentreInfo


def open_slots(req: BloodRequest, centre: CentreInfo, now: datetime) -> list[datetime]:
    """Start times (UTC) of the slots a donor can still choose.

    Slots are on the day of the deadline and start before it. When the
    deadline is earlier than the first slot of that day, the day before is
    used. A slot that has started stays open until its end.
    """
    deadline = to_local(req.deadline)
    for day in (deadline.date(), deadline.date() - timedelta(days=1)):
        slots = [(_at(day, start), _at(day, end)) for start, end in centre.slot_times]
        before_deadline = [(start, end) for start, end in slots if start < deadline]
        if before_deadline:
            return [to_utc(start) for start, end in before_deadline if end > now]
    return []


def _at(day: date, clock_time: time) -> datetime:
    return datetime.combine(day, clock_time, LOCAL_TZ)
