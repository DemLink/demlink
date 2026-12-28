"""Weekly demand forecast per centre and blood type (docs/06-ai-ml.md section 2.10).

Demand of a week is the number of units in requests created that week (DI-13).
"""

from collections import defaultdict

from app.deps import Deps
from app.domain.enums import BloodType, BookingStatus
from app.domain.models import DemandForecast
from app.localtime import local_date
from app.services.weeks import current_week, monday_of, shift_week, week_of

MODEL_VERSION = "ma4-v1"
RECENT_WEEKS = 4
WEEKS_PER_YEAR = 52
_LAST_YEAR_WEIGHT = 0.3
_ALL = 1_000_000

BLOOD_TYPES = tuple(b for b in BloodType if b != BloodType.UNKNOWN)
Demand = dict[tuple[str, str], dict[str, int]]  # (centre, blood type) -> week -> units


def forecast_units(recent: list[float], last_year: float | None = None) -> float:
    """Mean of the recent weeks, mixed with last year's value when it is known."""
    average = sum(recent) / len(recent)
    if last_year is None:
        return average
    return (1 - _LAST_YEAR_WEIGHT) * average + _LAST_YEAR_WEIGHT * last_year


def demand_by_week(deps: Deps) -> Demand:
    demand: Demand = defaultdict(lambda: defaultdict(int))
    for request in deps.repos.requests.list(limit=_ALL):
        week = week_of(local_date(request.created_at))
        demand[request.centre_id, request.blood_type.value][week] += request.units_needed
    return demand


def forecast_week(week: str, deps: Deps, demand: Demand | None = None) -> list[DemandForecast]:
    """Forecast ``week`` for every centre and blood type. Saves nothing.

    Only complete weeks before ``week`` count, so the running week is left out.
    """
    demand = demand_by_week(deps) if demand is None else demand
    first_week = min((w for weeks in demand.values() for w in weeks), default=week)
    recent = _recent_weeks(week, deps)
    last_year = shift_week(week, -WEEKS_PER_YEAR)
    has_year = monday_of(first_week) <= monday_of(last_year)
    forecasts = []
    for centre_id in sorted(deps.centres):
        for blood_type in BLOOD_TYPES:
            units = demand.get((centre_id, blood_type.value), {})
            predicted = forecast_units(
                [units.get(w, 0) for w in recent], units.get(last_year, 0) if has_year else None
            )
            forecasts.append(
                DemandForecast(
                    blood_type=blood_type,
                    week=week,
                    centre_id=centre_id,
                    predicted_units=round(predicted, 2),
                    model_version=MODEL_VERSION,
                )
            )
    return forecasts


def update_forecasts(week: str, deps: Deps) -> int:
    """Save the forecast for ``week`` and fill in what past weeks really needed."""
    demand = demand_by_week(deps)
    this_week = monday_of(current_week(deps.clock.now()))
    for old in deps.repos.forecasts.list():
        if monday_of(old.week) < this_week and old.actual_units is None:
            actual = demand.get((old.centre_id, old.blood_type.value), {}).get(old.week, 0)
            deps.repos.forecasts.put(old.model_copy(update={"actual_units": actual}))
    forecasts = forecast_week(week, deps, demand)
    for forecast in forecasts:
        deps.repos.forecasts.put(forecast)
    return len(forecasts)


def expected_shortage(week: str, deps: Deps) -> dict[str, float]:
    """Forecast demand minus the usual weekly donations, per blood type (DI-13)."""
    shortage: dict[str, float] = defaultdict(float)
    for forecast in forecast_week(week, deps):
        shortage[forecast.blood_type.value] += forecast.predicted_units
    recent = set(_recent_weeks(week, deps))
    types = {d.donor_id: d.blood_type for d in deps.repos.donors.list_all()}
    for booking in deps.repos.bookings.all():
        blood_type = types.get(booking.donor_id)
        if (
            blood_type is not None
            and booking.status == BookingStatus.DONATED
            and week_of(local_date(booking.slot_time)) in recent
        ):
            shortage[blood_type.value] -= 1 / RECENT_WEEKS
    return dict(shortage)


def _recent_weeks(week: str, deps: Deps) -> list[str]:
    """The last complete weeks before ``week``."""
    end = min(monday_of(week), monday_of(current_week(deps.clock.now())))
    return [shift_week(week_of(end), -back) for back in range(1, RECENT_WEEKS + 1)]
