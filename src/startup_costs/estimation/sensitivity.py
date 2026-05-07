"""Start-up cost sensitivity routines."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from startup_costs.dispatch.blockwise_dispatch import _contiguous_true_blocks
from startup_costs.dispatch.contribution_margins import compute_action_prices, compute_mc_full, compute_mc_mso
from startup_costs.dispatch.finite_horizon_dp import (
    run_finite_horizon_dp_dispatch,
    run_static_merit_order_dispatch,
    validate_dispatch_rule,
)
from startup_costs.dispatch.rolling_horizon_dp import run_rolling_horizon_dp_dispatch
from startup_costs.dispatch.rolling_startup_heuristic import run_rolling_startup_heuristic_dispatch
from startup_costs.estimation.loss_functions import generation_error_metrics
from startup_costs.fundamental.price_modes import validate_price_endogeneity_mode
from startup_costs.plotting.mismatch_plots import plot_mismatch_sensitivity
from startup_costs.utils.time import infer_step_hours

LOGGER = logging.getLogger(__name__)


def run_startup_cost_sensitivity(
    price: pd.Series,
    fuel_cost: pd.Series,
    observed_flexible_generation: pd.Series,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    startup_cost_grid: list[float],
    mso_frac: float,
    price_endogeneity_mode: str = "baseline",
    rho: pd.Series | None = None,
    rho_mode: str | None = None,
    rho_constant: float | None = None,
    use_own_quantity_impact: bool = True,
    price_floor: float | None = None,
    price_cap: float | None = None,
    dispatch_rule: str = "rolling_horizon_dp",
    initial_online_state: int = 0,
    forecast_horizon_hours: int = 24,
    discount_factor: float = 1.0,
    terminal_value: str = "zero",
    drop_last_incomplete_horizon: bool = True,
    table_output_path: str | Path | None = None,
    figure_output_path: str | Path | None = None,
) -> pd.DataFrame:
    """Run the selected dispatch rule over a start-up-cost grid.

    The configured dispatch rule determines whether each grid point is evaluated
    with the preferred rolling start-up heuristic, the ex-post finite-horizon DP
    benchmark, the blockwise heuristic, or the static merit-order benchmark.
    Metrics are always computed against observed flexible gas generation.
    """
    price_mode = validate_price_endogeneity_mode(price_endogeneity_mode)
    if price_mode == "fixed_point":
        raise NotImplementedError("fixed_point sensitivity requires the future ParFUM iteration workflow.")
    rule = validate_dispatch_rule(dispatch_rule)
    if rule != "blockwise_heuristic":
        return _run_dispatch_sensitivity_by_simulation(
            price=price,
            fuel_cost=fuel_cost,
            observed_flexible_generation=observed_flexible_generation,
            class_capacity=class_capacity,
            efficiency_classes=efficiency_classes,
            startup_cost_grid=startup_cost_grid,
            mso_frac=mso_frac,
            price_mode=price_mode,
            rho=rho,
            rho_mode=rho_mode,
            rho_constant=rho_constant,
            use_own_quantity_impact=use_own_quantity_impact,
            price_floor=price_floor,
            price_cap=price_cap,
            dispatch_rule=rule,
            initial_online_state=initial_online_state,
            forecast_horizon_hours=forecast_horizon_hours,
            discount_factor=discount_factor,
            terminal_value=terminal_value,
            drop_last_incomplete_horizon=drop_last_incomplete_horizon,
            table_output_path=table_output_path,
            figure_output_path=figure_output_path,
        )

    index = price.index.intersection(fuel_cost.index).sort_values()
    dt_h = infer_step_hours(index)
    price = price.reindex(index)
    fuel_cost = fuel_cost.reindex(index)
    capacity_wide = class_capacity["class_capacity_mw"].unstack("class_id").reindex(index).fillna(0)

    base_full_generation = pd.Series(0.0, index=index)
    candidate_blocks: list[dict[str, object]] = []

    for _, class_row in efficiency_classes.sort_values("class_order").iterrows():
        class_id = class_row["class_id"]
        capacity = capacity_wide[class_id].clip(lower=0)
        mc_full = compute_mc_full(fuel_cost, float(class_row["eta_full"]))
        mc_mso = compute_mc_mso(fuel_cost, float(class_row["eta_mso"]))
        mso_mw = capacity * mso_frac
        action_prices = compute_action_prices(
            base_price=price,
            rho=rho,
            class_capacity=capacity,
            mso_capacity=mso_mw,
            mode=price_mode,
            use_own_quantity_impact=use_own_quantity_impact,
            price_floor=price_floor,
            price_cap=price_cap,
        )

        full_profitable = (action_prices["price_full"] >= mc_full) & (capacity > 0)
        base_full_generation = base_full_generation.add(capacity.where(full_profitable, 0.0), fill_value=0.0)

        low_profit = (~full_profitable) & (capacity > 0) & price.notna() & mc_full.notna()
        for block_index in _contiguous_true_blocks(low_profit):
            loss_per_mwh = (mc_mso.loc[block_index] - action_prices.loc[block_index, "price_mso"]).clip(lower=0)
            candidate_blocks.append(
                {
                    "block_index": block_index,
                    "mso_mw": mso_mw.loc[block_index],
                    "loss_mso_eur": float((loss_per_mwh * mso_mw.loc[block_index] * dt_h).sum()),
                    "class_capacity_at_block_start": float(capacity.loc[block_index[0]]),
                }
            )

    rows = []
    for startup_cost in startup_cost_grid:
        simulated = base_full_generation.copy()
        for block in candidate_blocks:
            startup_total = startup_cost * float(block["class_capacity_at_block_start"])
            if float(block["loss_mso_eur"]) < startup_total:
                simulated.loc[block["block_index"]] = simulated.loc[block["block_index"]].add(block["mso_mw"], fill_value=0.0)
        simulated = simulated.rename("simulated_flexible_generation")
        metrics = generation_error_metrics(observed_flexible_generation, simulated)
        _drop_metric_aliases(metrics)
        metrics["startup_cost_per_mw"] = startup_cost
        metrics["price_endogeneity_mode"] = price_mode
        metrics["dispatch_rule"] = rule
        metrics["rho_mode"] = rho_mode
        metrics["rho_constant"] = rho_constant
        metrics["use_own_quantity_impact"] = use_own_quantity_impact
        rows.append(metrics)
        LOGGER.info("Sensitivity startup_cost_per_mw=%s RMSE=%.2f SSE=%.2f", startup_cost, metrics["RMSE"], metrics["SSE"])

    result = pd.DataFrame(rows).sort_values("startup_cost_per_mw")
    preferred_columns = [
        "startup_cost_per_mw",
        "price_endogeneity_mode",
        "dispatch_rule",
        "rho_mode",
        "rho_constant",
        "use_own_quantity_impact",
        "SSE",
        "RMSE",
        "nrmse",
        "MAE",
        "bias",
        "over_MWh",
        "under_MWh",
        "total_abs_MWh",
    ]
    result = result[[column for column in preferred_columns if column in result.columns] + [column for column in result.columns if column not in preferred_columns]]
    if table_output_path is not None:
        path = Path(table_output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        result.to_csv(path, index=False)
        LOGGER.info("Saved sensitivity table to %s.", path)
    if figure_output_path is not None and not result.empty:
        plot_mismatch_sensitivity(result, figure_output_path)
    return result


def _run_dispatch_sensitivity_by_simulation(
    price: pd.Series,
    fuel_cost: pd.Series,
    observed_flexible_generation: pd.Series,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    startup_cost_grid: list[float],
    mso_frac: float,
    price_mode: str,
    rho: pd.Series | None,
    rho_mode: str | None,
    rho_constant: float | None,
    use_own_quantity_impact: bool,
    price_floor: float | None,
    price_cap: float | None,
    dispatch_rule: str,
    initial_online_state: int,
    forecast_horizon_hours: int,
    discount_factor: float,
    terminal_value: str,
    drop_last_incomplete_horizon: bool,
    table_output_path: str | Path | None,
    figure_output_path: str | Path | None,
) -> pd.DataFrame:
    """Run grid search by fully simulating the selected dispatch rule."""
    rows = []
    for startup_cost in startup_cost_grid:
        if dispatch_rule == "rolling_horizon_dp":
            dispatch, diagnostics = run_rolling_horizon_dp_dispatch(
                price=price,
                fuel_cost=fuel_cost,
                class_capacity=class_capacity,
                efficiency_classes=efficiency_classes,
                startup_cost_per_mw=startup_cost,
                mso_frac=mso_frac,
                forecast_horizon_hours=forecast_horizon_hours,
                discount_factor=discount_factor,
                terminal_value=terminal_value,
                drop_last_incomplete_horizon=drop_last_incomplete_horizon,
                initial_online_state=initial_online_state,
                price_endogeneity_mode=price_mode,
                rho=rho,
                use_own_quantity_impact=use_own_quantity_impact,
                price_floor=price_floor,
                price_cap=price_cap,
            )
        elif dispatch_rule == "rolling_startup_heuristic":
            dispatch, diagnostics = run_rolling_startup_heuristic_dispatch(
                price=price,
                fuel_cost=fuel_cost,
                class_capacity=class_capacity,
                efficiency_classes=efficiency_classes,
                startup_cost_per_mw=startup_cost,
                mso_frac=mso_frac,
                forecast_horizon_hours=forecast_horizon_hours,
                discount_factor=discount_factor,
                drop_last_incomplete_horizon=drop_last_incomplete_horizon,
                initial_online_state=initial_online_state,
                price_endogeneity_mode=price_mode,
                rho=rho,
                use_own_quantity_impact=use_own_quantity_impact,
                price_floor=price_floor,
                price_cap=price_cap,
            )
        elif dispatch_rule == "finite_horizon_dp":
            dispatch, diagnostics = run_finite_horizon_dp_dispatch(
                price=price,
                fuel_cost=fuel_cost,
                class_capacity=class_capacity,
                efficiency_classes=efficiency_classes,
                startup_cost_per_mw=startup_cost,
                mso_frac=mso_frac,
                initial_online_state=initial_online_state,
                price_endogeneity_mode=price_mode,
                rho=rho,
                use_own_quantity_impact=use_own_quantity_impact,
                price_floor=price_floor,
                price_cap=price_cap,
            )
        elif dispatch_rule == "static_merit_order":
            dispatch, diagnostics = run_static_merit_order_dispatch(
                price=price,
                fuel_cost=fuel_cost,
                class_capacity=class_capacity,
                efficiency_classes=efficiency_classes,
                startup_cost_per_mw=startup_cost,
                mso_frac=mso_frac,
                price_endogeneity_mode=price_mode,
                rho=rho,
                use_own_quantity_impact=use_own_quantity_impact,
                price_floor=price_floor,
                price_cap=price_cap,
            )
        else:
            raise ValueError(f"Unsupported dispatch_rule for simulation sensitivity: {dispatch_rule}")

        simulated = dispatch["power_mw"].groupby(level="DateTime").sum().rename("simulated_flexible_generation")
        metric_index = _calibration_metric_index(
            dispatch=dispatch,
            observed=observed_flexible_generation,
            simulated=simulated,
            dispatch_rule=dispatch_rule,
            drop_last_incomplete_horizon=drop_last_incomplete_horizon,
        )
        metrics = generation_error_metrics(
            observed_flexible_generation.reindex(metric_index),
            simulated.reindex(metric_index),
        )
        _drop_metric_aliases(metrics)
        metrics["startup_cost_per_mw"] = startup_cost
        metrics["price_endogeneity_mode"] = price_mode
        metrics["dispatch_rule"] = dispatch_rule
        metrics["rho_mode"] = rho_mode
        metrics["rho_constant"] = rho_constant
        metrics["use_own_quantity_impact"] = use_own_quantity_impact
        metrics["n_metric_hours"] = int(len(metric_index))
        metrics["n_hours_excluded_incomplete_horizon"] = int(
            len(observed_flexible_generation.index.intersection(simulated.index)) - len(metric_index)
        )
        metrics["total_starts"] = int(dispatch["startup"].fillna(False).astype(bool).sum()) if "startup" in dispatch else 0
        metrics["total_shutdowns"] = int(dispatch["shutdown"].fillna(False).astype(bool).sum()) if "shutdown" in dispatch else 0
        state_shares = dispatch["state"].value_counts(normalize=True)
        metrics["OFF_share"] = float(state_shares.get("OFF", 0.0))
        metrics["ON_MSO_share"] = float(state_shares.get("ON_MSO", 0.0))
        metrics["ON_FULL_share"] = float(state_shares.get("ON_FULL", 0.0))
        for source_column, metric_name in [
            ("gas_online_capacity_MW", "avg_online_capacity_MW"),
            ("gas_offline_capacity_MW", "avg_offline_capacity_MW"),
            ("gas_mso_generation_MW", "avg_mso_generation_MW"),
            ("gas_full_generation_MW", "avg_full_generation_MW"),
        ]:
            if source_column in dispatch.columns:
                metrics[metric_name] = float(dispatch[source_column].groupby(level="DateTime").sum().mean())
        metrics["on_mso_with_negative_current_profit"] = int(
            ((dispatch["state"] == "ON_MSO") & (dispatch.get("pi_mso_eur", 0) < 0)).sum()
        )
        if "differs_from_static_merit_order" in dispatch:
            metrics["hours_class_pairs_differs_from_static_merit_order"] = int(
                dispatch["differs_from_static_merit_order"].fillna(False).astype(bool).sum()
            )
        if not diagnostics.empty:
            metrics["classes_with_starts"] = int((diagnostics.get("n_starts", pd.Series(dtype=float)) > 0).sum())
        rows.append(metrics)
        LOGGER.info("Sensitivity %s startup_cost_per_mw=%s RMSE=%.2f SSE=%.2f", dispatch_rule, startup_cost, metrics["RMSE"], metrics["SSE"])

    result = pd.DataFrame(rows).sort_values("startup_cost_per_mw")
    preferred_columns = [
        "startup_cost_per_mw",
        "price_endogeneity_mode",
        "dispatch_rule",
        "rho_mode",
        "rho_constant",
        "use_own_quantity_impact",
        "SSE",
        "RMSE",
        "nrmse",
        "MAE",
        "bias",
        "over_MWh",
        "under_MWh",
        "total_abs_MWh",
        "total_starts",
        "total_shutdowns",
        "OFF_share",
        "ON_MSO_share",
        "ON_FULL_share",
        "avg_online_capacity_MW",
        "avg_offline_capacity_MW",
        "avg_mso_generation_MW",
        "avg_full_generation_MW",
        "classes_with_starts",
        "on_mso_with_negative_current_profit",
        "hours_class_pairs_differs_from_static_merit_order",
    ]
    result = result[[column for column in preferred_columns if column in result.columns] + [column for column in result.columns if column not in preferred_columns]]
    if table_output_path is not None:
        path = Path(table_output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        result.to_csv(path, index=False)
        LOGGER.info("Saved sensitivity table to %s.", path)
    if figure_output_path is not None and not result.empty:
        plot_mismatch_sensitivity(result, figure_output_path)
    return result


def _calibration_metric_index(
    dispatch: pd.DataFrame,
    observed: pd.Series,
    simulated: pd.Series,
    dispatch_rule: str,
    drop_last_incomplete_horizon: bool,
) -> pd.DatetimeIndex:
    """Return timestamps used for calibration metrics.

    For rolling-horizon rules, `drop_last_incomplete_horizon=True` means the
    final hours without a complete H-hour look-ahead are excluded from the
    objective. Dispatch is still simulated for those hours so diagnostics remain
    inspectable.
    """
    index = observed.index.intersection(simulated.index).sort_values()
    if (
        dispatch_rule not in {"rolling_horizon_dp", "rolling_startup_heuristic"}
        or not drop_last_incomplete_horizon
        or "used_for_calibration_objective" not in dispatch.columns
    ):
        return pd.DatetimeIndex(index)

    usable = dispatch["used_for_calibration_objective"].groupby(level="DateTime").all()
    usable_index = usable.index[usable.to_numpy(dtype=bool)]
    return pd.DatetimeIndex(index.intersection(usable_index).sort_values())


def _drop_metric_aliases(metrics: dict[str, float]) -> None:
    """Remove lowercase duplicate aliases from sensitivity CSV outputs."""
    for key in ["generation_mae", "generation_rmse", "over_mwh", "under_mwh", "total_abs_mwh"]:
        metrics.pop(key, None)


def select_best_startup_costs(sensitivity: pd.DataFrame, primary_objective: str = "rmse") -> pd.DataFrame:
    """Select best grid values by the primary objective and diagnostic metrics."""
    required = {"startup_cost_per_mw", "RMSE", "nrmse", "SSE", "MAE", "total_abs_MWh"}
    missing = required.difference(sensitivity.columns)
    if missing:
        raise KeyError(f"sensitivity table missing columns: {sorted(missing)}")
    rows = []
    primary_column = _objective_to_column(primary_objective)
    if primary_column not in sensitivity.columns:
        raise KeyError(f"Configured primary objective {primary_objective!r} maps to missing column {primary_column!r}.")
    primary = sensitivity.loc[sensitivity[primary_column].idxmin()].copy()
    primary["selection_metric"] = f"best_primary_{primary_objective}"
    primary["primary_objective"] = primary_objective
    rows.append(primary)
    for metric in ["RMSE", "nrmse", "SSE", "MAE", "total_abs_MWh"]:
        row = sensitivity.loc[sensitivity[metric].idxmin()].copy()
        row["selection_metric"] = metric
        row["primary_objective"] = primary_objective
        rows.append(row)
    return pd.DataFrame(rows)


def _objective_to_column(objective: str) -> str:
    normalized = str(objective).strip().lower()
    mapping = {
        "rmse": "RMSE",
        "sse": "SSE",
        "mae": "MAE",
        "total_abs_mwh": "total_abs_MWh",
        "total_abs_MWh": "total_abs_MWh",
        "nrmse": "nrmse",
    }
    if normalized not in mapping:
        raise ValueError(f"Unsupported primary objective {objective!r}. Supported: {sorted(mapping)}")
    return mapping[normalized]
