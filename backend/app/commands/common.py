"""Helpers shared by the command modules."""

import argparse
from datetime import date

from app.config import load_settings
from app.container import build_deps
from app.deps import Deps


def local_deps() -> Deps:
    """Dependencies built from ``backend/.env`` and the environment."""
    return build_deps(load_settings())


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def iso_week(text: str) -> str:
    """Check a week such as ``2027-W02``."""
    try:
        year, week = text.split("-W")
        date.fromisocalendar(int(year), int(week), 1)
    except ValueError:
        raise argparse.ArgumentTypeError("use the form 2027-W02") from None
    return f"{int(year)}-W{int(week):02d}"
