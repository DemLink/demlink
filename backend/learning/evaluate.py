"""Compares recruiting policies on simulated requests (docs/09-testing-strategy.md).

    python -m learning.evaluate --requests 100 --seed 7

Every policy gets the same donors, the same past and the same new requests.
A donor behaves the same for a request under every policy, so differences come
from the policy. The world has a fixed date, so results can be repeated.
"""

import argparse
import logging
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from statistics import mean

from app.adapters.local.clocks import FakeClock
from app.config import load_settings
from app.container import build_deps
from app.deps import Deps
from app.domain.enums import BookingStatus, Urgency, WaveSlotKind
from app.localtime import LOCAL_TZ, local_date, to_utc
from app.services.buffers import learn_buffers
from app.services.recruitment import CreateRequest
from learning.evaluation_report import write_report
from learning.job import learn_showup
from simulator.config import load_sim_config
from simulator.history import simulate_history
from simulator.live import LiveDonors
from simulator.run_request import run_request
from simulator.simulate import simulation_settings

POLICIES = {
    "baseline": "nearest donors first, fixed buffer, no exploration",
    "model": "show-up model, learned buffer, no exploration",
    "model_mixed": "show-up model, learned buffer, some new donors in every wave",
}
START = datetime(2027, 1, 4, tzinfo=timezone.utc)
HISTORY_SEED = 42
_DAYS_BETWEEN_REQUESTS = 4  # requests never overlap, because they run one by one


@dataclass(frozen=True)
class EvaluationSettings:
    requests: int = 100
    seed: int = 7
    donors: int = 1000
    history: int = 300


def evaluate_policy(policy: str, settings: EvaluationSettings) -> dict:
    """Run all requests one after another under one policy."""
    logging.disable(logging.WARNING)  # expected notices of thousands of simulated events
    try:
        with tempfile.TemporaryDirectory() as model_dir:
            return _run(policy, settings, model_dir)
    finally:
        logging.disable(logging.NOTSET)


def _run(policy: str, settings: EvaluationSettings, model_dir: str) -> dict:
    clock = FakeClock(START)
    live = LiveDonors({}, seed=settings.seed)
    env = {"SQLITE_PATH": ":memory:", "MODEL_DIR": model_dir}
    deps = build_deps(load_settings(env), clock=clock, messenger=live)
    world = simulate_history(
        simulation_settings(deps), settings.donors, settings.history, HISTORY_SEED, end=START
    )
    world.save(deps.repos)
    live.add_donors(world.traits)
    live.connect(deps)
    _apply_policy(policy, deps)

    rows = []
    for number, command, created_at in _requests(settings, deps):
        clock.set(max(clock.now(), created_at))
        deps.new_id = lambda number=number: f"eval{number:04d}"
        result = run_request(deps, live, clock, command)
        rows.append(
            {
                "policy": policy,
                "request": number,
                "blood_type": command.blood_type.value,
                "urgency": command.urgency.value,
                "units_needed": command.units_needed,
                "confirm_target": result.request.confirm_target,
                "messages": result.messages,
                "donations": result.donations,
                "filled": result.donations >= command.units_needed,
                "minutes_to_booked": result.minutes_to_booked,
                "escalated": result.escalated,
                **_donations_by_kind(result.request.request_id, deps),
            }
        )
    return {"policy": policy, "metrics": summarise(rows), "rows": rows}


def _apply_policy(policy: str, deps: Deps) -> None:
    if policy != "baseline":
        learn_showup(deps)
        deps.model_store.save("buffer", learn_buffers(deps.repos))
    if policy != "model_mixed":
        deps.recruitment = deps.recruitment.model_copy(
            update={"exploration_share": 0.0, "exploration_share_urgent": 0.0}
        )


def _requests(settings: EvaluationSettings, deps: Deps):
    """The same new requests for every policy: number, command and creation time."""
    rng = random.Random(settings.seed)
    cfg = load_sim_config()
    for number in range(1, settings.requests + 1):
        day = local_date(START) + timedelta(days=number * _DAYS_BETWEEN_REQUESTS)
        created = datetime.combine(day, time(rng.randint(8, 16), rng.randint(0, 59)), LOCAL_TZ)
        urgent = rng.random() < cfg.urgent_share
        due_in_days = 1 if urgent else rng.randint(1, 3)
        due = datetime.combine(
            day + timedelta(days=due_in_days), time(rng.choice((11, 16))), LOCAL_TZ
        )
        command = CreateRequest(
            blood_type=rng.choices(
                list(cfg.blood_type_shares), weights=list(cfg.blood_type_shares.values())
            )[0],
            units_needed=rng.randint(cfg.units_min, cfg.units_max),
            deadline=to_utc(due),
            centre_id=rng.choice(sorted(deps.centres)),
            urgency=Urgency.URGENT if urgent else Urgency.NORMAL,
        )
        yield number, command, to_utc(created)


def _donations_by_kind(request_id: str, deps: Deps) -> dict[str, int]:
    donated = {
        b.donor_id
        for b in deps.repos.bookings.for_request(request_id)
        if b.status == BookingStatus.DONATED
    }
    counts = {}
    for kind in WaveSlotKind:
        donors = [
            c.donor_id
            for c in deps.repos.contacts.for_request(request_id)
            if c.wave_slot_kind == kind
        ]
        counts[f"{kind.value}_messages"] = len(donors)
        counts[f"{kind.value}_donations"] = len(donated.intersection(donors))
    return counts


def summarise(rows: list[dict]) -> dict[str, float | None]:
    """The approved metrics over all requests of one policy."""

    def total(name: str) -> int:
        return sum(row[name] for row in rows)

    def ratio(top: float, bottom: float) -> float | None:
        return round(top / bottom, 3) if bottom else None

    minutes = [r["minutes_to_booked"] for r in rows if r["minutes_to_booked"] is not None]
    return {
        "donors_per_10_messages": ratio(10 * total("donations"), total("messages")),
        "messages_per_donation": ratio(total("messages"), total("donations")),
        "fill_rate": ratio(total("filled"), len(rows)),
        "booked_rate": ratio(len(minutes), len(rows)),
        "mean_minutes_to_fill": round(mean(minutes), 1) if minutes else None,
        "escalation_rate": ratio(total("escalated"), len(rows)),
        "donations_per_unit": ratio(total("donations"), total("units_needed")),
        "exploit_donation_rate": ratio(total("exploit_donations"), total("exploit_messages")),
        "explore_donation_rate": ratio(total("explore_donations"), total("explore_messages")),
    }


def evaluate(policies: list[str], settings: EvaluationSettings) -> dict[str, dict]:
    """Run the policies side by side. A failing policy does not stop the others."""
    results = {}
    with ProcessPoolExecutor(max_workers=len(policies)) as pool:
        jobs = {policy: pool.submit(evaluate_policy, policy, settings) for policy in policies}
        for policy, job in jobs.items():
            try:
                results[policy] = job.result()
            except Exception as exc:  # noqa: BLE001 - reported in the result
                results[policy] = {"policy": policy, "error": f"{type(exc).__name__}: {exc}"}
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m learning.evaluate", description=__doc__)
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--donors", type=int, default=1000)
    parser.add_argument("--history", type=int, default=300, help="Number of past requests.")
    parser.add_argument("--policies", default=",".join(POLICIES))
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    policies = args.policies.split(",")
    unknown = set(policies) - set(POLICIES)
    if unknown:
        parser.error(f"unknown policies: {', '.join(sorted(unknown))}")

    settings = EvaluationSettings(args.requests, args.seed, args.donors, args.history)
    results = evaluate(policies, settings)
    out = args.out or Path("var/reports") / f"eval-{datetime.now():%Y-%m-%d}"
    print(write_report(results, settings, out))
    print(f"\nWritten to {out}. data_source: simulated")
    return 1 if any("error" in result for result in results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
