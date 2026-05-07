"""Fuel and CO2 cost proxy helpers."""

from __future__ import annotations

import pandas as pd

from startup_costs.data.loaders import check_required_columns, ensure_datetime_index


def select_fuel_cost_series(df: pd.DataFrame, fuel_cost_col: str) -> pd.Series:
    """Return the configured fuel plus CO2 cost proxy series."""
    df = ensure_datetime_index(df)
    check_required_columns(df, [fuel_cost_col])
    return pd.to_numeric(df[fuel_cost_col], errors="coerce").rename(fuel_cost_col)

