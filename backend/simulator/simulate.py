"""Seeding entry point of the donor simulator (S04).

``python -m simulator.simulate --donors 1000 --requests 300 --seed 42`` does
the same as ``python -m app.cli seed``.
"""

import sys
from dataclasses import dataclass
from pathlib import Path

from app.deps import Deps
from app.domain.errors import ValidationFailed
from app.ml.dataset import build_training_rows, export_history_csv
from simulator.config import load_sim_config
from simulator.donors import (
    SIM_CHAT_ID_BASE,
    is_simulated,
    load_hidden_traits,
    save_hidden_traits,
)
from simulator.history import SimulationSettings, simulate_history

HISTORY_CSV_NAME = "history.csv"
TRAITS_NAME = "sim_hidden_traits.json"


@dataclass(frozen=True)
class SeedSummary:
    """Counts printed after seeding."""

    donors: int
    requests: int
    contacts: int
    bookings: int
    training_rows: int
    donation_rate: float
    data_source: str = "simulated"


def data_dir(deps: Deps) -> Path:
    """Folder of the local database, where generated files also go."""
    path = deps.config.sqlite_path
    return Path("var") if path == ":memory:" else Path(path).parent


def simulation_settings(deps: Deps) -> SimulationSettings:
    return SimulationSettings(
        cfg=load_sim_config(),
        areas=deps.areas,
        rules_cfg=deps.rules_cfg,
        prior_yes_rate=deps.recruitment.prior_yes_rate,
    )


def seed_database(
    deps: Deps, n_donors: int, n_requests: int, seed: int, append: bool = False
) -> SeedSummary:
    """Simulate donors and history, store them, and write the training CSV.

    A database that already has donors is refused unless ``append`` is set.
    """
    existing = deps.repos.donors.list_all()
    if existing and not append:
        raise ValidationFailed(
            "The database already has donors. Run reset-db first, or use --append."
        )
    simulated = [d.telegram_chat_id - SIM_CHAT_ID_BASE for d in existing if is_simulated(d)]
    earlier_requests = [
        r.request_id
        for r in deps.repos.requests.list(limit=1_000_000)
        if r.request_id.startswith("r-sim")
    ]
    world = simulate_history(
        simulation_settings(deps),
        n_donors=n_donors,
        n_requests=n_requests,
        seed=seed,
        end=deps.clock.now().replace(hour=0, minute=0, second=0, microsecond=0),
        first_donor=max(simulated, default=0) + 1,
        first_request=len(earlier_requests) + 1,
    )
    world.save(deps.repos)

    folder = data_dir(deps)
    traits = {**load_hidden_traits(folder / TRAITS_NAME), **world.traits}
    save_hidden_traits(traits if append else world.traits, folder / TRAITS_NAME)
    export_history_csv(deps.repos, folder / HISTORY_CSV_NAME)
    rows = build_training_rows(deps.repos)
    return SeedSummary(
        donors=len(world.donors),
        requests=len(world.requests),
        contacts=len(world.contacts),
        bookings=len(world.bookings),
        training_rows=len(rows),
        donation_rate=sum(row["donated"] for row in rows) / len(rows) if rows else 0.0,
    )


if __name__ == "__main__":
    from app.cli import main

    sys.exit(main(["seed", *sys.argv[1:]]))
