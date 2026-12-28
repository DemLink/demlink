"""Commands that run the agent locally."""

import argparse
import dataclasses
import sys
import time
from datetime import datetime, timedelta

from app.adapters.local.clocks import FakeClock
from app.adapters.local.local_scheduler import run_due_jobs
from app.agent.policy import wake_up
from app.commands.common import positive_int
from app.config import Settings, load_settings
from app.container import build_clock, build_deps
from app.deps import Deps
from app.domain.enums import BloodType, Urgency
from app.domain.errors import ConfigError, ValidationFailed
from app.localtime import to_local

_LOOP_PAUSE_SECONDS = 5


def register(subparsers: argparse._SubParsersAction) -> None:
    tick = subparsers.add_parser("tick", help="Run the agent wake-ups that are due now.")
    tick.set_defaults(run=_tick)

    loop = subparsers.add_parser("run-scheduler", help="Run due agent wake-ups in a loop.")
    loop.add_argument(
        "--simulate-donors",
        action="store_true",
        help="Let the seeded donors answer by themselves.",
    )
    loop.set_defaults(run=_run_scheduler)

    simulate = subparsers.add_parser(
        "simulate-request", help="Play one request with simulated donors, on a copy of the data."
    )
    simulate.add_argument("--blood-type", required=True)
    simulate.add_argument("--units", type=positive_int, default=4)
    simulate.add_argument("--urgency", choices=[u.value for u in Urgency], default="urgent")
    simulate.add_argument(
        "--hours", type=positive_int, help="Deadline in hours (default: tomorrow 16:00)."
    )
    simulate.add_argument("--auto-approve", action="store_true")
    simulate.add_argument("--seed", type=int, default=0)
    simulate.set_defaults(run=_simulate_request)


def _tick(args: argparse.Namespace) -> int:
    deps = build_deps(_local_scheduler_settings())
    count = run_due_jobs(deps.scheduler, deps.clock.now(), lambda job: wake_up(job, deps))
    print(f"Ran {count} wake-up(s).")
    return 0


def _run_scheduler(args: argparse.Namespace) -> int:
    from app.cli import configure_logging

    settings = _local_scheduler_settings()
    configure_logging(settings.log_level)
    deps, live = _deps_with_live_donors(settings) if args.simulate_donors else (None, None)
    deps = deps or build_deps(settings)
    print("Scheduler is running. Press Ctrl+C to stop.", flush=True)
    while True:
        if live:
            live.step()
        run_due_jobs(deps.scheduler, deps.clock.now(), lambda job: wake_up(job, deps))
        # Simulated time runs faster, so look more often.
        time.sleep(1 if settings.clock == "accelerated" else _LOOP_PAUSE_SECONDS)


def _deps_with_live_donors(settings: Settings):
    """Dependencies whose messenger plays the seeded donors."""
    from pathlib import Path

    from simulator.donors import load_hidden_traits
    from simulator.live import LiveDonors
    from simulator.simulate import TRAITS_NAME

    traits = load_hidden_traits(Path(settings.sqlite_path).parent / TRAITS_NAME)
    if not traits:
        raise ConfigError("There are no simulated donors. Run the seed command first")
    normal = build_deps(settings)
    live = LiveDonors(traits, others=normal.messenger)
    deps = dataclasses.replace(normal, messenger=live)
    live.connect(deps)
    return deps, live


def _simulate_request(args: argparse.Namespace) -> int:
    """Work on an in-memory copy, so real data and future dates never mix."""
    from app.services.recruitment import CreateRequest
    from simulator.run_request import run_request

    if args.blood_type not in {b.value for b in BloodType if b != BloodType.UNKNOWN}:
        raise ValidationFailed(f"Unknown blood type: {args.blood_type}")
    settings = _local_scheduler_settings()
    clock = FakeClock(build_clock(settings).now())
    deps, live = simulation_copy(settings, clock, args.seed)
    deps.new_id = lambda: f"sim-{args.seed}"  # same seed, same story
    cmd = CreateRequest(
        blood_type=args.blood_type,
        units_needed=args.units,
        deadline=_deadline(clock.now(), args.hours),
        centre_id=next(iter(deps.centres)),
        urgency=args.urgency,
    )
    result = run_request(deps, live, clock, cmd, auto_approve=args.auto_approve)
    _print_story(result.request.request_id, deps)
    booked = "never" if result.minutes_to_booked is None else f"{result.minutes_to_booked:.0f} min"
    print(
        f"\nStatus {result.request.status.value}. Fully booked after: {booked}. "
        f"Invitations: {result.messages}. "
        f"Donations: {result.donations} of {result.request.units_needed} units."
    )
    print("data_source: simulated. Your database was not changed.")
    return 0


def _deadline(now: datetime, hours: int | None) -> datetime:
    if hours:
        return now + timedelta(hours=hours)
    tomorrow = to_local(now) + timedelta(days=1)
    return tomorrow.replace(hour=16, minute=0, second=0, microsecond=0)


def simulation_copy(settings: Settings, clock: FakeClock, seed: int):
    """An in-memory copy of the local database, with donors who answer."""
    from pathlib import Path

    from simulator.donors import load_hidden_traits
    from simulator.live import LiveDonors
    from simulator.simulate import TRAITS_NAME

    source = Path(settings.sqlite_path)
    traits = load_hidden_traits(source.parent / TRAITS_NAME)
    if not source.exists() or not traits:
        raise ConfigError("There is no simulated data. Run the seed command first")
    live = LiveDonors(traits, seed=seed)
    memory = settings.model_copy(update={"sqlite_path": ":memory:", "agent_inline": False})
    deps = build_deps(memory, clock=clock, messenger=live, copy_from=source)
    live.connect(deps)
    return deps, live


def _print_story(request_id: str, deps: Deps) -> None:
    for decision in deps.repos.decisions.for_request(request_id):
        at = f"{to_local(decision.decided_at):%a %H:%M}"
        print(f"{at}  {decision.action:<16} {decision.explanation}")


def _local_scheduler_settings() -> Settings:
    settings = load_settings()
    if settings.scheduler != "local" or settings.store != "sqlite":
        raise ConfigError("This command needs SCHEDULER=local and STORE=sqlite")
    # The loop itself runs the agent, so a trigger only has to queue the job.
    print(f"Database: {settings.sqlite_path}", file=sys.stderr)
    return settings
