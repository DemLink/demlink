"""Campaign recommendations. Bank staff decide about every one of them."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import BankStaff, DepsParam
from app.api.schemas import (
    CampaignDecisionBody,
    CampaignList,
    CampaignOut,
    CampaignResultBody,
    GenerateBody,
)
from app.domain.enums import RecommendationStatus
from app.services import campaigns
from app.services.weeks import current_week, monday_of, shift_week

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("")
def list_campaigns(
    user: BankStaff,
    deps: DepsParam,
    week: Annotated[str | None, Query(max_length=8)] = None,
    status: RecommendationStatus | None = None,
) -> CampaignList:
    """Recommendations of one week, or of this week and the next."""
    this_week = current_week(deps.clock.now())
    weeks = [week] if week else [this_week, shift_week(this_week, 1)]
    items = []
    for wanted in weeks:
        monday_of(wanted)  # rejects text that is not a week
        found = deps.repos.recommendations.list(
            week=wanted, status=status.value if status else None
        )
        items += sorted(found, key=lambda r: (r.blood_type.value, -r.expected_donors, r.rec_id))
    return CampaignList(items=[CampaignOut.of(rec) for rec in items])


@router.post("/generate")
def generate(user: BankStaff, deps: DepsParam, body: GenerateBody | None = None) -> CampaignList:
    """Compute the recommendations again, for next week unless another week is given."""
    week = body.week if body and body.week else shift_week(current_week(deps.clock.now()), 1)
    return CampaignList(items=[CampaignOut.of(rec) for rec in campaigns.recommend(week, deps)])


@router.post("/{rec_id}/decision")
def decide(
    rec_id: str, body: CampaignDecisionBody, user: BankStaff, deps: DepsParam
) -> CampaignOut:
    accept = body.decision == "accept"
    return CampaignOut.of(campaigns.decide(rec_id, accept, body.location, user, deps))


@router.post("/{rec_id}/result")
def record_result(
    rec_id: str, body: CampaignResultBody, user: BankStaff, deps: DepsParam
) -> CampaignOut:
    return CampaignOut.of(campaigns.record_result(rec_id, body.actual_donations, deps))
