"""Simulated history of donation campaigns (docs/06-ai-ml.md section 3.4).

Campaigns run on top of the seeded donors and requests. Features are computed
for the week of the campaign from what was known then. The hidden traits only
decide who comes.
"""

import csv
import math
import random
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

from app.campaign_config import Slot
from app.deps import Deps
from app.domain.enums import FINAL_BOOKING_STATUSES, BloodType, BookingStatus
from app.domain.errors import ConfigError, ValidationFailed
from app.domain.models import Campaign, Donor
from app.localtime import LOCAL_TZ, local_date, to_utc
from app.ml.features import build_histories
from app.ml.predict import is_valid_model
from app.services.campaign_features import CampaignContext
from app.services.weeks import current_week, monday_of, week_of
from simulator.config import SimConfig, load_sim_config
from simulator.donors import HiddenTraits, load_hidden_traits
from simulator.simulate import TRAITS_NAME, data_dir

CAMPAIGNS_CSV_NAME = "campaigns.csv"
SIMULATED_SOURCE = "simulated"
WEEKS = 52
_MIN_AREAS = 3  # a week with fewer possible areas gives no useful comparison


@dataclass(frozen=True)
class CampaignSeedSummary:
    campaigns: int
    donations: int
    csv_path: Path


def seed_campaigns(deps: Deps, n_campaigns: int, seed: int) -> CampaignSeedSummary:
    """Create campaigns for the last 52 complete weeks and store them."""
    folder = data_dir(deps)
    traits = load_hidden_traits(folder / TRAITS_NAME)
    donors = [d for d in deps.repos.donors.list_all() if d.donor_id in traits]
    if not donors:
        raise ConfigError("There are no simulated donors. Run the seed command first")
    if not is_valid_model(deps.model_store.load("showup")):
        # The show-up sum is a feature, and the baseline score would distort it.
        raise ConfigError("There is no show-up model yet. Run train-showup first")
    if any(c.source == SIMULATED_SOURCE for c in deps.repos.campaigns.all()):
        raise ValidationFailed("The database already has simulated campaigns. Run reset-db first")

    campaigns = simulate_campaigns(deps, donors, traits, n_campaigns, seed)
    for campaign in campaigns:
        deps.repos.campaigns.add(campaign)
    path = folder / CAMPAIGNS_CSV_NAME
    write_campaigns_csv(campaigns, path)
    return CampaignSeedSummary(len(campaigns), sum(c.donations for c in campaigns), path)


def simulate_campaigns(
    deps: Deps, donors: list[Donor], traits: dict[str, HiddenTraits], n_campaigns: int, seed: int
) -> list[Campaign]:
    """Same donors, history and seed give the same campaigns."""
    rng = random.Random(seed)
    cfg = load_sim_config()
    past = _PastView(deps, donors)
    first_monday = monday_of(current_week(deps.clock.now())) - timedelta(weeks=WEEKS)
    campaigns: list[Campaign] = []
    for number in range(WEEKS):
        monday = first_monday + timedelta(weeks=number)
        count = n_campaigns * (number + 1) // WEEKS - n_campaigns * number // WEEKS
        ctx = past.context(monday, campaigns)
        types = _types_of_the_week(rng, cfg, ctx)
        for area_id, day, slot in _plan_week(rng, ctx, types, monday, count):
            features = ctx.snapshot(area_id, types, day, slot == "morning")
            donations = _turnout(rng, cfg, ctx, traits, area_id, types, day, slot)
            campaign = Campaign(
                campaign_id=f"cmp-sim{len(campaigns) + 1:04d}",
                area_id=area_id,
                date=day,
                slot=slot,
                target_blood_types=types,
                features=features,
                donations=donations,
                source=SIMULATED_SOURCE,
            )
            campaigns.append(campaign)
            ctx.past.append(campaign)
    return campaigns


class _PastView:
    """Donor records and histories as they were at an earlier date."""

    def __init__(self, deps: Deps, donors: list[Donor]) -> None:
        self._deps = deps
        self._donors = donors
        self._contacts = sorted(deps.repos.contacts.all_finished(), key=lambda c: c.sent_at)
        self._sent = [c.sent_at for c in self._contacts]
        self._bookings = [
            b for b in deps.repos.bookings.all() if b.status in FINAL_BOOKING_STATUSES
        ]

    def context(self, monday: date, campaigns: list[Campaign]) -> CampaignContext:
        now = to_utc(datetime.combine(monday, time(0), LOCAL_TZ))
        contacts = self._contacts[: bisect_right(self._sent, now)]
        bookings = [b for b in self._bookings if b.slot_time < now]
        prior = self._deps.recruitment.prior_yes_rate
        return CampaignContext(
            now=now,
            areas=self._deps.areas,
            cfg=self._deps.campaign_rules,
            rules_cfg=self._deps.rules_cfg,
            prior_yes_rate=prior,
            model=self._deps.model_store.load("showup"),
            donors=self._donors_at(now, contacts),
            histories=build_histories(contacts, bookings, prior),
            past=list(campaigns),
        )

    def _donors_at(self, now: datetime, contacts: list) -> list[Donor]:
        """Undo every contact and donation that happened after ``now``."""
        last_contact = {c.donor_id: c.sent_at for c in contacts}
        donated: dict[str, list[datetime]] = defaultdict(list)
        for booking in self._bookings:
            if booking.status == BookingStatus.DONATED:
                donated[booking.donor_id].append(booking.slot_time)
        result = []
        for donor in self._donors:
            before = [t for t in donated[donor.donor_id] if t < now]
            later = len(donated[donor.donor_id]) - len(before)
            result.append(
                donor.model_copy(
                    update={
                        "last_contacted_at": last_contact.get(donor.donor_id),
                        "last_donation_date": local_date(max(before)) if before else None,
                        "past_donations": donor.past_donations - later,
                    }
                )
            )
        return result


def _types_of_the_week(rng: random.Random, cfg: SimConfig, ctx: CampaignContext) -> list[str]:
    """The one or two blood types that are short this week.

    All campaigns of a week look for the same types, so their turnout can be
    compared. Only types with several possible areas are drawn, as in real use.
    """
    shares = {
        t.value: share
        for t, share in cfg.blood_type_shares.items()
        if t != BloodType.UNKNOWN and len(ctx.candidate_areas([t.value])) >= _MIN_AREAS
    }
    if not shares:
        raise ValidationFailed("Too few donors for campaigns. Seed at least 500 donors")
    count = 2 if len(shares) > 1 and rng.random() < cfg.campaign_two_types_share else 1
    chosen: list[str] = []
    for _ in range(count):
        left = [t for t in shares if t not in chosen]
        chosen.append(rng.choices(left, weights=[shares[t] for t in left])[0])
    return sorted(chosen)


def _plan_week(
    rng: random.Random, ctx: CampaignContext, types: list[str], monday: date, count: int
) -> list[tuple[str, date, Slot]]:
    """Random areas (larger ones more often), days and slots, in time order."""
    weights = {a: len(ctx.eligible(a, types)) for a in ctx.candidate_areas(types)}
    plans: list[tuple[str, date, Slot]] = []
    left: list[str] = []
    for _ in range(count):
        left = left or list(weights)  # an area repeats only when all were used
        area_id = rng.choices(left, weights=[weights[a] for a in left])[0]
        left.remove(area_id)
        day = monday + timedelta(days=rng.randrange(7))
        plans.append((area_id, day, rng.choice(("morning", "afternoon"))))
    return sorted(plans, key=lambda plan: (plan[1], plan[2] == "afternoon", plan[0]))


def _turnout(
    rng: random.Random,
    cfg: SimConfig,
    ctx: CampaignContext,
    traits: dict[str, HiddenTraits],
    area_id: str,
    types: list[str],
    day: date,
    slot: Slot,
) -> int:
    """Count the donors who come and are accepted by the medical staff."""
    earlier = [c.date for c in ctx.past if c.area_id == area_id]
    common = cfg.campaign_awareness
    if earlier:
        days = (day - max(earlier)).days
        recent = math.exp(-days / cfg.campaign_fatigue_days)
        common *= 1 - cfg.campaign_fatigue_strength * recent
    if day.weekday() >= 5:
        common *= cfg.campaign_weekend_effect
    donations = 0
    for donor in ctx.eligible(area_id, types):
        hidden = traits[donor.donor_id]
        probability = common * hidden.reliability
        probability *= cfg.habit_effect if donor.past_donations > 0 else cfg.no_habit_effect
        if hidden.prefers_morning != (slot == "morning"):
            probability *= cfg.slot_mismatch_effect
        came = rng.random() < min(probability, cfg.campaign_max_prob)
        donations += came and rng.random() >= cfg.deferral_prob
    return donations


def write_campaigns_csv(campaigns: list[Campaign], path: Path) -> None:
    """One row per campaign, with its features and its result."""
    if not campaigns:
        return
    names = list(campaigns[0].features)
    header = ["campaign_id", "week", "date", "slot", "area_id", "blood_types", *names, "donations"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for c in campaigns:
            types = "|".join(b.value for b in c.target_blood_types)
            values = [c.features[name] for name in names]
            writer.writerow(
                [c.campaign_id, week_of(c.date), c.date, c.slot, c.area_id, types]
                + [*values, c.donations]
            )
