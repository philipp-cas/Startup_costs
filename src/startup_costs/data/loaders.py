"""Generic data loading and alignment utilities."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable

import pandas as pd

LOGGER = logging.getLogger(__name__)


def check_required_columns(df: pd.DataFrame, required_columns: Iterable[str]) -> None:
    """Raise an error if required columns are missing."""
    missing = [column for column in required_columns if column not in df.columns]
    if missing:
        available = ", ".join(map(str, df.columns[:30]))
        raise KeyError(f"Missing required columns {missing}. Available columns include: {available}")


def read_csv_with_datetime(path: str | Path, datetime_col: str = "DateTime", **kwargs) -> pd.DataFrame:
    """Read a CSV file and set a parsed datetime column as index."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"CSV file not found: {file_path}")
    df = pd.read_csv(file_path, **kwargs)
    return _set_datetime_index(df, datetime_col=datetime_col, source=file_path)


def read_excel_with_datetime(
    path: str | Path,
    sheet_name: str | int = 0,
    datetime_col: str = "DateTime",
    **kwargs,
) -> pd.DataFrame:
    """Read an Excel sheet and set a parsed datetime column as index."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Excel file not found: {file_path}")
    df = pd.read_excel(file_path, sheet_name=sheet_name, **kwargs)
    return _set_datetime_index(df, datetime_col=datetime_col, source=file_path)


def ensure_datetime_index(df: pd.DataFrame | pd.Series) -> pd.DataFrame | pd.Series:
    """Ensure an object has a DatetimeIndex."""
    if isinstance(df.index, pd.DatetimeIndex):
        if df.index.has_duplicates:
            LOGGER.warning("DatetimeIndex contains duplicate timestamps.")
        return df.sort_index()
    raise TypeError("Expected a DatetimeIndex. Use read_*_with_datetime or set the index explicitly.")


def resample_to_frequency(df: pd.DataFrame, freq: str) -> pd.DataFrame:
    """Resample numeric columns to a regular frequency using mean aggregation."""
    df = ensure_datetime_index(df)
    LOGGER.info("Resampling from observed timestamps to frequency %s using mean.", freq)
    return df.resample(freq).mean(numeric_only=True)


def align_to_index(df: pd.DataFrame | pd.Series, target_index: pd.DatetimeIndex) -> pd.DataFrame | pd.Series:
    """Align data to a target index without filling missing values silently."""
    df = ensure_datetime_index(df)
    aligned = df.reindex(target_index)
    missing_rows = int(aligned.isna().all(axis=1).sum()) if isinstance(aligned, pd.DataFrame) else int(aligned.isna().sum())
    if missing_rows:
        LOGGER.warning("Alignment introduced %s fully missing timestamps.", missing_rows)
    return aligned


def _set_datetime_index(df: pd.DataFrame, datetime_col: str, source: Path) -> pd.DataFrame:
    if datetime_col not in df.columns:
        raise KeyError(f"{source} does not contain datetime column '{datetime_col}'.")
    df = df.copy()
    df[datetime_col] = pd.to_datetime(df[datetime_col], errors="coerce")
    missing_datetime = int(df[datetime_col].isna().sum())
    if missing_datetime:
        raise ValueError(f"{source}: {missing_datetime} rows have invalid datetimes in '{datetime_col}'.")
    df = df.set_index(datetime_col).sort_index()
    if df.index.has_duplicates:
        LOGGER.warning("%s contains duplicate timestamps after datetime parsing.", source)
    return df

