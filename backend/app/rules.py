"""Deterministic donor eligibility rules and confirmation target helpers.

Core safety rule: these checks always run before any ML ranking or LLM call.
No model or LLM output can override an eligibility failure.
"""

import logging
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from app.domain.enums import (
    ACTIVE_BOOKING_STATUSES,
    BloodType,
    LastDonationBand,
    RegistrationState,
    WeightBand,
)
from app.domain.errors import ConfigError
from app.domain.models import BloodRequest, Donor
from app.localtime import local_date
from app.ports.repositories import Repositories
from app.services.areas import AreaMap, load_area_map
from app.services.compatibility import accepted_donor_types

logger = logging.getLogger(__name__)

DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "eligibility_rules.yaml"
_REQUIRED_RULE_KEYS = (
    "min_age_years",
    "max_age_years",
    "min_interval_days",
    "contact_cooldown_days",
    "buffer_factor",
)


def load_rules_config(path: Path | None = None) -> dict[str, Any]:
    """Load and validate ``eligibility_rules.yaml``."""
    target = path or DEFAULT_RULES_PATH
    if not target.exists():
        raise ConfigError(f"Eligibility rules file not found: {target}")
    data = yaml.safe_load(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"Expected YAML mapping in {target}")
    for key in _REQUIRED_RULE_KEYS:
        if key not in data:
            raise ConfigError(f"Missing required key {key!r} in {target}")
    return data


def age_on(dob: date, today: date) -> int:
    """Calculate whole-year age on ``today`` (handles leap-day birthdays safely)."""
    had_birthday = (today.month, today.day) >= (dob.month, dob.day)
    return today.year - dob.year - (0 if had_birthday else 1)


def confirm_target(units_needed: int, buffer_factor: float) -> int:
    """Compute ``ceil(units_needed * buffer_factor)`` with float-precision guard."""
    if units_needed < 1:
        raise ValueError("units_needed must be >= 1")
    if buffer_factor <= 0:
        raise ValueError("buffer_factor must be > 0")
    return math.ceil((units_needed * buffer_factor) - 1e-9)


def buffer_factor_for(
    urgency: str,
    centre_id: str,
    learned: float | None = None,
    rules_cfg: dict[str, Any] | None = None,
) -> float:
    """Return learned buffer if provided and valid, else YAML default for urgency."""
    del centre_id  # Reserved for per-centre learned lookup in S15.
    if learned is not None and 1.2 <= learned <= 2.5:
        return float(learned)
    cfg = rules_cfg or load_rules_config()
    factors = cfg["buffer_factor"]
    if urgency not in factors:
        raise ConfigError(f"Unknown urgency for buffer_factor: {urgency!r}")
    return float(factors[urgency])


def _allowed_types(req: BloodRequest) -> set[str]:
    """Types set on the request, or the default policy when none are set."""
    if req.accepted_donor_types:
        return {blood_type.value for blood_type in req.accepted_donor_types}
    return set(accepted_donor_types(req.blood_type))


def _self_reported_interval_ok(donor: Donor, now: datetime, min_interval_days: int) -> bool:
    """Check the donor's own answer about their last donation.

    Missing information fails: a donor whose last donation is unclear must not
    be invited until the answer is known.
    """
    if donor.last_donation_band is None:
        return False
    if donor.last_donation_band != LastDonationBand.UNDER_3_MONTHS:
        return True
    if donor.last_donation_band_at is None:
        return False
    return now >= donor.last_donation_band_at + timedelta(days=min_interval_days)


def _donor_problem(
    donor: Donor, allowed_types: set[str], now: datetime, cfg: dict[str, Any]
) -> str | None:
    """Rules 1 to 8, which depend only on the donor. ``None`` means no problem."""
    today = local_date(now)

    # 1. Registration complete (missing date_of_birth is treated as incomplete).
    if donor.registration_state != RegistrationState.DONE:
        return "not_registered"
    if donor.date_of_birth is None:
        logger.error("Donor %s is registered without a date of birth", donor.donor_id)
        return "not_registered"

    # 2. Active consent.
    if not donor.opted_in:
        return "not_opted_in"

    # 3. Reachable via Telegram.
    if not donor.reachable:
        return "unreachable"

    # 4. Accepted blood type ('unknown' never passes).
    if (
        donor.blood_type is None
        or donor.blood_type == BloodType.UNKNOWN
        or donor.blood_type.value not in allowed_types
    ):
        return "blood_type"

    # 5. Age bounds (inclusive).
    donor_age = age_on(donor.date_of_birth, today)
    if donor_age < cfg["min_age_years"] or donor_age > cfg["max_age_years"]:
        return "age"

    # 6. Weight band (OQ-05: 45_or_more means >= 45 kg).
    if donor.weight_band != WeightBand.AT_LEAST_45:
        return "weight"

    # 7. Recorded donation interval.
    min_interval = int(cfg["min_interval_days"])
    if donor.last_donation_date is not None:
        if (today - donor.last_donation_date).days < min_interval:
            return "interval"
    # 8. Self-reported donation band, which ages over time (DI-07).
    elif not _self_reported_interval_ok(donor, now, min_interval):
        return "interval_self_reported"
    return None


def can_donate(
    donor: Donor, blood_types: set[str], now: datetime, rules_cfg: dict[str, Any]
) -> bool:
    """True when the donor passes every rule that does not depend on a request."""
    return _donor_problem(donor, blood_types, now, rules_cfg) is None


def is_potential_donor(
    donor: Donor,
    req: BloodRequest,
    now: datetime,
    contacted_for_request: set[str],
    active_booking_donor_ids: set[str],
    allowed_area_ids: set[str],
    rules_cfg: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Evaluate all 12 hard eligibility rules in the order of ``06-ai-ml.md`` §4.2.

    Returns ``(True, "ok")`` if all rules pass, otherwise ``(False, reason_code)``
    for the first failing rule.
    """
    cfg = rules_cfg or load_rules_config()
    reason = _donor_problem(donor, _allowed_types(req), now, cfg)  # rules 1 to 8
    if reason:
        return False, reason

    # 9. Contact cooldown (OQ-17: disabled by default; staff override per request).
    if not req.cooldown_override and donor.last_contacted_at is not None:
        cooldown_days = int(cfg["contact_cooldown_days"])
        if (now - donor.last_contacted_at) < timedelta(days=cooldown_days):
            return False, "cooldown"

    # 10. Not already contacted for this request.
    if donor.donor_id in contacted_for_request:
        return False, "already_contacted"

    # 11. No active booking for another request.
    if donor.donor_id in active_booking_donor_ids:
        return False, "active_booking"

    # 12. Within the allowed search radius.
    if donor.area_id is None or donor.area_id not in allowed_area_ids:
        return False, "area"

    return True, "ok"


@dataclass(frozen=True)
class EligibilityContext:
    """Stored facts the rules need about one request."""

    contacted_for_request: set[str]
    active_booking_donor_ids: set[str]
    allowed_area_ids: set[str]

    @classmethod
    def build(cls, repos: Repositories, req: BloodRequest, areas: AreaMap) -> "EligibilityContext":
        radius_km = areas.radius_for_level(req.search_radius_level)
        return cls(
            contacted_for_request={c.donor_id for c in repos.contacts.for_request(req.request_id)},
            active_booking_donor_ids={
                booking.donor_id
                for booking in repos.bookings.all()
                if booking.status in ACTIVE_BOOKING_STATUSES
                and booking.request_id != req.request_id
            },
            allowed_area_ids=areas.areas_within(req.centre_id, radius_km),
        )

    def evaluate(
        self, donor: Donor, req: BloodRequest, now: datetime, rules_cfg: dict[str, Any]
    ) -> tuple[bool, str]:
        """Apply ``is_potential_donor`` with these facts."""
        return is_potential_donor(
            donor=donor,
            req=req,
            now=now,
            contacted_for_request=self.contacted_for_request,
            active_booking_donor_ids=self.active_booking_donor_ids,
            allowed_area_ids=self.allowed_area_ids,
            rules_cfg=rules_cfg,
        )


def find_potential_donors(
    repos: Repositories,
    req: BloodRequest,
    now: datetime,
    area_map: AreaMap | None = None,
    rules_cfg: dict[str, Any] | None = None,
) -> list[Donor]:
    """Return every donor who passes all eligibility rules for ``req`` right now."""
    cfg = rules_cfg or load_rules_config()
    areas = area_map or load_area_map()
    checks = EligibilityContext.build(repos, req, areas)
    return [
        donor
        for donor in repos.donors.list_opted_in(_allowed_types(req))
        if checks.evaluate(donor, req, now, cfg)[0]
    ]
