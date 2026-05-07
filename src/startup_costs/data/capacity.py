"""Available capacity data helpers."""

from __future__ import annotations

import pandas as pd

from startup_costs.data.loaders import check_required_columns, ensure_datetime_index


def select_available_capacity(df: pd.DataFrame, availability_col: str) -> pd.Series:
    """Return available gas capacity."""
    df = ensure_datetime_index(df)
    check_required_columns(df, [availability_col])
    return pd.to_numeric(df[availability_col], errors="coerce").rename(availability_col)

