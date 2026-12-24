"""Send-time feature extraction for donor show-up prediction (06-ai-ml.md §2.3).

All features are computed strictly from information available at send time so
training and inference share identical logic with zero target leakage.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.domain.models import BloodRequest, Donor
from app.services.areas import AreaMap

# Addis Ababa is UTC+3 (EAT).
_ADDIS_OFFSET = timedelta(hours=3)


@dataclass(frozen=True)
class DonorHistory:
    """Summary of a donor's prior contact history before a given send time."""

    prior_contacts: int = 0
    prior_donations: int = 0
    days_since_last_contact: float | None = None


FEATURE_NAMES: tuple[str, ...] = (
    "distance_km",
    "past_donations",
    "days_since_last_donation",
    "is_morning",
    "is_urgent",
    "is_weekend",
    "prior_contacts",
    "prior_donation_rate",
)


def _to_local(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc) + _ADDIS_OFFSET


def showup_features(
    donor: Donor,
    request: BloodRequest,
    sent_at: datetime,
    centre_area_id: str,
    area_map: AreaMap,
    history: DonorHistory | None = None,
) -> dict[str, float]:
    """Compute the 8 send-time features for predicting donor show-up.

    ``is_morning`` is defined as request deadline before 12:00 local time (DI-12).
    """
    hist = history or DonorHistory()

    if donor.area_id is not None and donor.area_id in area_map.areas and centre_area_id in area_map.areas:
        distance_km = float(area_map.distance_km(donor.area_id, centre_area_id))
    else:
        distance_km = 0.0

    local_sent = _to_local(sent_at)
    local_deadline = _to_local(request.deadline)

    if donor.last_donation_date is not None:
        days_since_last_donation = float(
            max(0, (local_sent.date() - donor.last_donation_date).days)
        )
    else:
        days_since_last_donation = 365.0

    is_morning = 1.0 if local_deadline.hour < 12 else 0.0
    is_urgent = 1.0 if request.urgency.value == "urgent" else 0.0
    is_weekend = 1.0 if local_deadline.weekday() >= 5 else 0.0

    prior_donation_rate = (
        hist.prior_donations / hist.prior_contacts if hist.prior_contacts > 0 else 0.5
    )

    return {
        "distance_km": round(distance_km, 3),
        "past_donations": float(donor.past_donations),
        "days_since_last_donation": days_since_last_donation,
        "is_morning": is_morning,
        "is_urgent": is_urgent,
        "is_weekend": is_weekend,
        "prior_contacts": float(hist.prior_contacts),
        "prior_donation_rate": round(prior_donation_rate, 4),
    }
