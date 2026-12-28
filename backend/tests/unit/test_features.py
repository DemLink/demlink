"""Send-time features of the show-up model."""

import math
from datetime import date, datetime, timedelta, timezone

from app.domain.enums import (
    BloodType,
    BookingStatus,
    ContactRole,
    Intent,
    Urgency,
    WaveSlotKind,
)
from app.domain.models import BloodRequest, Booking, Contact, Donor
from app.ml.features import FEATURE_NAMES, DonorHistory, build_histories, showup_features
from app.services.areas import load_area_map

NOW = datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc)
AREAS = load_area_map()


def _request(deadline: datetime, urgency: Urgency = Urgency.URGENT) -> BloodRequest:
    return BloodRequest(
        request_id="r-1",
        requester="alice",
        centre_id="bole_centre",
        blood_type=BloodType.O_NEG,
        units_needed=1,
        urgency=urgency,
        buffer_factor=2.0,
        confirm_target=2,
        deadline=deadline,
    )


def _donor(**extra) -> Donor:
    values = {
        "donor_id": "tg-1",
        "telegram_chat_id": 1,
        "area_id": "bole",
        "date_of_birth": date(1996, 12, 22),
        "past_donations": 2,
    }
    return Donor(**{**values, **extra})


def _contact(request_id: str, intent: Intent, role: ContactRole = ContactRole.NONE) -> Contact:
    return Contact(
        request_id=request_id,
        donor_id="tg-1",
        wave_number=1,
        wave_slot_kind=WaveSlotKind.EXPLOIT,
        sent_at=NOW - timedelta(days=30),
        show_up_score=0.5,
        model_version="baseline",
        intent=intent,
        role=role,
    )


def _booking(request_id: str, status: BookingStatus) -> Booking:
    return Booking(
        booking_id=f"b-{request_id}-tg-1",
        donor_id="tg-1",
        request_id=request_id,
        slot_time=NOW,
        status=status,
    )


def test_first_contact_uses_defaults() -> None:
    features = showup_features(
        _donor(), _request(NOW + timedelta(days=1)), NOW, DonorHistory(), AREAS
    )
    assert tuple(features) == FEATURE_NAMES
    assert features == {
        "distance_km": 0.0,
        "past_donations": 2.0,
        "past_yes_rate": 0.5,
        "past_no_show_rate": 0.0,
        "days_since_last_contact": 365.0,
        "is_urgent": 1.0,
        "is_morning": 1.0,  # 08:00 UTC is 11:00 in Addis Ababa
        "age": 30.0,
    }


def test_morning_is_decided_in_local_time() -> None:
    at_noon = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)  # 12:00 local
    before = _request(at_noon - timedelta(minutes=1))
    assert showup_features(_donor(), before, NOW, DonorHistory(), AREAS)["is_morning"] == 1.0
    exact = _request(at_noon)
    assert showup_features(_donor(), exact, NOW, DonorHistory(), AREAS)["is_morning"] == 0.0


def test_last_contact_is_capped_and_unknown_area_is_nan() -> None:
    request = _request(NOW + timedelta(days=1), Urgency.NORMAL)
    recent = _donor(last_contacted_at=NOW - timedelta(days=10))
    old = _donor(last_contacted_at=NOW - timedelta(days=900))
    lost = _donor(area_id="atlantis")
    history = DonorHistory()
    assert showup_features(recent, request, NOW, history, AREAS)["days_since_last_contact"] == 10
    assert showup_features(old, request, NOW, history, AREAS)["days_since_last_contact"] == 365
    assert math.isnan(showup_features(lost, request, NOW, history, AREAS)["distance_km"])


def test_history_counts_only_finished_requests() -> None:
    finished = [
        _contact("r-1", Intent.YES, ContactRole.PRIMARY),
        _contact("r-2", Intent.YES, ContactRole.PRIMARY),
        _contact("r-3", Intent.NO),
        _contact("r-4", Intent.NONE),
    ]
    bookings = [
        _booking("r-1", BookingStatus.DONATED),
        _booking("r-2", BookingStatus.NO_SHOW),
        _booking("r-running", BookingStatus.NO_SHOW),
    ]
    history = build_histories(finished, bookings, prior_yes_rate=0.5)["tg-1"]
    assert history.contacts == 4
    assert history.yes_rate == 2 / 3
    assert history.no_show_rate == 0.5
    assert history.donations == 1
