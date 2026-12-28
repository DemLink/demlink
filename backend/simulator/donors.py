"""Creation of simulated donors and their hidden traits."""

import json
import random
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from app.domain.enums import Gender, Language, LastDonationBand, RegistrationState, WeightBand
from app.domain.models import Donor
from app.localtime import local_date
from simulator.config import SimConfig

# Simulated chat ids sit far above real ones in use, but keep the tg-<chat_id>
# form, so simulated donors work with the same bot code as real donors.
SIM_CHAT_ID_BASE = 900_000_000_000


@dataclass(frozen=True)
class HiddenTraits:
    """What really drives a simulated donor. Kept away from records and features."""

    reliability: float
    prefers_morning: bool


def is_simulated(donor: Donor) -> bool:
    return donor.telegram_chat_id > SIM_CHAT_ID_BASE


def make_donor(
    index: int, rng: random.Random, cfg: SimConfig, area_ids: list[str], registered_at: datetime
) -> tuple[Donor, HiddenTraits]:
    """Create one registered donor who agreed to be contacted."""
    chat_id = SIM_CHAT_ID_BASE + index
    blood_types = list(cfg.blood_type_shares)
    past_donations = rng.choice(cfg.past_donations_choices)
    donor = Donor(
        donor_id=f"tg-{chat_id}",
        telegram_chat_id=chat_id,
        opted_in=True,
        consent_at=registered_at,
        full_name=f"Donor-{index:04d} Simulated",
        gender=rng.choice(list(Gender)),
        blood_type=rng.choices(blood_types, weights=list(cfg.blood_type_shares.values()))[0],
        date_of_birth=_birth_date(rng, cfg, local_date(registered_at)),
        weight_band=WeightBand.AT_LEAST_45,
        last_donation_band=_last_donation_band(rng, past_donations),
        last_donation_band_at=registered_at,
        past_donations=past_donations,
        area_id=rng.choices(area_ids, weights=[cfg.area_weights.get(a, 1.0) for a in area_ids])[0],
        phone=f"+2519000{index:05d}",
        language=rng.choice(list(Language)),
        registration_state=RegistrationState.DONE,
        created_at=registered_at,
        updated_at=registered_at,
    )
    traits = HiddenTraits(
        reliability=rng.betavariate(cfg.reliability_alpha, cfg.reliability_beta),
        prefers_morning=rng.random() < cfg.prefers_morning_prob,
    )
    return donor, traits


def _birth_date(rng: random.Random, cfg: SimConfig, today: date) -> date:
    """A birth date that gives an age inside the configured range today."""
    youngest = today.replace(year=today.year - cfg.age_min, day=min(today.day, 28))
    span_days = int((cfg.age_max - cfg.age_min) * 365.25)
    return youngest - timedelta(days=rng.randint(1, span_days))


def _last_donation_band(rng: random.Random, past_donations: int) -> LastDonationBand:
    if past_donations == 0:
        return LastDonationBand.NEVER
    return rng.choices(
        [
            LastDonationBand.UNDER_3_MONTHS,
            LastDonationBand.THREE_TO_SIX_MONTHS,
            LastDonationBand.OVER_6_MONTHS,
        ],
        weights=[1, 3, 6],
    )[0]


def save_hidden_traits(traits: dict[str, HiddenTraits], path: Path) -> None:
    """Store the traits in their own file, never in the application database."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {donor_id: asdict(trait) for donor_id, trait in sorted(traits.items())}
    path.write_text(json.dumps(payload, indent=1), encoding="utf-8")


def load_hidden_traits(path: Path) -> dict[str, HiddenTraits]:
    """Read the traits file. An absent file means no simulated donors."""
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {donor_id: HiddenTraits(**values) for donor_id, values in payload.items()}
