"""Demand forecast and expected shortage."""

from datetime import timedelta

import pytest

from app.domain.enums import BloodType, BookingStatus
from app.domain.errors import ValidationFailed
from app.domain.models import Booking
from app.services.forecasting import (
    expected_shortage,
    forecast_units,
    forecast_week,
    update_forecasts,
)
from app.services.weeks import current_week, monday_of, shift_week, week_of
from tests.helpers import add_donor, add_request


def test_formula() -> None:
    assert forecast_units([10, 12, 8, 10]) == 10
    assert forecast_units([10, 10, 10, 10], last_year=20) == pytest.approx(13)


def test_weeks(clock) -> None:
    assert current_week(clock.now()) == "2026-W52"
    assert shift_week("2026-W53", 1) == "2027-W01"
    assert week_of(monday_of("2027-W02")) == "2027-W02"
    for text in ("2027-W54", "soon", "2027-02"):
        with pytest.raises(ValidationFailed):
            monday_of(text)


def _request(deps, clock, number: int, units: int, weeks_ago: int, **extra) -> None:
    created = clock.now() - timedelta(weeks=weeks_ago)
    values = {"units_needed": units, "confirm_target": units, "created_at": created, **extra}
    add_request(deps, request_id=f"r-{number}", **values)


def _units(forecasts, blood_type="O-") -> float:
    return next(f.predicted_units for f in forecasts if f.blood_type.value == blood_type)


def test_forecast_uses_the_last_four_complete_weeks(deps, clock) -> None:
    for number, (units, weeks_ago) in enumerate([(20, 0), (4, 1), (6, 1), (2, 2), (4, 4), (9, 5)]):
        _request(deps, clock, number, units, weeks_ago)
    _request(deps, clock, 99, 8, 1, blood_type=BloodType.A_POS)
    forecasts = forecast_week("2026-W53", deps)
    assert len(forecasts) == 8 * len(deps.centres)
    assert _units(forecasts) == 4.0
    assert _units(forecasts, "A+") == 2.0
    assert _units(forecasts, "B+") == 0


def test_forecast_mixes_in_last_year(deps, clock) -> None:
    for number, weeks_ago in enumerate((1, 2, 3, 4)):
        _request(deps, clock, number, 10, weeks_ago)
    _request(deps, clock, 9, 20, 51)  # 52 weeks before next week
    assert _units(forecast_week("2026-W53", deps)) == pytest.approx(13)


def test_past_weeks_get_their_real_demand(deps, clock) -> None:
    _request(deps, clock, 1, 8, 1)
    update_forecasts("2026-W53", deps)
    clock.advance(minutes=60 * 24 * 7)  # now in week 53
    _request(deps, clock, 2, 5, 0)
    update_forecasts("2027-W01", deps)
    rows = {(f.week, f.blood_type.value): f for f in deps.repos.forecasts.list()}
    assert rows["2026-W53", "O-"].actual_units is None
    clock.advance(minutes=60 * 24 * 7)
    update_forecasts("2027-W02", deps)
    rows = {(f.week, f.blood_type.value): f for f in deps.repos.forecasts.list()}
    assert rows["2026-W53", "O-"].predicted_units == 2.0
    assert rows["2026-W53", "O-"].actual_units == 5


def test_shortage_is_demand_minus_donations(deps, clock) -> None:
    _request(deps, clock, 1, 8, 1)
    add_donor(deps, 1)
    slot = clock.now() - timedelta(weeks=1)
    deps.repos.bookings.create(
        Booking(
            booking_id="b-r-1-tg-1",
            donor_id="tg-1",
            request_id="r-1",
            slot_time=slot,
            status=BookingStatus.DONATED,
        )
    )
    assert expected_shortage("2026-W53", deps)["O-"] == pytest.approx(2.0 - 0.25)
