"""Pydantic domain models for DemLink.

These models define the canonical data shapes crossing layer boundaries
and match ``docs/04-database.md`` §4 and ``docs/05-api-spec.md`` §5.
They are completely independent of databases, HTTP frameworks, and cloud SDKs.
"""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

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

# Telegram enforces a strict 64-byte UTF-8 limit on inline callback data.
MAX_CALLBACK_DATA_BYTES = 64


class Donor(BaseModel):
    """Registered (or partially registered) potential donor."""

    donor_id: str
    telegram_chat_id: int
    opted_in: bool = False
    consent_at: datetime | None = None
    full_name: str | None = None
    gender: Gender | None = None
    blood_type: BloodType | None = None
    date_of_birth: date | None = None
    weight_band: WeightBand | None = None
    last_donation_band: LastDonationBand | None = None
    last_donation_band_at: datetime | None = None
    last_donation_date: date | None = None
    past_donations: int = Field(default=0, ge=0)
    area_id: str | None = None
    phone: str | None = None
    language: Language | None = None
    registration_state: RegistrationState = RegistrationState.CONSENT
    last_contacted_at: datetime | None = None
    reachable: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class BloodRequest(BaseModel):
    """Blood donation request created by hospital or blood bank staff."""

    request_id: str
    requester: str
    centre_id: str
    blood_type: BloodType
    accepted_donor_types: list[BloodType] = Field(default_factory=list)
    units_needed: int = Field(ge=1, le=20)
    urgency: Urgency
    buffer_factor: float = Field(gt=0)
    confirm_target: int = Field(ge=1)
    deadline: datetime
    status: RequestStatus = RequestStatus.CREATED
    current_wave: int = Field(default=0, ge=0)
    search_radius_level: int = Field(default=0, ge=0)
    cooldown_override: bool = False  # OQ-17: disabled by default; staff opt-in per request
    proposed_wave: list[dict[str, Any]] | None = None
    units_donated: int = Field(default=0, ge=0)
    approved_by: str | None = None
    approved_at: datetime | None = None
    cancelled_by: str | None = None
    cancelled_at: datetime | None = None
    cancel_reason: str | None = None
    version: int = Field(default=0, ge=0)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("blood_type")
    @classmethod
    def _reject_unknown_blood_type(cls, value: BloodType) -> BloodType:
        if value == BloodType.UNKNOWN:
            raise ValueError("BloodRequest blood_type cannot be 'unknown'")
        return value

    @model_validator(mode="after")
    def _validate_confirm_target(self) -> "BloodRequest":
        if self.confirm_target < self.units_needed:
            raise ValueError("confirm_target must be >= units_needed")
        return self


class Contact(BaseModel):
    """Record of contacting a specific donor for a specific request.

    Composite identity is ``(request_id, donor_id)``.
    """

    request_id: str
    donor_id: str
    wave_number: int = Field(ge=1)
    wave_slot_kind: WaveSlotKind
    sent_at: datetime
    delivery_status: DeliveryStatus = DeliveryStatus.SENT
    show_up_score: float = Field(ge=0.0, le=1.0)
    model_version: str
    features: dict[str, Any] = Field(default_factory=dict)
    answer_source: AnswerSource | None = None
    reply_text: str | None = None
    intent: Intent = Intent.NONE
    interpretation: dict[str, Any] | None = None
    needs_staff_review: bool = False
    preferred_time_note: str | None = None
    chosen_slot: datetime | None = None
    role: ContactRole = ContactRole.NONE
    answered_at: datetime | None = None
    reply_history: list[dict[str, Any]] = Field(default_factory=list)


class Booking(BaseModel):
    """Confirmed donation slot for a primary donor.

    ``booking_id`` is deterministic (``b-<request_id>-<donor_id>``) to prevent
    duplicate bookings for the same donor and request.
    """

    booking_id: str
    donor_id: str
    request_id: str
    slot_time: datetime
    status: BookingStatus = BookingStatus.BOOKED
    reconfirm_sent_at: datetime | None = None
    outcome_recorded_by: str | None = None
    outcome_recorded_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @model_validator(mode="after")
    def _validate_booking_id(self) -> "Booking":
        expected = f"b-{self.request_id}-{self.donor_id}"
        if self.booking_id != expected:
            raise ValueError(f"booking_id must be '{expected}', got '{self.booking_id}'")
        return self


class AgentDecision(BaseModel):
    """Audit log entry written for every action taken by the agent."""

    request_id: str
    decided_at: datetime
    step: AgentStep
    action: str
    facts: dict[str, Any] = Field(default_factory=dict)
    reason: str
    explanation: str


class CampaignRecommendation(BaseModel):
    """Recommended donation campaign location, day, and time."""

    rec_id: str
    week: str
    blood_type: BloodType
    area_id: str
    suggested_date: date
    suggested_time: str
    location: str | None = None
    donors_registered: int = Field(ge=0)
    expected_donors: float = Field(ge=0.0)
    rule_score: float = Field(ge=0.0, le=1.0)
    method: RecommendationMethod
    factors: dict[str, Any] = Field(default_factory=dict)
    features: dict[str, float] = Field(default_factory=dict)  # snapshot for later training
    reason: str
    status: RecommendationStatus = RecommendationStatus.PROPOSED
    actual_donations: int | None = None
    decided_by: str | None = None
    decided_at: datetime | None = None


class Campaign(BaseModel):
    """Historical (or simulated) held campaign used to train the turnout model."""

    campaign_id: str
    area_id: str
    date: date
    slot: Literal["morning", "afternoon"]
    target_blood_types: list[BloodType]
    features: dict[str, Any] = Field(default_factory=dict)
    donations: int = Field(ge=0)
    source: str


class DemandForecast(BaseModel):
    """Weekly blood demand forecast per blood type and centre."""

    blood_type: BloodType
    week: str
    centre_id: str
    predicted_units: float = Field(ge=0.0)
    actual_units: int | None = None
    model_version: str


class WakeUp(BaseModel):
    """Payload delivered to the agent when a wake-up is triggered."""

    request_id: str
    step: Literal["propose", "check", "reconfirm", "reconfirm_timeout", "promote"]
    token: str = Field(min_length=1)


class Interpretation(BaseModel):
    """Validated structured interpretation of a donor's free-text reply."""

    intent: Literal["yes", "no", "later", "unclear"]
    preferred_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    time_qualifier: Literal["after", "before", "at"] | None = None
    language: Literal["am", "en", "mixed", "unknown"]
    confidence: float = Field(ge=0.0, le=1.0)
    source: Literal["llm", "keywords", "fallback_unclear"]

    @model_validator(mode="after")
    def _drop_qualifier_without_time(self) -> "Interpretation":
        if self.preferred_time is None:
            self.time_qualifier = None
        return self

    @property
    def time_note(self) -> str | None:
        """Readable time preference, for example ``after 14:00``."""
        if self.preferred_time is None:
            return None
        return f"{self.time_qualifier or 'at'} {self.preferred_time}"


class StaffUser(BaseModel):
    """Authenticated staff member identity extracted from auth headers."""

    user_id: str
    groups: list[str] = Field(default_factory=list)


class Button(BaseModel):
    """Inline button sent through the Messenger port."""

    label: str
    data: str

    @field_validator("data")
    @classmethod
    def _check_callback_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > MAX_CALLBACK_DATA_BYTES:
            raise ValueError(f"Button callback data exceeds {MAX_CALLBACK_DATA_BYTES} UTF-8 bytes")
        return value


class SendResult(BaseModel):
    """Outcome of a single outbound Messenger send operation."""

    ok: bool
    blocked: bool = False
    error: str | None = None
