"""When the agent wakes up next."""

from datetime import timedelta

from app.agent import timing
from app.domain.enums import Urgency
from app.localtime import to_local
from tests.helpers import add_request


def test_check_interval_and_deadline_limit(deps, clock) -> None:
    urgent = add_request(deps)
    normal = urgent.model_copy(update={"urgency": Urgency.NORMAL})
    assert timing.next_check(urgent, deps) - clock.now() == timedelta(minutes=30)
    assert timing.next_check(normal, deps) - clock.now() == timedelta(minutes=120)
    clock.set(urgent.deadline - timedelta(minutes=10))
    assert timing.next_check(urgent, deps) == urgent.deadline


def test_reconfirmation_time(deps, clock) -> None:
    request = add_request(deps)  # deadline tomorrow 16:00, now 11:00
    assert f"{to_local(timing.reconfirm_time(request, deps)):%d %H:%M}" == "22 18:00"

    clock.set(clock.now().replace(hour=16))  # 19:00 local, the evening moment is over
    assert timing.reconfirm_time(request, deps) - clock.now() == timedelta(hours=2)

    clock.set(request.deadline - timedelta(hours=2))  # not later than 1 h before the deadline
    assert timing.reconfirm_time(request, deps) == request.deadline - timedelta(hours=1)
    clock.set(request.deadline - timedelta(minutes=20))
    assert timing.reconfirm_time(request, deps) == clock.now()


def test_demo_speed_only_on_aws_with_system_clock(deps, clock) -> None:
    request = add_request(deps)
    base = deps.config
    pauses = {}
    for name, changes in {
        "local": {},
        "aws demo": {"stage": "demo", "auth_mode": "cognito"},
        "aws accelerated": {"stage": "demo", "clock": "accelerated"},
        "aws real": {"stage": "demo", "demo_mode": False},
    }.items():
        deps.config = base.model_copy(update=changes)
        pauses[name] = (timing.next_check(request, deps) - clock.now()).total_seconds()
    assert pauses == {"local": 1800, "aws demo": 30, "aws accelerated": 1800, "aws real": 1800}
