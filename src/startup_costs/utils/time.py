"""Time-index helpers."""

from __future__ import annotations

import pandas as pd


def make_hourly_index(start: str, end: str, freq: str = "60min") -> pd.DatetimeIndex:
    """Create an inclusive DatetimeIndex using a lowercase pandas frequency string."""
    return pd.date_range(start=start, end=end, freq=freq)


def infer_step_hours(index: pd.DatetimeIndex) -> float:
    """Infer the time step in hours from a regular DatetimeIndex."""
    if len(index) < 2:
        return 1.0
    diffs = index.to_series().diff().dropna()
    if diffs.empty:
        return 1.0
    mode = diffs.mode().iloc[0]
    return mode.total_seconds() / 3600


def find_time_gaps(index: pd.DatetimeIndex, freq: str) -> pd.DatetimeIndex:
    """Return timestamps expected by a regular frequency but missing from the index."""
    if index.empty:
        return pd.DatetimeIndex([])
    expected = pd.date_range(index.min(), index.max(), freq=freq)
    return expected.difference(index)

