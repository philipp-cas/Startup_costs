"""Weekly-minimum must-run benchmark."""

from __future__ import annotations

import logging

import pandas as pd

from startup_costs.data.loaders import check_required_columns, ensure_datetime_index

LOGGER = logging.getLogger(__name__)


def compute_weekly_minimum_must_run(
    df: pd.DataFrame,
    observed_generation_col: str,
    frequency: str = "60min",
) -> pd.Series:
    """Estimate must-run generation as the weekly minimum of observed gas generation.

    The weekly minimum is a transparent benchmark. It should not be interpreted as
    a structural estimate because observed low generation can still contain flexible
    operation.
    """
    df = ensure_datetime_index(df)
    check_required_columns(df, [observed_generation_col])

    generation = pd.to_numeric(df[observed_generation_col], errors="coerce")
    if generation.isna().any():
        LOGGER.warning(
            "Observed generation column %s contains %s missing values.",
            observed_generation_col,
            int(generation.isna().sum()),
        )

    weekly_minimum = generation.resample("7d").transform("min").clip(lower=0)
    must_run = weekly_minimum.resample(frequency).ffill().reindex(df.index)
    return must_run.rename("must_run_weekly_minimum")
