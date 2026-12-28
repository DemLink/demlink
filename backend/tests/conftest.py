"""Shared fixtures: a complete, in-memory DemLink with a clock that tests control."""

import itertools
from datetime import datetime, timezone

import pytest

from app.adapters.local.clocks import FakeClock
from app.bot.router import handle_update
from app.config import load_settings
from app.container import build_deps
from app.deps import Deps
from tests.fakes import FakeDonorDriver, RecordingMessenger

START = datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc)  # 11:00 in Addis Ababa


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(START)


@pytest.fixture
def messenger() -> RecordingMessenger:
    return RecordingMessenger()


@pytest.fixture
def deps(tmp_path, clock, messenger) -> Deps:
    """Dependencies with an empty in-memory database. Reads no .env file."""
    settings = load_settings({"SQLITE_PATH": ":memory:", "MODEL_DIR": str(tmp_path / "models")})
    return build_deps(settings, clock=clock, messenger=messenger)


@pytest.fixture
def donor_chat(deps):
    """Factory for simulated Telegram users: ``donor_chat(1001).register()``."""
    update_ids = itertools.count(1)

    def make(chat_id: int) -> FakeDonorDriver:
        return FakeDonorDriver(chat_id, lambda update: handle_update(update, deps), update_ids)

    return make
