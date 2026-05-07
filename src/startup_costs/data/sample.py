"""Sample filtering helpers."""

from __future__ import annotations

import pandas as pd


def filter_year_month_sample(
    df: pd.DataFrame,
    years: list[int],
    months: list[int] | None = None,
) -> pd.DataFrame:
    """Return a copy filtered to configured calendar years and months.

    The function performs no imputation or timestamp modification. It only
    applies an explicit calendar mask and requires an existing DatetimeIndex.
    """
    if not isinstance(df.index, pd.DatetimeIndex):
        raise TypeError("filter_year_month_sample requires a DataFrame with a DatetimeIndex.")
    if not years:
        raise ValueError("At least one sample year must be provided.")

    mask = df.index.year.isin(years)
    if months is not None:
        if not months:
            raise ValueError("months was provided but is empty.")
        mask = mask & df.index.month.isin(months)
    filtered = df.loc[mask].copy()
    if filtered.empty:
        raise ValueError(f"Sample filter returned no rows for years={years} months={months}.")
    return filtered


def sample_from_config(df: pd.DataFrame, sample_config: dict) -> pd.DataFrame:
    """Apply the configured baseline sample filter."""
    years = sample_config.get("years")
    if years is None:
        raise KeyError("sample.years must be configured.")
    months = sample_config.get("summer_months") if sample_config.get("restrict_to_summer", False) else None
    return filter_year_month_sample(df, years=years, months=months)
