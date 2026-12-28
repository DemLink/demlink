"""Minimal ``.env`` reader, so local settings need no extra dependency."""

from pathlib import Path

DEFAULT_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def read_env_file(path: Path = DEFAULT_ENV_FILE) -> dict[str, str]:
    """Parse ``KEY=value`` lines. Returns an empty dict when the file is absent.

    Supports blank lines, full-line comments, comments after a space and
    values wrapped in single or double quotes.
    """
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = _clean_value(value.strip())
    return values


def _clean_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value.partition(" #")[0].rstrip()
