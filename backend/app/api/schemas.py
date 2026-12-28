"""Response and request bodies of the staff API (docs/05-api-spec.md section 3).

Phone numbers, chat ids and full names are never part of a response.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import (
    BloodType,
    BookingStatus,
    ContactRole,
    RecommendationMethod,
    RecommendationStatus,
    RequestStatus,
    Urgency,
)
from app.domain.models import BloodRequest, CampaignRecommendation
from app.services.replies import ReplyStats


class ErrorBody(BaseModel):
    detail: str
    code: str


class StrictBody(BaseModel):
    """Base for request bodies: unknown fields are an error, not ignored."""

    model_config = ConfigDict(extra="forbid")


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    now: datetime  # application time, which may run faster than real time
    stage: str
    demo_mode: bool
    data_source: Literal["simulated"] = "simulated"


class Me(BaseModel):
    user_id: str
    groups: list[str]


class RequestOut(BaseModel):
    request_id: str
    status: RequestStatus
    blood_type: BloodType
    accepted_donor_types: list[BloodType]
    units_needed: int
    urgency: Urgency
    buffer_factor: float
    confirm_target: int
    deadline: datetime
    centre_id: str
    current_wave: int
    search_radius_level: int
    cooldown_override: bool
    units_donated: int
    requester: str
    approved_by: str | None
    approved_at: datetime | None
    cancelled_by: str | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    created_at: datetime

    @classmethod
    def of(cls, request: BloodRequest) -> "RequestOut":
        return cls.model_validate(request.model_dump())


class RequestSummary(RequestOut):
    confirmed: int
    standby: int

    @classmethod
    def with_counts(cls, request: BloodRequest, stats: ReplyStats) -> "RequestSummary":
        return cls.model_validate(
            {**request.model_dump(), "confirmed": stats.confirmed, "standby": stats.standby}
        )


class RequestList(BaseModel):
    items: list[RequestSummary]


class CancelBody(StrictBody):
    reason: str | None = Field(default=None, max_length=300)


class ProposedDonor(BaseModel):
    donor_id: str
    display_name: str
    area_id: str | None
    score: float
    kind: Literal["exploit", "explore"]
    top_reasons: list[str]


class ProposedWave(BaseModel):
    request_id: str
    donors: list[ProposedDonor]
    expected_total: float


class BookingOut(BaseModel):
    booking_id: str
    donor_id: str
    display_name: str
    slot_time: datetime
    status: BookingStatus
    role: ContactRole


class BookingList(BaseModel):
    items: list[BookingOut]


class OutcomeBody(StrictBody):
    outcome: Literal["donated", "deferred", "no_show"]


class UnclearReply(BaseModel):
    request_id: str
    donor_id: str
    display_name: str
    reply_text: str | None
    interpretation: dict | None
    answered_at: datetime | None


class UnclearList(BaseModel):
    items: list[UnclearReply]


class ResolveBody(StrictBody):
    intent: Literal["yes", "no"]


class ResolveOut(BaseModel):
    request_id: str
    donor_id: str
    intent: str
    needs_staff_review: bool


class CentreOut(BaseModel):
    id: str
    name: str
    area_id: str
    slots: list[str]


class AreaOut(BaseModel):
    id: str
    name: str


class CentreList(BaseModel):
    items: list[CentreOut]


class AreaList(BaseModel):
    items: list[AreaOut]


class CampaignOut(BaseModel):
    rec_id: str
    week: str
    blood_type: BloodType
    area_id: str
    suggested_date: date
    suggested_time: str
    location: str | None
    donors_registered: int
    expected_donors: float
    rule_score: float
    method: RecommendationMethod
    factors: dict[str, dict[str, float]]
    reason: str
    status: RecommendationStatus
    actual_donations: int | None

    @classmethod
    def of(cls, rec: CampaignRecommendation) -> "CampaignOut":
        return cls.model_validate(rec.model_dump())


class CampaignList(BaseModel):
    items: list[CampaignOut]


class GenerateBody(StrictBody):
    week: str | None = Field(default=None, max_length=8)


class CampaignDecisionBody(StrictBody):
    decision: Literal["accept", "reject"]
    location: str | None = Field(default=None, max_length=120)


class CampaignResultBody(StrictBody):
    actual_donations: int = Field(ge=0, le=1000)


class ShowupVersion(BaseModel):
    version: str
    trained_at: str | None
    promoted: bool
    test_auc: float | None


class ShowupMetrics(BaseModel):
    current_version: str | None  # None: no model is good enough yet, the baseline ranks
    trained_at: str | None
    test_auc: float | None
    baseline_auc: float | None
    top10_model: float | None
    top10_baseline: float | None
    n_train: int | None
    n_test: int | None
    history: list[ShowupVersion]


class CampaignVersion(BaseModel):
    version: str
    trained_at: str | None
    promoted: bool
    mae: float | None


class CampaignMetrics(BaseModel):
    current_version: str | None  # None: no campaign model is trained yet
    trained_at: str | None
    mae: float | None
    m1_mae: float | None
    rule_top1_hit: float | None
    m1_top1_hit: float | None
    model_top1_hit: float | None
    n_train: int | None
    n_test: int | None
    history: list[CampaignVersion]


class ModelMetrics(BaseModel):
    showup: ShowupMetrics | None
    campaign: CampaignMetrics | None
    learned_buffer: dict[str, dict[str, float]]
    data_source: Literal["simulated"] = "simulated"


class Started(BaseModel):
    started: bool = True
