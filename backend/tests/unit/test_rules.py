"""Unit tests for deterministic eligibility rules, boundaries, and buffer helpers."""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.domain.enums import (
    BloodType,
    LastDonationBand,
    RegistrationState,
    Urgency,
    WeightBand,
)
from app.domain.models import BloodRequest, Donor
from app.rules import (
    age_on,
    buffer_factor_for,
    confirm_target,
    is_potential_donor,
    load_rules_config,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
NOW = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)


def _req(
    blood_type: BloodType = BloodType.A_NEG,
    cooldown_override: bool = False,
) -> BloodRequest:
    return BloodRequest(
        request_id="r-test",
        requester="alice",
        centre_id="bole_centre",
        blood_type=blood_type,
        units_needed=4,
        urgency=Urgency.URGENT,
        buffer_factor=2.0,
        confirm_target=8,
        deadline=NOW + timedelta(hours=12),
        cooldown_override=cooldown_override,
    )


def _eligible_donor(**overrides) -> Donor:
    base = {
        "donor_id": "d-ok",
        "telegram_chat_id": 100,
        "opted_in": True,
        "blood_type": BloodType.A_NEG,
        "date_of_birth": date(1996, 12, 23),
        "weight_band": WeightBand.AT_LEAST_45,
        "last_donation_band": LastDonationBand.OVER_6_MONTHS,
        "area_id": "bole",
        "registration_state": RegistrationState.DONE,
        "reachable": True,
    }
    base.update(overrides)
    return Donor(**base)


@pytest.mark.parametrize(
    "fixture",
    json.loads((FIXTURES / "donors_small.json").read_text(encoding="utf-8")),
)
def test_donors_small_fixture(fixture: dict) -> None:
    expected = fixture.pop("expected")
    donor = Donor(**fixture)
    ok, reason = is_potential_donor(
        donor=donor,
        req=_req(BloodType.A_NEG),
        now=NOW,
        contacted_for_request=set(),
        active_booking_donor_ids=set(),
        allowed_area_ids={"bole", "yeka"},
    )
    assert reason == expected
    assert ok is (expected == "ok")


def test_age_boundaries_and_leap_day() -> None:
    req = _req()
    for dob, expected in (
        (date(2008, 12, 23), "ok"),     # exactly 18
        (date(2008, 12, 24), "age"),    # 17
        (date(1961, 12, 23), "ok"),     # exactly 65
        (date(1960, 12, 23), "age"),    # 66
    ):
        _, reason = is_potential_donor(_eligible_donor(date_of_birth=dob), req, NOW, set(), set(), {"bole"})
        assert reason == expected

    assert age_on(date(2000, 2, 29), date(2026, 2, 28)) == 25
    assert age_on(date(2000, 2, 29), date(2026, 3, 1)) == 26


def test_interval_cooldown_and_override_boundaries() -> None:
    req = _req()
    _, r90 = is_potential_donor(
        _eligible_donor(last_donation_date=NOW.date() - timedelta(days=90)),
        req, NOW, set(), set(), {"bole"},
    )
    _, r89 = is_potential_donor(
        _eligible_donor(last_donation_date=NOW.date() - timedelta(days=89)),
        req, NOW, set(), set(), {"bole"},
    )
    assert r90 == "ok"
    assert r89 == "interval"

    _, c7 = is_potential_donor(
        _eligible_donor(last_contacted_at=NOW - timedelta(days=7)),
        req, NOW, set(), set(), {"bole"},
    )
    _, c6 = is_potential_donor(
        _eligible_donor(last_contacted_at=NOW - timedelta(days=6)),
        req, NOW, set(), set(), {"bole"},
    )
    assert c7 == "ok"
    assert c6 == "cooldown"

    # OQ-17: staff per-request cooldown override bypasses cooldown only
    _, overridden = is_potential_donor(
        _eligible_donor(last_contacted_at=NOW - timedelta(days=2)),
        _req(cooldown_override=True), NOW, set(), set(), {"bole"},
    )
    assert overridden == "ok"


def test_self_reported_band_ages_and_extra_rules() -> None:
    req = _req()
    old_band = _eligible_donor(
        last_donation_band=LastDonationBand.UNDER_3_MONTHS,
        last_donation_band_at=NOW - timedelta(days=100),
    )
    assert is_potential_donor(old_band, req, NOW, set(), set(), {"bole"}) == (True, "ok")

    fresh_band = _eligible_donor(
        last_donation_band=LastDonationBand.UNDER_3_MONTHS,
        last_donation_band_at=NOW - timedelta(days=10),
    )
    assert is_potential_donor(fresh_band, req, NOW, set(), set(), {"bole"}) == (False, "interval_self_reported")

    assert is_potential_donor(_eligible_donor(), req, NOW, {"d-ok"}, set(), {"bole"}) == (False, "already_contacted")
    assert is_potential_donor(_eligible_donor(), req, NOW, set(), {"d-ok"}, {"bole"}) == (False, "active_booking")
    assert is_potential_donor(_eligible_donor(blood_type=BloodType.UNKNOWN), req, NOW, set(), set(), {"bole"}) == (
        False, "blood_type"
    )


def test_confirm_target_and_buffer_factor() -> None:
    assert confirm_target(4, 2.0) == 8
    assert confirm_target(4, 1.5) == 6
    assert confirm_target(1, 1.5) == 2
    assert confirm_target(3, 1.5) == 5
    assert buffer_factor_for("normal", "bole_centre") == 1.5
    assert buffer_factor_for("urgent", "bole_centre") == 2.0
    assert buffer_factor_for("normal", "bole_centre", learned=1.8) == 1.8


def test_rules_respect_yaml_override(tmp_path: Path) -> None:
    custom = tmp_path / "rules.yaml"
    custom.write_text(
        "min_age_years: 21\nmax_age_years: 60\nmin_interval_days: 90\n"
        "contact_cooldown_days: 7\nbuffer_factor: {normal: 1.5, urgent: 2.0}\n",
        encoding="utf-8",
    )
    cfg = load_rules_config(custom)
    donor_20 = _eligible_donor(date_of_birth=date(2006, 12, 23))
    assert is_potential_donor(donor_20, _req(), NOW, set(), set(), {"bole"}, rules_cfg=cfg) == (False, "age")
