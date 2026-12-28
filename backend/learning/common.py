"""Steps that both training scripts share."""

from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from app.domain.errors import DomainError

TRAIN_SHARE = 0.8


class TrainingRefused(DomainError):
    """The data cannot give a usable model. The current model stays in use."""


def read_csv(path: str | Path, columns: Iterable[str]) -> pd.DataFrame:
    df = pd.read_csv(path)
    require_columns(df, columns)
    return df


def require_columns(df: pd.DataFrame, columns: Iterable[str]) -> None:
    missing = [name for name in columns if name not in df.columns]
    if missing:
        raise TrainingRefused(f"Columns are missing: {', '.join(missing)}")


def time_split(df: pd.DataFrame, column: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The oldest 80% train and the newest 20% test.

    A random split would let the model learn from the future.
    """
    ordered = df.sort_values(column, kind="stable").reset_index(drop=True)
    cut = int(len(ordered) * TRAIN_SHARE)
    return ordered.iloc[:cut], ordered.iloc[cut:]


def utc_now_text() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
