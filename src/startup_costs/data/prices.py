"""Price data helpers."""

from __future__ import annotations

import pandas as pd

from startup_costs.data.loaders import check_required_columns, ensure_datetime_index


def select_price_series(df: pd.DataFrame, price_col: str) -> pd.Series:
    """Return the configured day-ahead price series."""
    df = ensure_datetime_index(df)
    check_required_columns(df, [price_col])
    return pd.to_numeric(df[price_col], errors="coerce").rename(price_col)

