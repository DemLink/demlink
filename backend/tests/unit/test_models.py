"""Unit tests for domain enums and Pydantic model validators."""

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.domain.enums import (
    AgentStep,
    AnswerSource,
    BloodType,
    BookingStatus,
    ContactRole,
    DeliveryStatus,
    Gender,
    Intent,
    Language,
    LastDonationBand,
    RecommendationMethod,
    RecommendationStatus,
    RegistrationState,
    RequestStatus,
    Urgency,
    WaveSlotKind,
    WeightBand,
)
from app.domain.models import BloodRequest, Booking, Button, Contact, Donor, WakeUp


def test_enum_values_match_database_spec() -> None:
    assert [e.value for e in BloodType] == [
        "A+",
        "A-",
        "B+",
        "B-",
        "AB+",
        "AB-",
        "O+",
        "O-",
        "unknown",
    ]
    assert [e.value for e in Gender] == ["male", "female"]
    assert [e.value for e in Language] == ["en", "am"]
    assert [e.value for e in WeightBand] == ["under_45", "45_or_more"]
    assert [e.value for e in LastDonationBand] == [
        "never",
        "under_3_months",
        "3_to_6_months",
        "over_6_months",
    ]
    assert [e.value for e in RegistrationState] == [
        "consent",
        "language",
        "name",
        "gender",
        "blood_type",
        "dob",
        "weight",
        "last_donation",
        "area",
        "phone",
        "review",
        "done",
    ]
    assert [e.value for e in Urgency] == ["normal", "urgent"]
    assert [e.value for e in RequestStatus] == [
        "Created",
        "AwaitingApproval",
        "Recruiting",
        "Escalated",
        "Booked",
        "Completed",
        "Cancelled",
    ]
    assert [e.value for e in Intent] == ["none", "yes", "no", "later", "unclear"]
    assert [e.value for e in AnswerSource] == ["button", "typed", "staff"]
    assert [e.value for e in ContactRole] == ["none", "primary", "standby"]
    assert [e.value for e in DeliveryStatus] == ["sent", "failed"]
    assert [e.value for e in WaveSlotKind] == ["exploit", "explore"]
    assert [e.value for e in BookingStatus] == [
        "booked",
        "reconfirmed",
        "cancelled",
        "donated",
        "deferred",
        "no_show",
    ]
    assert [e.value for e in RecommendationStatus] == [
        "proposed",
        "accepted",
        "rejected",
        "done",
    ]
    assert [e.value for e in RecommendationMethod] == [
        "rule",
        "m1_showup_sum",
        "m2_model",
    ]
    assert [e.value for e in AgentStep] == [
        "propose",
        "check",
        "reconfirm",
        "reconfirm_timeout",
        "promote",
    ]


def test_button_data_limit() -> None:
    ok_btn = Button(label="Yes", data="a" * 64)
    assert len(ok_btn.data.encode("utf-8")) == 64

    with pytest.raises(ValidationError):
        Button(label="Too long", data="a" * 65)


def test_booking_id_format() -> None:
    now = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)
    booking = Booking(
        booking_id="b-r-1a2b3c4d-tg-123",
        donor_id="tg-123",
        request_id="r-1a2b3c4d",
        slot_time=now,
    )
    assert booking.status == BookingStatus.BOOKED

    with pytest.raises(ValidationError):
        Booking(
            booking_id="wrong-id",
            donor_id="tg-123",
            request_id="r-1a2b3c4d",
            slot_time=now,
        )


def test_request_unknown_type_and_target_validation() -> None:
    deadline = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)
    with pytest.raises(ValidationError):
        BloodRequest(
            request_id="r-1",
            requester="alice",
            centre_id="bole_centre",
            blood_type=BloodType.UNKNOWN,
            units_needed=2,
            urgency=Urgency.NORMAL,
            buffer_factor=1.5,
            confirm_target=3,
            deadline=deadline,
        )

    with pytest.raises(ValidationError):
        BloodRequest(
            request_id="r-2",
            requester="alice",
            centre_id="bole_centre",
            blood_type=BloodType.O_NEG,
            units_needed=4,
            urgency=Urgency.URGENT,
            buffer_factor=2.0,
            confirm_target=3,
            deadline=deadline,
        )


def test_defaults_on_donor_contact_and_wakeup() -> None:
    donor = Donor(donor_id="tg-1", telegram_chat_id=1)
    assert donor.opted_in is False
    assert donor.reachable is True
    assert donor.registration_state == RegistrationState.CONSENT

    contact = Contact(
        request_id="r-1",
        donor_id="tg-1",
        wave_number=1,
        wave_slot_kind=WaveSlotKind.EXPLOIT,
        sent_at=datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc),
        show_up_score=0.75,
        model_version="baseline",
    )
    assert contact.intent == Intent.NONE
    assert contact.role == ContactRole.NONE

    with pytest.raises(ValidationError):
        WakeUp(request_id="r-1", step="check", token="")
