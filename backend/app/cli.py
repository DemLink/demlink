"""Command-line interface for local development and ML work.

Each module in ``app/commands`` adds its commands with ``register``. A command
is a function that takes the parsed arguments and returns an exit code.
"""

import argparse
import logging
import sys
from collections.abc import Sequence

from app.commands import agent, database, donor, learning
from app.domain.errors import DomainError

_COMMAND_GROUPS = (database, donor, agent, learning)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="DemLink local development and ML CLI.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="command")
    for group in _COMMAND_GROUPS:
        group.register(subparsers)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command. Expected problems print a message and return 1."""
    # Windows terminals may use a code page without Amharic letters.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except DomainError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.")
        return 130


def configure_logging(level: str) -> None:
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


if __name__ == "__main__":
    sys.exit(main())
