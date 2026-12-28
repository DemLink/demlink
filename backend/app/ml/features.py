"""Send-time features of the show-up model (docs/06-ai-ml.md section 2.3).

Training and live scoring both use this module. Every value is known before
the message is sent, so the model never learns from the future.
"""

import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from app.domain.enums import FINAL_BOOKING_STATUSES, BookingStatus, Intent, Urgency
from app.domain.models import BloodRequest, Booking, Contact, Donor
from app.localtime import local_date, to_local
from app.services.areas import AreaMap

FEATURE_NAMES: tuple[str, ...] = (
    "distance_km",
    "past_donations",
    "past_yes_rate",
    "past_no_show_rate",
    "days_since_last_contact",
    "is_urgent",
    "is_morning",
    "age",
)

MAX_DAYS_SINCE_CONTACT = 365.0
_ANSWERS = frozenset({Intent.YES, Intent.NO, Intent.LATER})


@dataclass(frozen=True)
class DonorHistory:
    """What a donor did in requests that finished before the current one."""

    contacts: int = 0
    answers: int = 0
    yes_answers: int = 0
    bookings: int = 0
    no_shows: int = 0
    donations: int = 0
    prior_yes_rate: float = 0.5

    @property
    def yes_rate(self) -> float:
        """Share of yes answers, or the configured prior without any answer."""
        return self.yes_answers / self.answers if self.answers else self.prior_yes_rate

    @property
    def no_show_rate(self) -> float:
        return self.no_shows / self.bookings if self.bookings else 0.0


def build_histories(
    finished_contacts: Iterable[Contact], bookings: Iterable[Booking], prior_yes_rate: float
) -> dict[str, DonorHistory]:
    """Summarise finished requests per donor. Donors without history are left out."""
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    finished_requests = set()
    for contact in finished_contacts:
        finished_requests.add(contact.request_id)
        donor = counts[contact.donor_id]
        donor["contacts"] += 1
        if contact.intent in _ANSWERS:
            donor["answers"] += 1
        if contact.intent == Intent.YES:
            donor["yes_answers"] += 1
    for booking in bookings:
        if booking.request_id not in finished_requests:
            continue
        if booking.status in FINAL_BOOKING_STATUSES:
            donor = counts[booking.donor_id]
            donor["bookings"] += 1
            donor["no_shows"] += booking.status == BookingStatus.NO_SHOW
            donor["donations"] += booking.status == BookingStatus.DONATED
    return {
        donor_id: DonorHistory(**values, prior_yes_rate=prior_yes_rate)
        for donor_id, values in counts.items()
    }


def showup_features(
    donor: Donor,
    req: BloodRequest,
    now: datetime,
    history: DonorHistory,
    areas: AreaMap,
) -> dict[str, float]:
    """Compute the eight approved features for messaging ``donor`` at ``now``.

    An unknown area gives ``nan`` as distance. Ranking skips such a donor.
    """
    centre = areas.centres[req.centre_id]
    if donor.area_id in areas.areas:
        distance = areas.distance_km(donor.area_id, centre.area_id)
    else:
        distance = math.nan

    if donor.last_contacted_at is None:
        days_since_contact = MAX_DAYS_SINCE_CONTACT
    else:
        elapsed_days = (now - donor.last_contacted_at).total_seconds() / 86400
        days_since_contact = min(max(elapsed_days, 0.0), MAX_DAYS_SINCE_CONTACT)

    return {
        "distance_km": round(distance, 3),
        "past_donations": float(donor.past_donations),
        "past_yes_rate": round(history.yes_rate, 4),
        "past_no_show_rate": round(history.no_show_rate, 4),
        "days_since_last_contact": round(days_since_contact, 2),
        "is_urgent": float(req.urgency == Urgency.URGENT),
        "is_morning": float(to_local(req.deadline).hour < 12),
        "age": _age(donor, now),
    }


def _age(donor: Donor, now: datetime) -> float:
    if donor.date_of_birth is None:
        return math.nan
    today, born = local_date(now), donor.date_of_birth
    before_birthday = (today.month, today.day) < (born.month, born.day)
    return float(today.year - born.year - before_birthday)
