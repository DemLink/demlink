"""Unit tests for the S01 CLI skeleton."""

import subprocess
import sys

from app.cli import COMMANDS, main


def test_cli_help_lists_all_commands() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "app.cli", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    for command in COMMANDS:
        assert command in result.stdout


def test_cli_stub_returns_exit_code_2(capsys) -> None:
    exit_code = main(["fake-donor"])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert "not implemented yet (S05)" in captured.out
