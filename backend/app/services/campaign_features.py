"""Facts about an area that are known before a campaign takes place.

The simulator, the training data and live recommendations all use this
module, so the model always sees features computed in the same way.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from app.campaign_config import CampaignRulesConfig
from app.domain.enums import BloodType, Urgency
from app.domain.models import BloodRequest, Campaign, Donor
from app.ml.campaign_model import MAX_DAYS_SINCE_CAMPAIGN, time_features
from app.ml.features import DonorHistory, showup_features
from app.ml.predict import show_up_score
from app.rules import can_donate
from app.services.areas import AreaMap, CentreInfo


def mean(values: Iterable[float]) -> float | None:
    numbers = list(values)
    return sum(numbers) / len(numbers) if numbers else None


def turnout_rate(campaign: Campaign) -> float | None:
    """Donations per eligible donor, or ``None`` when that number is unknown."""
    eligible = campaign.features.get("eligible_donors_type")
    return campaign.donations / eligible if eligible else None


@dataclass
class CampaignContext:
    """State of donors and past campaigns at one moment."""

    now: datetime
    areas: AreaMap
    cfg: CampaignRulesConfig
    rules_cfg: dict[str, Any]
    prior_yes_rate: float
    model: dict | None  # show-up model, for M1
    donors: list[Donor]
    histories: Mapping[str, DonorHistory]
    past: list[Campaign] = field(default_factory=list)  # held before ``now``, oldest first

    def __post_init__(self) -> None:
        self._by_area: dict[str, list[Donor]] = defaultdict(list)
        every_type = {b.value for b in BloodType if b != BloodType.UNKNOWN}
        for donor in self.donors:
            if can_donate(donor, every_type, self.now, self.rules_cfg):
                self._by_area[donor.area_id].append(donor)

    def eligible(self, area_id: str, blood_types: Iterable[str]) -> list[Donor]:
        """Donors in the area who may donate now. The contact cooldown does not matter here."""
        wanted = set(blood_types)
        return [d for d in self._by_area.get(area_id, []) if d.blood_type.value in wanted]

    def candidate_areas(self, blood_types: Iterable[str]) -> list[str]:
        """Areas with enough eligible donors to make a campaign worthwhile."""
        wanted = set(blood_types)
        return [
            area_id
            for area_id in sorted(self.areas.areas)
            if len(self.eligible(area_id, wanted)) >= self.cfg.min_donors_for_campaign
        ]

    def snapshot(
        self, area_id: str, blood_types: Iterable[str], day: date, is_morning: bool
    ) -> dict[str, float]:
        """All features of one possible campaign."""
        donors = self.eligible(area_id, blood_types)
        here = [c for c in self.past if c.area_id == area_id and c.date < day]
        elsewhere = [c for c in self.past if c.date < day]
        since = (day - max(c.date for c in here)).days if here else MAX_DAYS_SINCE_CAMPAIGN
        return {
            "eligible_donors_type": float(len(donors)),
            "eligible_donors_all": float(len(self._by_area.get(area_id, []))),
            "m1_expected": round(self.m1_expected(area_id, donors, is_morning), 4),
            "past_turnout_mean": round(_past_mean(here, elsewhere, lambda c: c.donations), 4),
            "days_since_last_campaign": min(float(since), MAX_DAYS_SINCE_CAMPAIGN),
            **time_features(day, is_morning),
            "past_turnout_rate": round(_past_mean(here, elsewhere, turnout_rate), 4),
            "engagement": round(mean(self._yes_rate(d) for d in donors) or 0.0, 4),
            "availability": round(mean(self._is_rested(d) for d in donors) or 0.0, 4),
        }

    def m1_expected(self, area_id: str, donors: list[Donor], is_morning: bool) -> float:
        """Method M1: the sum of the donors' show-up scores.

        The campaign comes to the donors, so the distance is 0, and it is not
        an urgent request.
        """
        request = self._campaign_as_request(area_id, is_morning)
        areas = AreaMap(self.areas.areas, {"campaign": CentreInfo("campaign", "", area_id, ())}, [])
        total = 0.0
        for donor in donors:
            history = self.histories.get(donor.donor_id) or DonorHistory(
                prior_yes_rate=self.prior_yes_rate
            )
            features = showup_features(donor, request, self.now, history, areas)
            total += show_up_score(features, self.model)[0]
        return total

    def _campaign_as_request(self, area_id: str, is_morning: bool) -> BloodRequest:
        """The show-up features need a request, so describe the campaign as one."""
        noon_utc = self.now.replace(hour=6 if is_morning else 11, minute=0)  # 09:00 or 14:00
        return BloodRequest.model_construct(
            centre_id="campaign", urgency=Urgency.NORMAL, deadline=noon_utc
        )

    def _yes_rate(self, donor: Donor) -> float:
        history = self.histories.get(donor.donor_id)
        return history.yes_rate if history else self.prior_yes_rate

    def _is_rested(self, donor: Donor) -> float:
        window = timedelta(days=self.cfg.availability_window_days)
        last = donor.last_contacted_at
        return float(last is None or self.now - last >= window)


def _past_mean(here: list[Campaign], everywhere: list[Campaign], value) -> float:
    """Mean over the area's campaigns, else over the whole city, else 0."""
    for campaigns in (here, everywhere):
        found = mean(v for c in campaigns if (v := value(c)) is not None)
        if found is not None:
            return found
    return 0.0
