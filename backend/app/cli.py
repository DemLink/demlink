"""Command-line interface for DemLink.

S02 implements ``init-db`` and ``reset-db``. All other subcommands remain
structural stubs that print their implementing slice and exit with code 2.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from app.adapters.local.clocks import SystemClock
from app.adapters.local.sqlite_store import SqliteStore
from app.config import load_settings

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


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "init-db":
        return _cmd_init_db()
    if args.command == "reset-db":
        return _cmd_reset_db(args.yes)
    _, slice_id = COMMANDS[args.command]
    print(f"{args.command}: not implemented yet ({slice_id})")
    return 2


if __name__ == "__main__":
    sys.exit(main())
