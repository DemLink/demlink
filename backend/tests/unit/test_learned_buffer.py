"""Confirmation buffer learned from outcomes."""

import pytest

from app.domain.enums import BloodType, BookingStatus, RequestStatus, Urgency
from app.domain.models import Booking
from app.services.buffers import buffer_from_rate, learn_buffers
from app.services.recruitment import CreateRequest, create_request
from tests.helpers import STAFF, add_request


@pytest.mark.parametrize(("rate", "buffer"), [(0.9, 1.2), (0.3, 2.5), (0.55, 1.82), (0, 2.5)])
def test_formula_and_limits(rate, buffer) -> None:
    assert round(buffer_from_rate(rate), 2) == buffer


def _outcomes(deps, clock, donated: int, no_show: int, cancelled: int = 0) -> None:
    request = add_request(deps, status=RequestStatus.COMPLETED)
    statuses = (
        [BookingStatus.DONATED] * donated
        + [BookingStatus.NO_SHOW] * no_show
        + [BookingStatus.CANCELLED] * cancelled
    )
    for number, status in enumerate(statuses):
        deps.repos.bookings.create(
            Booking(
                booking_id=f"b-{request.request_id}-tg-{number}",
                donor_id=f"tg-{number}",
                request_id=request.request_id,
                slot_time=clock.now(),
                status=status,
            )
        )


def _create(deps, clock, urgency) -> float:
    command = CreateRequest(
        blood_type=BloodType.O_NEG,
        units_needed=4,
        deadline=clock.now().replace(day=24),
        centre_id="bole_centre",
        urgency=urgency,
    )
    return create_request(command, STAFF, deps).buffer_factor


def test_learned_value_is_used_for_new_requests(deps, clock) -> None:
    _outcomes(deps, clock, donated=11, no_show=9, cancelled=30)
    learned = learn_buffers(deps.repos)
    assert learned["buffers"] == {"bole_centre": {"urgent": 1.82}}
    deps.model_store.save("buffer", learned)
    assert _create(deps, clock, Urgency.URGENT) == 1.82
    assert _create(deps, clock, Urgency.NORMAL) == 1.5  # nothing learned


def test_too_few_outcomes_keep_the_default(deps, clock) -> None:
    _outcomes(deps, clock, donated=10, no_show=9)
    learned = learn_buffers(deps.repos)
    assert learned["buffers"] == {}
    assert learned["details"][0]["confirmed"] == 19 and not learned["details"][0]["used"]
    deps.model_store.save("buffer", learned)
    assert _create(deps, clock, Urgency.URGENT) == 2.0


def test_open_requests_do_not_count(deps, clock) -> None:
    _outcomes(deps, clock, donated=20, no_show=5)
    request = deps.repos.requests.get("r-1a2b3c4d")
    open_again = request.model_copy(update={"status": RequestStatus.BOOKED})
    deps.repos.requests.update(open_again, request.version)
    assert learn_buffers(deps.repos)["buffers"] == {}
