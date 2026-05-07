"""Mismatch metrics for observed and simulated gas generation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from startup_costs.utils.time import infer_step_hours


def generation_error_metrics(observed: pd.Series, simulated: pd.Series) -> dict[str, float]:
    """Compute generation mismatch metrics between observed and simulated series.

    `under_MWh` is the energy volume by which the model underestimates observed
    generation. `over_MWh` is the energy volume by which the model overestimates
    observed generation. Their sum is the absolute MWh mismatch.
    """
    aligned = pd.concat({"observed": observed, "simulated": simulated}, axis=1).dropna()
    if aligned.empty:
        raise ValueError("No overlapping non-missing observations for mismatch metrics.")
    dt_h = infer_step_hours(pd.DatetimeIndex(aligned.index))
    error = aligned["simulated"] - aligned["observed"]
    abs_error = error.abs()
    observed_total = float((aligned["observed"] * dt_h).sum())
    sse = float(error.pow(2).sum())
    rmse = float(np.sqrt(error.pow(2).mean()))
    mae = float(abs_error.mean())
    mean_observed = float(aligned["observed"].mean())
    under_mwh = float((aligned["observed"] - aligned["simulated"]).clip(lower=0).sum() * dt_h)
    over_mwh = float((aligned["simulated"] - aligned["observed"]).clip(lower=0).sum() * dt_h)

    return {
        "SSE": sse,
        "RMSE": rmse,
        "nrmse": float(rmse / mean_observed) if mean_observed > 0 else np.nan,
        "MAE": mae,
        "bias": float(error.mean()),
        "over_MWh": over_mwh,
        "under_MWh": under_mwh,
        "total_abs_MWh": over_mwh + under_mwh,
        "generation_mae": mae,
        "generation_rmse": rmse,
        "over_mwh": over_mwh,
        "under_mwh": under_mwh,
        "total_abs_mwh": over_mwh + under_mwh,
        "normalized_total_abs_mwh": float(abs_error.sum() * dt_h / observed_total) if observed_total > 0 else np.nan,
    }


def count_starts(dispatch: pd.DataFrame) -> int:
    """Count OFF-to-online transitions across classes."""
    reset = dispatch.reset_index().sort_values(["class_id", "DateTime"])
    reset["is_online"] = reset["state"].isin(["ON_MSO", "ON_FULL"])
    previous = reset.groupby("class_id")["is_online"].shift(fill_value=False)
    starts = reset["is_online"] & ~previous
    return int(starts.sum())
