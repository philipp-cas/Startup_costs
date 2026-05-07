"""Exogenous-price aggregate gas dispatch baseline."""

from __future__ import annotations

import pandas as pd

from startup_costs.data.generation import build_flexible_generation_inputs
from startup_costs.dispatch.blockwise_dispatch import run_blockwise_dispatch
from startup_costs.dispatch.finite_horizon_dp import (
    run_finite_horizon_dp_dispatch,
    run_static_merit_order_dispatch,
    validate_dispatch_rule,
)
from startup_costs.dispatch.rolling_horizon_dp import run_rolling_horizon_dp_dispatch
from startup_costs.dispatch.rolling_startup_heuristic import run_rolling_startup_heuristic_dispatch


def run_exogenous_price_baseline(
    df: pd.DataFrame,
    must_run: pd.Series | None,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    price_col: str,
    fuel_cost_col: str,
    availability_col: str,
    observed_generation_col: str,
    startup_cost_per_mw: float,
    mso_frac: float,
    price_endogeneity_mode: str = "baseline",
    rho: pd.Series | None = None,
    use_own_quantity_impact: bool = True,
    price_floor: float | None = None,
    price_cap: float | None = None,
    dispatch_rule: str = "rolling_horizon_dp",
    initial_online_state: int = 0,
    forecast_horizon_hours: int = 24,
    discount_factor: float = 1.0,
    terminal_value: str = "zero",
    drop_last_incomplete_horizon: bool = True,
    action_price_off: pd.Series | pd.DataFrame | None = None,
    action_price_mso: pd.Series | pd.DataFrame | None = None,
    action_price_full: pd.Series | pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run the configured dispatch baseline and build aggregate comparison outputs.

    The class dispatch simulates only flexible gas generation. Must-run output is
    added back afterward solely for total-generation diagnostics.
    """
    flexible = build_flexible_generation_inputs(
        df,
        observed_generation_col=observed_generation_col,
        availability_col=availability_col,
        must_run=must_run,
    )
    rule = validate_dispatch_rule(dispatch_rule)
    common_kwargs = {
        "price": df[price_col],
        "fuel_cost": df[fuel_cost_col],
        "class_capacity": class_capacity,
        "efficiency_classes": efficiency_classes,
        "startup_cost_per_mw": startup_cost_per_mw,
        "mso_frac": mso_frac,
        "price_endogeneity_mode": price_endogeneity_mode,
        "rho": rho,
        "use_own_quantity_impact": use_own_quantity_impact,
        "price_floor": price_floor,
        "price_cap": price_cap,
    }
    if rule == "rolling_horizon_dp":
        dispatch, rule_diagnostics = run_rolling_horizon_dp_dispatch(
            **common_kwargs,
            initial_online_state=initial_online_state,
            forecast_horizon_hours=forecast_horizon_hours,
            discount_factor=discount_factor,
            terminal_value=terminal_value,
            drop_last_incomplete_horizon=drop_last_incomplete_horizon,
            action_price_off=action_price_off,
            action_price_mso=action_price_mso,
            action_price_full=action_price_full,
        )
    elif rule == "rolling_startup_heuristic":
        dispatch, rule_diagnostics = run_rolling_startup_heuristic_dispatch(
            **common_kwargs,
            initial_online_state=initial_online_state,
            forecast_horizon_hours=forecast_horizon_hours,
            discount_factor=discount_factor,
            drop_last_incomplete_horizon=drop_last_incomplete_horizon,
        )
    elif rule == "finite_horizon_dp":
        dispatch, rule_diagnostics = run_finite_horizon_dp_dispatch(
            **common_kwargs,
            initial_online_state=initial_online_state,
        )
    elif rule == "blockwise_heuristic":
        dispatch, rule_diagnostics = run_blockwise_dispatch(**common_kwargs)
        dispatch["dispatch_rule"] = rule
        if not rule_diagnostics.empty:
            rule_diagnostics["dispatch_rule"] = rule
    elif rule == "static_merit_order":
        dispatch, rule_diagnostics = run_static_merit_order_dispatch(**common_kwargs)
    else:
        raise ValueError(f"Unsupported dispatch rule: {rule}")
    comparison = build_dispatch_comparison(
        df=df,
        flexible_inputs=flexible,
        dispatch=dispatch,
        price_col=price_col,
        fuel_cost_col=fuel_cost_col,
    )
    return dispatch, rule_diagnostics, comparison


def build_dispatch_comparison(
    df: pd.DataFrame,
    flexible_inputs: pd.DataFrame,
    dispatch: pd.DataFrame,
    price_col: str,
    fuel_cost_col: str,
) -> pd.DataFrame:
    """Aggregate class dispatch to hourly flexible and total generation."""
    simulated_flexible = dispatch["power_mw"].groupby(level="DateTime").sum().rename("simulated_flexible_gas_generation")
    comparison = flexible_inputs.copy()
    comparison["price"] = df[price_col]
    comparison["fuel_cost"] = df[fuel_cost_col]
    comparison["price_endogeneity_mode"] = dispatch["price_mode"].iloc[0] if "price_mode" in dispatch else "baseline"
    comparison["dispatch_rule"] = dispatch["dispatch_rule"].iloc[0] if "dispatch_rule" in dispatch else "blockwise_heuristic"
    comparison["simulated_flexible_gas_generation"] = simulated_flexible
    comparison["simulated_total_gas_generation"] = (
        comparison["estimated_must_run_generation"] + comparison["simulated_flexible_gas_generation"]
    )
    comparison = comparison.join(_aggregate_dispatch_state_outputs(dispatch), how="left")

    # Backward-compatible alias for older plotting and sensitivity code.
    comparison["simulated_flexible_generation"] = comparison["simulated_flexible_gas_generation"]
    preferred = [
        "price",
        "fuel_cost",
        "price_endogeneity_mode",
        "dispatch_rule",
        "estimated_must_run_generation",
        "flexible_available_gas_capacity",
        "simulated_flexible_gas_generation",
        "simulated_total_gas_generation",
        "gas_online_capacity_MW",
        "gas_offline_capacity_MW",
        "gas_newly_started_capacity_MW",
        "gas_remaining_online_capacity_MW",
        "gas_shut_down_capacity_MW",
        "gas_mso_generation_MW",
        "gas_full_generation_MW",
        "gas_online_headroom_MW",
        "gas_dispatchable_capacity_MW",
        "forecast_horizon_complete",
        "used_for_calibration_objective",
        "observed_gas_generation",
        "observed_flexible_gas_generation",
        "available_gas_capacity",
        "must_run",
        "flexible_capacity",
        "observed_flexible_generation",
        "simulated_flexible_generation",
    ]
    return comparison[[column for column in preferred if column in comparison.columns]]


def _aggregate_dispatch_state_outputs(dispatch: pd.DataFrame) -> pd.DataFrame:
    """Aggregate class-level online/offline state outputs to hourly series."""
    reset = dispatch.reset_index()
    direct_columns = [
        "gas_online_capacity_MW",
        "gas_offline_capacity_MW",
        "gas_newly_started_capacity_MW",
        "gas_remaining_online_capacity_MW",
        "gas_shut_down_capacity_MW",
        "gas_mso_generation_MW",
        "gas_full_generation_MW",
        "gas_online_headroom_MW",
        "gas_dispatchable_capacity_MW",
    ]
    if set(direct_columns).issubset(reset.columns):
        aggregate = reset.groupby("DateTime")[direct_columns].sum()
        for column in ["forecast_horizon_complete", "used_for_calibration_objective"]:
            if column in reset.columns:
                aggregate[column] = reset.groupby("DateTime")[column].all().astype(bool)
        return aggregate

    capacity = reset["class_capacity"] if "class_capacity" in reset else reset["capacity_mw"]
    mso_capacity = reset["mso_capacity"] if "mso_capacity" in reset else reset["mso_capacity_mw"]
    is_online = reset["state"].isin(["ON_MSO", "ON_FULL"])
    is_offline = reset["state"] == "OFF"
    is_mso = reset["state"] == "ON_MSO"
    is_full = reset["state"] == "ON_FULL"
    startup = reset["startup"].fillna(False).astype(bool) if "startup" in reset else pd.Series(False, index=reset.index)
    shutdown = reset["shutdown"].fillna(False).astype(bool) if "shutdown" in reset else pd.Series(False, index=reset.index)
    remaining_online = is_online & ~startup
    dispatchable = is_full | is_mso
    aggregate = pd.DataFrame(
        {
            "DateTime": reset["DateTime"],
            "gas_online_capacity_MW": capacity.where(is_online, 0.0),
            "gas_offline_capacity_MW": capacity.where(is_offline, 0.0),
            "gas_newly_started_capacity_MW": capacity.where(startup, 0.0),
            "gas_remaining_online_capacity_MW": capacity.where(remaining_online, 0.0),
            "gas_shut_down_capacity_MW": capacity.where(shutdown, 0.0),
            "gas_mso_generation_MW": mso_capacity.where(is_mso, 0.0),
            "gas_full_generation_MW": capacity.where(is_full, 0.0),
            "gas_online_headroom_MW": (capacity - mso_capacity).where(is_mso, 0.0),
            "gas_dispatchable_capacity_MW": capacity.where(dispatchable, 0.0),
        }
    )
    result = aggregate.groupby("DateTime").sum()
    for column in ["forecast_horizon_complete", "used_for_calibration_objective"]:
        if column in reset.columns:
            result[column] = reset.groupby("DateTime")[column].all().astype(bool)
    return result
