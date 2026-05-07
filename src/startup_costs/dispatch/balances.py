"""Hourly dispatch accounting and summaries."""

from __future__ import annotations

import pandas as pd

from startup_costs.utils.time import infer_step_hours


def build_hourly_balance(dispatch: pd.DataFrame) -> pd.DataFrame:
    """Compute energy, revenue, variable cost, and margin by class and state."""
    required = {"state", "power_mw", "price", "mc_full", "mc_mso"}
    missing = required.difference(dispatch.columns)
    if missing:
        raise KeyError(f"dispatch missing required columns: {sorted(missing)}")

    if isinstance(dispatch.index, pd.MultiIndex):
        time_index = dispatch.index.get_level_values("DateTime")
    else:
        time_index = dispatch.index
    dt_h = infer_step_hours(pd.DatetimeIndex(time_index.unique()).sort_values())

    balance = dispatch.copy()
    balance["energy_mwh"] = balance["power_mw"] * dt_h
    balance["mc_used"] = balance["mc_full"].where(balance["state"] == "ON_FULL", balance["mc_mso"])
    balance["mc_used"] = balance["mc_used"].where(balance["state"] != "OFF", 0.0)
    balance["revenue_eur"] = balance["price"] * balance["energy_mwh"]
    balance["variable_cost_eur"] = balance["mc_used"] * balance["energy_mwh"]
    balance["margin_eur"] = balance["revenue_eur"] - balance["variable_cost_eur"]
    return balance


def summarize_balance(balance: pd.DataFrame) -> pd.DataFrame:
    """Summarize dispatch balance by class and state."""
    reset = balance.reset_index()
    group_cols = ["class_id", "state"]
    return (
        reset.groupby(group_cols, dropna=False)
        .agg(
            hours=("state", "size"),
            energy_mwh=("energy_mwh", "sum"),
            revenue_eur=("revenue_eur", "sum"),
            variable_cost_eur=("variable_cost_eur", "sum"),
            margin_eur=("margin_eur", "sum"),
        )
        .reset_index()
    )

