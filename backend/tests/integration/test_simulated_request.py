"""One request with simulated donors who answer through the real bot router."""

from datetime import timedelta

import pytest

from app.adapters.local.clocks import FakeClock
from app.cli import main
from app.config import load_settings
from app.container import build_deps
from app.domain.enums import RequestStatus
from app.services.recruitment import CreateRequest
from simulator.history import simulate_history
from simulator.live import LiveDonors
from simulator.run_request import run_request
from simulator.simulate import seed_database, simulation_settings
from tests.conftest import START


def _world(seed: int):
    clock = FakeClock(START)
    live = LiveDonors({}, seed=seed)
    deps = build_deps(load_settings({"SQLITE_PATH": ":memory:"}), clock=clock, messenger=live)
    world = simulate_history(simulation_settings(deps), 400, 20, seed=3, end=START)
    world.save(deps.repos)
    live.add_donors(world.traits)
    live.connect(deps)
    return deps, live, clock


def _run(seed: int):
    deps, live, clock = _world(seed)
    deps.new_id = lambda: "simulated"
    cmd = CreateRequest(
        blood_type="O+",
        units_needed=3,
        deadline=clock.now() + timedelta(hours=28),
        centre_id="bole_centre",
        urgency="urgent",
    )
    return run_request(deps, live, clock, cmd), deps


def test_request_is_booked_and_completed() -> None:
    result, deps = _run(seed=1)
    request = result.request
    assert request.status == RequestStatus.COMPLETED
    assert result.minutes_to_booked is not None
    assert result.donations == request.units_donated >= 3
    actions = [d.action for d in deps.repos.decisions.for_request(request.request_id)]
    assert actions[:2] == ["propose", "send_wave"]
    assert "book" in actions and "reconfirm" in actions


def test_same_seed_same_result() -> None:
    first, _ = _run(seed=2)
    second, _ = _run(seed=2)
    assert (first.messages, first.donations) == (second.messages, second.donations)


def test_simulate_command_does_not_change_the_database(tmp_path, monkeypatch, capsys) -> None:
    path = tmp_path / "demlink.db"
    monkeypatch.setenv("SQLITE_PATH", str(path))
    monkeypatch.setenv("CLOCK", "system")
    command = ["simulate-request", "--blood-type", "O+", "--units", "2", "--auto-approve"]
    assert main(command) == 1
    assert "Run the seed command first" in capsys.readouterr().err

    settings = load_settings({"SQLITE_PATH": str(path)})
    seed_database(build_deps(settings), 200, 10, seed=1)
    assert main(command) == 0
    output = capsys.readouterr().out
    assert "send_wave" in output and "data_source: simulated" in output
    assert len(build_deps(settings).repos.requests.list()) == 10


@pytest.mark.parametrize("extra", [["--blood-type", "unknown"], ["--blood-type", "X"]])
def test_simulate_command_checks_the_type(extra) -> None:
    assert main(["simulate-request", *extra]) == 1
