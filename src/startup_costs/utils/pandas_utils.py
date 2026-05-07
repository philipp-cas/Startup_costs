"""Small pandas helpers shared across modules."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

LOGGER = logging.getLogger(__name__)


def save_csv(df: pd.DataFrame | pd.Series, path: str | Path, index_label: str = "DateTime") -> None:
    """Save a DataFrame or Series to CSV, creating parent directories."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index_label=index_label)
    LOGGER.info("Saved %s", output_path)


def numeric_series(series: pd.Series, name: str) -> pd.Series:
    """Convert a Series to numeric values and warn if conversion creates missing values."""
    converted = pd.to_numeric(series, errors="coerce")
    new_missing = converted.isna() & series.notna()
    if new_missing.any():
        LOGGER.warning("%s: %s values could not be converted to numeric.", name, int(new_missing.sum()))
    return converted

