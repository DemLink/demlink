"""Command-line interface for DemLink.

S02 implements ``init-db`` and ``reset-db``.
S04 implements ``seed`` and ``add-test-donor``.
All other subcommands remain structural stubs that print their implementing
slice and exit with code 2.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import date, datetime, timezone
from pathlib import Path

from app.adapters.local.clocks import SystemClock
from app.adapters.local.sqlite_store import SqliteStore
from app.config import load_settings
from app.domain.enums import (
    BloodType,
    Gender,
    Language,
    LastDonationBand,
    RegistrationState,
    WeightBand,
)
from app.domain.models import Donor
from app.services.areas import load_area_map
from simulator.simulate import export_history_csv, save_hidden_traits, simulate_history

# Mapping of subcommand name -> (help text, implementing slice)
COMMANDS: dict[str, tuple[str, str]] = {
    "init-db": ("Initialize the local SQLite database schema.", "S02"),
    "reset-db": ("Delete and recreate the local SQLite database.", "S02"),
    "seed": ("Seed simulated donors and historical requests.", "S04"),
    "seed-campaigns": ("Seed simulated historical campaigns.", "S12"),
    "add-test-donor": ("Add a single test donor interactively or by flag.", "S05"),
    "fake-donor": ("Simulate donor replies through the bot router.", "S05"),
    "tick": ("Run due scheduled agent jobs once.", "S11"),
    "run-scheduler": ("Poll and execute due local scheduled jobs.", "S11"),
    "simulate-request": ("Run a simulated blood request end-to-end.", "S16"),
    "train-showup": ("Train and export the show-up prediction model.", "S10"),
    "train-campaign": ("Train and export the campaign turnout model.", "S12"),
    "learn": ("Run the weekly learning job locally.", "S15"),
    "recommend": ("Generate donation campaign recommendations.", "S12"),
    "model-rollback": ("Roll back to a previous model version.", "S15"),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="DemLink local development and ML CLI.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name, (help_text, _slice_id) in COMMANDS.items():
        sub = subparsers.add_parser(name, help=help_text)
        if name == "reset-db":
            sub.add_argument(
                "--yes",
                action="store_true",
                help="Skip confirmation prompt before deleting the database file.",
            )
        elif name == "seed":
            sub.add_argument("--donors", type=int, default=500, help="Number of simulated donors.")
            sub.add_argument("--requests", type=int, default=200, help="Number of simulated requests.")
            sub.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility.")
            sub.add_argument(
                "--append",
                action="store_true",
                help="Append donors using a non-overlapping chat ID offset.",
            )
        elif name == "add-test-donor":
            sub.add_argument("--chat-id", type=int, required=True, help="Telegram chat ID.")
            sub.add_argument("--blood-type", type=str, required=True, help="Blood type (e.g. O+).")
            sub.add_argument("--area", type=str, required=True, help="Area ID (e.g. bole).")
    return parser


def _cmd_init_db() -> int:
    settings = load_settings()
    store = SqliteStore(settings.sqlite_path, SystemClock())
    store.create_schema()
    store.close()
    print(f"Initialized SQLite database at {settings.sqlite_path}")
    return 0


def _cmd_reset_db(skip_confirm: bool) -> int:
    settings = load_settings()
    db_path = Path(settings.sqlite_path)
    if not skip_confirm:
        answer = input(f"Delete and recreate {db_path}? [y/N]: ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Aborted.")
            return 1
    if db_path.exists():
        db_path.unlink()
    store = SqliteStore(settings.sqlite_path, SystemClock())
    store.create_schema()
    store.close()
    print(f"Reset SQLite database at {settings.sqlite_path}")
    return 0


def _cmd_seed(donors: int, requests: int, seed: int, append: bool) -> int:
    settings = load_settings()
    area_map = load_area_map(Path("config/areas.yaml"))
    chat_id_base = 900_000_000
    if append:
        chat_id_base += seed * 10_000

    result = simulate_history(
        n_donors=donors,
        n_requests=requests,
        seed=seed,
        area_map=area_map,
        chat_id_base=chat_id_base,
    )

    store = SqliteStore(settings.sqlite_path, SystemClock())
    store.create_schema()
    repos = store.repositories
    for donor in result.donors:
        repos.donors.put(donor)
    for req in result.requests:
        repos.requests.create(req)
    for contact in result.contacts:
        repos.contacts.create(contact)
    for booking in result.bookings:
        repos.bookings.create(booking)
    store.close()

    csv_path = export_history_csv(result.rows, Path("var/sim_history.csv"))
    traits_path = save_hidden_traits(result.hidden_traits, Path("var/sim_hidden_traits.json"))
    print(
        f"Seeded {len(result.donors)} donors, {len(result.requests)} requests, "
        f"{len(result.contacts)} contacts, {len(result.bookings)} bookings. "
        f"CSV: {csv_path} | Hidden traits: {traits_path}"
    )
    return 0


def _cmd_add_test_donor(chat_id: int, blood_type: str, area: str) -> int:
    settings = load_settings()
    bt = BloodType(blood_type)
    now = datetime.now(timezone.utc)
    donor = Donor(
        donor_id=f"tg-{chat_id}",
        telegram_chat_id=chat_id,
        opted_in=True,
        consent_at=now,
        full_name=f"Test Donor {chat_id}",
        gender=Gender.MALE,
        blood_type=bt,
        date_of_birth=date(1995, 1, 1),
        weight_band=WeightBand.AT_LEAST_45,
        last_donation_band=LastDonationBand.NEVER,
        last_donation_band_at=now,
        past_donations=0,
        area_id=area,
        phone="+251900000000",
        language=Language.EN,
        registration_state=RegistrationState.DONE,
        reachable=True,
        created_at=now,
        updated_at=now,
    )
    store = SqliteStore(settings.sqlite_path, SystemClock())
    store.create_schema()
    store.repositories.donors.put(donor)
    store.close()
    print(f"Added test donor {donor.donor_id} ({bt.value}, {area})")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "init-db":
        return _cmd_init_db()
    if args.command == "reset-db":
        return _cmd_reset_db(args.yes)
    if args.command == "seed":
        return _cmd_seed(args.donors, args.requests, args.seed, args.append)
    if args.command == "add-test-donor":
        return _cmd_add_test_donor(args.chat_id, args.blood_type, args.area)
    _, slice_id = COMMANDS[args.command]
    print(f"{args.command}: not implemented yet ({slice_id})")
    return 2


if __name__ == "__main__":
    sys.exit(main())
