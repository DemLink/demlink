"""ISO weeks, written as ``2027-W02``."""

from datetime import date, datetime, timedelta

from app.domain.errors import ValidationFailed
from app.localtime import local_date


def week_of(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def monday_of(week: str) -> date:
    try:
        year, number = week.split("-W")
        return date.fromisocalendar(int(year), int(number), 1)
    except ValueError:
        raise ValidationFailed(f"{week!r} is not a week such as 2027-W02") from None


def current_week(now: datetime) -> str:
    return week_of(local_date(now))


def shift_week(week: str, by: int) -> str:
    return week_of(monday_of(week) + timedelta(weeks=by))
