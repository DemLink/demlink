"""Commands that create, reset and fill the local database."""

import argparse
from datetime import date
from pathlib import Path

from app.adapters.local.clocks import SystemClock
from app.commands.common import local_deps, positive_int
from app.config import Settings, load_settings
from app.container import build_sqlite_store, clock_file
from app.domain.enums import (
    BloodType,
    Gender,
    Language,
    LastDonationBand,
    RegistrationState,
    WeightBand,
)
from app.domain.errors import ConfigError, ValidationFailed
from app.domain.models import Donor


def register(subparsers: argparse._SubParsersAction) -> None:
    init = subparsers.add_parser("init-db", help="Create the local database tables.")
    init.set_defaults(run=_init_db)

    reset = subparsers.add_parser("reset-db", help="Delete and recreate the local database.")
    reset.add_argument("--yes", action="store_true", help="Do not ask for confirmation.")
    reset.set_defaults(run=_reset_db)

    seed = subparsers.add_parser("seed", help="Add simulated donors and past requests.")
    seed.add_argument("--donors", type=positive_int, default=500)
    seed.add_argument("--requests", type=positive_int, default=200)
    seed.add_argument("--seed", type=int, default=42, help="Same seed, same data.")
    seed.add_argument("--append", action="store_true", help="Add to a database that has donors.")
    seed.set_defaults(run=_seed)

    donor = subparsers.add_parser("add-test-donor", help="Register one test donor directly.")
    donor.add_argument("--chat-id", type=int, required=True, help="Your Telegram chat ID.")
    donor.add_argument("--blood-type", required=True, help="For example O-.")
    donor.add_argument("--area", default="bole", help="Area ID from config/areas.yaml.")
    donor.set_defaults(run=_add_test_donor)


def _init_db(args: argparse.Namespace) -> int:
    settings = _sqlite_settings()
    build_sqlite_store(settings, SystemClock()).close()
    print(f"Database ready: {settings.sqlite_path}")
    return 0


def _reset_db(args: argparse.Namespace) -> int:
    settings = _sqlite_settings()
    if not args.yes:
        answer = input(f"Delete all data in {settings.sqlite_path}? [y/N]: ")
        if answer.strip().lower() not in {"y", "yes"}:
            print("Nothing was changed.")
            return 1
    for suffix in ("", "-wal", "-shm"):
        Path(settings.sqlite_path + suffix).unlink(missing_ok=True)
    clock_file(settings).unlink(missing_ok=True)
    return _init_db(args)


def _seed(args: argparse.Namespace) -> int:
    from simulator.simulate import data_dir, seed_database

    deps = local_deps()
    summary = seed_database(deps, args.donors, args.requests, args.seed, append=args.append)
    print(
        f"Added {summary.donors} donors, {summary.requests} requests, "
        f"{summary.contacts} contacts and {summary.bookings} bookings."
    )
    print(f"Training rows: {summary.training_rows}, donation rate {summary.donation_rate:.1%}")
    print(f"Files written to {data_dir(deps)}. data_source: {summary.data_source}")
    return 0


def _add_test_donor(args: argparse.Namespace) -> int:
    deps = local_deps()
    allowed = [b.value for b in BloodType if b != BloodType.UNKNOWN]
    if args.blood_type not in allowed:
        raise ValidationFailed(f"Blood type must be one of: {', '.join(allowed)}")
    if args.area not in deps.areas.areas:
        raise ValidationFailed(f"Area must be one of: {', '.join(sorted(deps.areas.areas))}")

    now = deps.clock.now()
    donor = Donor(
        donor_id=f"tg-{args.chat_id}",
        telegram_chat_id=args.chat_id,
        opted_in=True,
        consent_at=now,
        full_name="Test Donor",
        gender=Gender.FEMALE,
        blood_type=BloodType(args.blood_type),
        date_of_birth=date(1995, 1, 1),
        weight_band=WeightBand.AT_LEAST_45,
        last_donation_band=LastDonationBand.NEVER,
        last_donation_band_at=now,
        area_id=args.area,
        phone="+251900000000",
        language=Language.EN,
        registration_state=RegistrationState.DONE,
        created_at=now,
        updated_at=now,
    )
    deps.repos.donors.put(donor)
    print(f"Added test donor {donor.donor_id} ({args.blood_type}, {args.area})")
    return 0


def _sqlite_settings() -> Settings:
    settings = load_settings()
    if settings.store != "sqlite":
        raise ConfigError("This command only works with STORE=sqlite")
    return settings
