"""Data quality checks for canonical and model output datasets."""

from __future__ import annotations

import logging

import pandas as pd

from startup_costs.data.loaders import ensure_datetime_index
from startup_costs.utils.time import find_time_gaps

LOGGER = logging.getLogger(__name__)


def diagnose_time_index(df: pd.DataFrame, freq: str) -> pd.DataFrame:
    """Return diagnostics for duplicate timestamps and time gaps."""
    df = ensure_datetime_index(df)
    gaps = find_time_gaps(df.index, freq)
    diagnostics = pd.DataFrame(
        {
            "metric": ["n_rows", "n_duplicate_timestamps", "n_time_gaps"],
            "value": [len(df), int(df.index.duplicated().sum()), len(gaps)],
        }
    )
    if len(gaps):
        LOGGER.warning("Detected %s missing timestamps between %s and %s.", len(gaps), df.index.min(), df.index.max())
    if df.index.duplicated().any():
        LOGGER.warning("Detected %s duplicate timestamps.", int(df.index.duplicated().sum()))
    return diagnostics


def missing_values_by_column(df: pd.DataFrame) -> pd.DataFrame:
    """Count missing values by column."""
    return (
        df.isna()
        .sum()
        .rename("missing_values")
        .to_frame()
        .assign(share_missing=lambda x: x["missing_values"] / max(len(df), 1))
    )


def diagnose_canonical_dataset(
    df: pd.DataFrame,
    price_col: str,
    generation_col: str,
    availability_col: str,
    fuel_cost_col: str,
) -> pd.DataFrame:
    """Run basic quality checks on the canonical dataset."""
    checks = []

    if price_col in df:
        checks.append(("negative_prices", int((df[price_col] < 0).sum())))
    if availability_col in df:
        checks.append(("negative_available_capacity", int((df[availability_col] < 0).sum())))
    if generation_col in df and availability_col in df:
        checks.append(("generation_above_availability", int((df[generation_col] > df[availability_col]).sum())))
    if fuel_cost_col in df:
        checks.append(("fuel_cost_missing_or_non_positive", int((df[fuel_cost_col].isna() | (df[fuel_cost_col] <= 0)).sum())))

    result = pd.DataFrame(checks, columns=["check", "count"])
    for _, row in result.iterrows():
        if row["count"] > 0:
            LOGGER.warning("%s: %s problematic rows.", row["check"], row["count"])
    return result


def diagnose_must_run(must_run: pd.Series, availability: pd.Series) -> pd.DataFrame:
    """Check must-run estimates against available capacity."""
    aligned = pd.concat({"must_run": must_run, "availability": availability}, axis=1)
    checks = [
        ("must_run_negative", int((aligned["must_run"] < 0).sum())),
        ("must_run_above_availability", int((aligned["must_run"] > aligned["availability"]).sum())),
    ]
    result = pd.DataFrame(checks, columns=["check", "count"])
    for _, row in result.iterrows():
        if row["count"] > 0:
            LOGGER.warning("%s: %s problematic rows.", row["check"], row["count"])
    return result


def diagnose_simulated_generation(
    simulated_generation: pd.Series,
    availability: pd.Series,
    tolerance: float = 1e-6,
) -> pd.DataFrame:
    """Check whether simulated generation exceeds available capacity."""
    aligned = pd.concat({"simulated": simulated_generation, "availability": availability}, axis=1)
    count = int((aligned["simulated"] > aligned["availability"] + tolerance).sum())
    if count:
        LOGGER.warning("Simulated generation exceeds availability in %s rows.", count)
    return pd.DataFrame({"check": ["simulated_above_availability"], "count": [count]})


def baseline_diagnostics(
    comparison: pd.DataFrame,
    price_col: str = "price",
    fuel_cost_col: str = "fuel_cost",
) -> pd.DataFrame:
    """Create diagnostics for the aggregate baseline comparison dataset."""
    if not isinstance(comparison.index, pd.DatetimeIndex):
        raise TypeError("comparison must have a DatetimeIndex.")
    rows = [
        ("n_observations", len(comparison)),
        ("start", comparison.index.min()),
        ("end", comparison.index.max()),
    ]
    for column in comparison.columns:
        rows.append((f"share_missing_{column}", float(comparison[column].isna().mean())))
    if price_col in comparison:
        rows.append(("negative_prices", int((comparison[price_col] < 0).sum())))
    if fuel_cost_col in comparison:
        rows.append(("non_positive_fuel_costs", int((comparison[fuel_cost_col] <= 0).sum())))
    if {"observed_gas_generation", "available_gas_capacity"}.issubset(comparison.columns):
        rows.append(
            (
                "observed_generation_above_available_capacity",
                int((comparison["observed_gas_generation"] > comparison["available_gas_capacity"]).sum()),
            )
        )
    if "estimated_must_run_generation" in comparison:
        rows.append(("negative_estimated_must_run_generation", int((comparison["estimated_must_run_generation"] < 0).sum())))
    if {"estimated_must_run_generation", "available_gas_capacity"}.issubset(comparison.columns):
        rows.append(
            (
                "estimated_must_run_generation_above_available_capacity",
                int((comparison["estimated_must_run_generation"] > comparison["available_gas_capacity"]).sum()),
            )
        )
    if "flexible_available_gas_capacity" in comparison:
        rows.append(("flexible_available_gas_capacity_equal_zero", int((comparison["flexible_available_gas_capacity"] == 0).sum())))
        rows.append(("negative_flexible_available_gas_capacity", int((comparison["flexible_available_gas_capacity"] < 0).sum())))
    if {"simulated_flexible_gas_generation", "flexible_available_gas_capacity"}.issubset(comparison.columns):
        rows.append(
            (
                "simulated_flexible_generation_above_flexible_capacity",
                int(
                    (
                        comparison["simulated_flexible_gas_generation"]
                        > comparison["flexible_available_gas_capacity"] + 1e-6
                    ).sum()
                ),
            )
        )
    if {"simulated_total_gas_generation", "available_gas_capacity"}.issubset(comparison.columns):
        rows.append(
            (
                "simulated_generation_above_available_capacity",
                int((comparison["simulated_total_gas_generation"] > comparison["available_gas_capacity"] + 1e-6).sum()),
            )
        )
    if {
        "simulated_total_gas_generation",
        "estimated_must_run_generation",
        "simulated_flexible_gas_generation",
    }.issubset(comparison.columns):
        identity_gap = (
            comparison["simulated_total_gas_generation"]
            - comparison["estimated_must_run_generation"]
            - comparison["simulated_flexible_gas_generation"]
        ).abs()
        rows.append(("simulated_total_identity_violations", int((identity_gap > 1e-6).sum())))
    return pd.DataFrame(rows, columns=["metric", "value"])


def state_share_by_class(dispatch: pd.DataFrame) -> pd.DataFrame:
    """Compute OFF, ON_MSO, and ON_FULL state shares by efficiency class."""
    required = {"state"}
    missing = required.difference(dispatch.columns)
    if missing:
        raise KeyError(f"dispatch missing required columns: {sorted(missing)}")
    reset = dispatch.reset_index()
    counts = reset.groupby(["class_id", "state"]).size()
    shares = counts / counts.groupby(level=0).transform("sum")
    table = shares.rename("share").reset_index().pivot(index="class_id", columns="state", values="share").fillna(0)
    for state in ["OFF", "ON_MSO", "ON_FULL"]:
        if state not in table:
            table[state] = 0.0
    return table[["OFF", "ON_MSO", "ON_FULL"]].reset_index()


def dispatch_transition_diagnostics(dispatch: pd.DataFrame) -> pd.DataFrame:
    """Summarize starts and dynamic/static dispatch differences."""
    rows = []
    if "startup" in dispatch:
        rows.append(("total_starts", int(dispatch["startup"].fillna(False).astype(bool).sum())))
    if {"state", "pi_mso_eur"}.issubset(dispatch.columns):
        rows.append(("on_mso_with_negative_current_profit", int(((dispatch["state"] == "ON_MSO") & (dispatch["pi_mso_eur"] < 0)).sum())))
    if "differs_from_static_merit_order" in dispatch:
        rows.append(
            (
                "hours_class_pairs_differs_from_static_merit_order",
                int(dispatch["differs_from_static_merit_order"].fillna(False).astype(bool).sum()),
            )
        )
    if {"startup", "class_id"}.issubset(dispatch.reset_index().columns):
        starts = dispatch.reset_index().groupby("class_id")["startup"].sum()
        rows.append(("classes_with_at_least_one_start", int((starts > 0).sum())))
    return pd.DataFrame(rows, columns=["metric", "value"])
