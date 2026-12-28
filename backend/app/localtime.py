"""Ethiopian local time helpers.

Times are stored and compared in UTC and shown to people in Addis Ababa time.
Ethiopia has used a constant UTC+3 offset with no daylight saving, so a fixed
offset is enough and works on Windows, where Python ships no time zone data.
"""

from datetime import date, datetime, timedelta, timezone

TIMEZONE_NAME = "Africa/Addis_Ababa"
LOCAL_TZ = timezone(timedelta(hours=3), TIMEZONE_NAME)


def to_utc(moment: datetime) -> datetime:
    """Convert to UTC. A value without a time zone is treated as UTC."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def to_local(moment: datetime) -> datetime:
    """Convert to Addis Ababa time."""
    return to_utc(moment).astimezone(LOCAL_TZ)


def local_date(moment: datetime) -> date:
    """Return the calendar date in Addis Ababa at ``moment``."""
    return to_local(moment).date()


def utc_text(moment: datetime) -> str:
    """Fixed-width UTC text, so comparing strings compares times."""
    return to_utc(moment).isoformat(timespec="microseconds")
