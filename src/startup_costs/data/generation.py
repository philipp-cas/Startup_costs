"""Generation data helpers."""

from __future__ import annotations

import logging

import pandas as pd

from startup_costs.data.loaders import check_required_columns, ensure_datetime_index

LOGGER = logging.getLogger(__name__)


def select_generation_series(df: pd.DataFrame, generation_col: str) -> pd.Series:
    """Return observed gas generation."""
    df = ensure_datetime_index(df)
    check_required_columns(df, [generation_col])
    return pd.to_numeric(df[generation_col], errors="coerce").rename(generation_col)


def flexible_generation(observed_generation: pd.Series, must_run: pd.Series) -> pd.Series:
    """Compute observed flexible gas generation net of must-run, clipped at zero."""
    aligned = pd.concat({"observed": observed_generation, "must_run": must_run}, axis=1)
    return (aligned["observed"] - aligned["must_run"]).clip(lower=0).rename("observed_flexible_gas_generation")


def build_flexible_generation_inputs(
    df: pd.DataFrame,
    observed_generation_col: str,
    availability_col: str,
    must_run: pd.Series | None = None,
) -> pd.DataFrame:
    """Build observed flexible generation and flexible capacity series.

    Must-run generation is interpreted as non-flexible output that is not
    primarily driven by electricity prices. The synthetic efficiency classes are
    intended to represent only the flexible, price-driven part of gas
    generation. Therefore, must-run is subtracted before allocating capacity to
    the classes and added back only for total-generation diagnostics.

    If no must-run estimate is supplied, zero must-run is used with a warning so
    the assumption is visible in logs and outputs. Must-run is never distributed
    across synthetic efficiency classes.
    """
    df = ensure_datetime_index(df)
    check_required_columns(df, [observed_generation_col, availability_col])

    observed = pd.to_numeric(df[observed_generation_col], errors="coerce")
    availability = pd.to_numeric(df[availability_col], errors="coerce")
    if must_run is None:
        LOGGER.warning("No must-run series supplied. Using zero must-run for the baseline dispatch.")
        must_run_aligned = pd.Series(0.0, index=df.index, name="estimated_must_run_generation")
    else:
        must_run_aligned = pd.to_numeric(must_run.reindex(df.index), errors="coerce").fillna(0)
        negative_must_run = int((must_run_aligned < 0).sum())
        if negative_must_run:
            LOGGER.warning("Estimated must-run generation is negative in %s rows; clipping to zero.", negative_must_run)
        must_run_aligned = must_run_aligned.clip(lower=0).rename("estimated_must_run_generation")

    must_run_above_availability = int((must_run_aligned > availability).sum())
    if must_run_above_availability:
        LOGGER.warning(
            "Estimated must-run generation exceeds available gas capacity in %s rows; "
            "flexible_available_gas_capacity is clipped at zero.",
            must_run_above_availability,
        )

    result = pd.DataFrame(index=df.index)
    result["observed_gas_generation"] = observed
    result["available_gas_capacity"] = availability
    result["estimated_must_run_generation"] = must_run_aligned
    result["observed_flexible_gas_generation"] = (observed - must_run_aligned).clip(lower=0)
    result["flexible_available_gas_capacity"] = (availability - must_run_aligned).clip(lower=0)

    # Backward-compatible aliases for older scripts. New code should use the
    # explicit names above.
    result["must_run"] = result["estimated_must_run_generation"]
    result["observed_flexible_generation"] = result["observed_flexible_gas_generation"]
    result["flexible_capacity"] = result["flexible_available_gas_capacity"]
    return result
