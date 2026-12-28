"""Tests of the database commands, run as a user would run them."""

import gc
import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

from app.cli import main
from app.config import load_settings
from app.container import build_deps

BACKEND = Path(__file__).resolve().parents[2]


@pytest.fixture
def db_path(tmp_path, monkeypatch) -> Path:
    """Point the commands at a temporary database."""
    path = tmp_path / "var" / "demlink.db"
    monkeypatch.setenv("SQLITE_PATH", str(path))
    monkeypatch.setenv("MODEL_DIR", str(tmp_path / "var" / "models"))
    monkeypatch.setenv("CLOCK", "system")
    return path


def _donors(db_path: Path):
    return build_deps(load_settings({"SQLITE_PATH": str(db_path)})).repos.donors.list_all()


def test_help_lists_commands() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "app.cli", "--help"],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    for command in ("init-db", "reset-db", "seed", "add-test-donor"):
        assert command in result.stdout


def test_init_twice_then_reset(db_path) -> None:
    assert main(["init-db"]) == 0
    assert main(["add-test-donor", "--chat-id", "77", "--blood-type", "O-"]) == 0
    assert main(["init-db"]) == 0
    assert [d.donor_id for d in _donors(db_path)] == ["tg-77"]
    gc.collect()  # Windows cannot delete a file that is still open
    assert main(["reset-db", "--yes"]) == 0
    assert _donors(db_path) == []


def test_reset_needs_confirmation(db_path, monkeypatch) -> None:
    main(["add-test-donor", "--chat-id", "77", "--blood-type", "O-"])
    monkeypatch.setattr("builtins.input", lambda _: "n")
    assert main(["reset-db"]) == 1
    assert len(_donors(db_path)) == 1


@pytest.mark.parametrize("extra", [["--blood-type", "unknown"], ["--area", "atlantis"]])
def test_add_test_donor_rejects_bad_values(db_path, capsys, extra) -> None:
    command = ["add-test-donor", "--chat-id", "1", "--blood-type", "O-", *extra]
    assert main(command) == 1
    assert "must be one of" in capsys.readouterr().err
    assert _donors(db_path) == []


def test_seed_is_reproducible_and_refuses_a_filled_database(db_path, capsys) -> None:
    seed = ["seed", "--donors", "60", "--requests", "10", "--seed", "5"]
    csv_file = db_path.parent / "history.csv"
    assert main(seed) == 0
    first = hashlib.sha256(csv_file.read_bytes()).hexdigest()

    assert main(seed) == 1
    assert "already has donors" in capsys.readouterr().err
    assert len(_donors(db_path)) == 60

    assert main([*seed, "--append"]) == 0
    assert len(_donors(db_path)) == 120

    gc.collect()  # Windows cannot delete a file that is still open
    main(["reset-db", "--yes"])
    main(seed)
    assert hashlib.sha256(csv_file.read_bytes()).hexdigest() == first
