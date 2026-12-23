"""Deterministic donor eligibility rules and confirmation target helpers.

Core safety rule: these checks always run before any ML ranking or LLM call.
No model or LLM output can override an eligibility failure.
"""

import logging
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from app.domain.enums import (
    BloodType,
    BookingStatus,
    LastDonationBand,
    RegistrationState,
    WeightBand,
)
from app.domain.errors import ConfigError
from app.domain.models import BloodRequest, Donor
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
_ACTIVE_BOOKING_STATUSES = {BookingStatus.BOOKED, BookingStatus.RECONFIRMED}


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
    today = now.date()

    # 1. Registration complete (missing date_of_birth is treated as incomplete).
    if donor.registration_state != RegistrationState.DONE or donor.date_of_birth is None:
        return False, "not_registered"

    # 2. Active consent.
    if not donor.opted_in:
        return False, "not_opted_in"

    # 3. Reachable via Telegram.
    if not donor.reachable:
        return False, "unreachable"

    # 4. Compatible blood type ('unknown' never passes).
    allowed_types = (
        {bt.value for bt in req.accepted_donor_types}
        if req.accepted_donor_types
        else set(accepted_donor_types(req.blood_type))
    )
    if (
        donor.blood_type is None
        or donor.blood_type == BloodType.UNKNOWN
        or donor.blood_type.value not in allowed_types
    ):
        return False, "blood_type"

    # 5. Age bounds (inclusive).
    donor_age = age_on(donor.date_of_birth, today)
    if donor_age < cfg["min_age_years"] or donor_age > cfg["max_age_years"]:
        return False, "age"

    # 6. Weight band (OQ-05: 45_or_more means >= 45 kg).
    if donor.weight_band != WeightBand.AT_LEAST_45:
        return False, "weight"

    # 7. Recorded donation interval.
    min_interval = int(cfg["min_interval_days"])
    if donor.last_donation_date is not None:
        if (today - donor.last_donation_date).days < min_interval:
            return False, "interval"
    # 8. Self-reported donation band ages over time (DI-07).
    elif (
        donor.last_donation_band == LastDonationBand.UNDER_3_MONTHS
        and donor.last_donation_band_at is not None
        and now < donor.last_donation_band_at + timedelta(days=min_interval)
    ):
        return False, "interval_self_reported"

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

    # 12. Within allowed search radius / area set.
    if donor.area_id is None or donor.area_id not in allowed_area_ids:
        if donor.area_id is not None:
            logger.warning(
                "Donor %s excluded for area %s on request %s",
                donor.donor_id,
                donor.area_id,
                req.request_id,
            )
        return False, "area"

    return True, "ok"


def find_potential_donors(
    repos: Any,
    req: BloodRequest,
    now: datetime,
    area_map: AreaMap | None = None,
    rules_cfg: dict[str, Any] | None = None,
) -> list[Donor]:
    """Return all opted-in donors passing every eligibility rule for ``req``."""
    cfg = rules_cfg or load_rules_config()
    areas = area_map or load_area_map()
    allowed_types = (
        {bt.value for bt in req.accepted_donor_types}
        if req.accepted_donor_types
        else set(accepted_donor_types(req.blood_type))
    )
    radius_km = areas.radius_for_level(req.search_radius_level)
    allowed_areas = areas.areas_within(req.centre_id, radius_km)

    contacted = {c.donor_id for c in repos.contacts.for_request(req.request_id)}
    active_bookings = {
        b.donor_id
        for b in repos.bookings.all()
        if b.status in _ACTIVE_BOOKING_STATUSES and b.request_id != req.request_id
    }
    candidates = repos.donors.list_opted_in(allowed_types)

    eligible: list[Donor] = []
    for donor in candidates:
        ok, _reason = is_potential_donor(
            donor=donor,
            req=req,
            now=now,
            contacted_for_request=contacted,
            active_booking_donor_ids=active_bookings,
            allowed_area_ids=allowed_areas,
            rules_cfg=cfg,
        )
        if ok:
            eligible.append(donor)
    return eligible
