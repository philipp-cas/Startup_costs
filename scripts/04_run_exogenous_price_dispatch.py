from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import argparse
import pandas as pd

from startup_costs.config import load_config
from startup_costs.data.sample import sample_from_config
from startup_costs.data.validation import baseline_diagnostics, dispatch_transition_diagnostics, state_share_by_class
from startup_costs.development import (
    add_development_arguments,
    apply_smoke_test_overrides,
    diagnostic_csv,
    figure_path,
    log_run_context,
    processed_csv,
    table_csv,
)
from startup_costs.dispatch.balances import build_hourly_balance, summarize_balance
from startup_costs.dispatch.baseline import run_exogenous_price_baseline
from startup_costs.dispatch.contribution_margins import compute_threshold_prices
from startup_costs.estimation.loss_functions import generation_error_metrics
from startup_costs.fundamental.price_feedback import build_rho_series
from startup_costs.fundamental.price_modes import fail_if_fixed_point_selected, get_price_endogeneity_mode
from startup_costs.logging_utils import setup_logging
from startup_costs.paths import ensure_project_directories, get_project_paths
from startup_costs.plotting.dispatch_plots import (
    plot_block_economics,
    plot_hours_share,
    plot_observed_vs_simulated,
    plot_price_thresholds,
    plot_state_heatmap,
)
from startup_costs.plotting.diagnostics_plots import plot_action_prices_for_class, plot_rho_distribution, plot_rho_series


def main() -> None:
    parser = add_development_arguments(argparse.ArgumentParser())
    args = parser.parse_args()
    config = apply_smoke_test_overrides(load_config(), args.smoke_test)
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "04_run_exogenous_price_dispatch.log", logger_name="04_dispatch")
    logger.info("Selected price_endogeneity_mode: %s", get_price_endogeneity_mode(config))
    logger.info("Selected dispatch.rule: %s", config.get("dispatch", {}).get("rule", "rolling_horizon_dp"))
    if get_price_endogeneity_mode(config) == "fixed_point":
        logger.info("fixed_point settings: %s", config.get("methodology", {}).get("fixed_point", {}))
    fail_if_fixed_point_selected(config)

    dataset = pd.read_csv(processed_csv(paths, "canonical_dataset", args.smoke_test), parse_dates=["DateTime"]).set_index("DateTime")
    must_run = pd.read_csv(processed_csv(paths, "must_run", args.smoke_test), parse_dates=["DateTime"]).set_index("DateTime")
    efficiency_classes = pd.read_csv(processed_csv(paths, "efficiency_classes", args.smoke_test))
    class_capacity = pd.read_csv(processed_csv(paths, "class_capacity", args.smoke_test), parse_dates=["DateTime"]).set_index(["DateTime", "class_id"])

    dataset_sample = sample_from_config(dataset, config["sample"])
    must_run_sample = must_run["must_run_preferred"].reindex(dataset_sample.index)
    class_capacity_sample = class_capacity.loc[class_capacity.index.get_level_values("DateTime").isin(dataset_sample.index)]

    dispatch_config = config["dispatch"]
    fleet_config = config["fleet"]
    price_mode = get_price_endogeneity_mode(config)
    local_config = config.get("methodology", {}).get("local_price_impact", {})
    rho = build_rho_series(dataset_sample.index, config) if price_mode == "local_price_impact" else None
    if price_mode == "local_price_impact":
        logger.info("local_price_impact settings: %s", local_config)
    log_run_context(
        logger,
        "04_run_exogenous_price_dispatch",
        args.smoke_test,
        n_timestamps=len(dataset_sample),
        n_classes=len(efficiency_classes),
        expected_dispatch_runs=1,
    )
    dispatch, rule_diagnostics, comparison = run_exogenous_price_baseline(
        df=dataset_sample,
        must_run=must_run_sample,
        class_capacity=class_capacity_sample,
        efficiency_classes=efficiency_classes,
        price_col=dispatch_config.get("price_col", "da_price"),
        fuel_cost_col=dispatch_config.get("fuel_cost_col", "gas_mc"),
        availability_col=dispatch_config.get("availability_col", "gas_avail"),
        observed_generation_col=dispatch_config.get("observed_generation_col", "gas_act"),
        startup_cost_per_mw=dispatch_config.get("startup_cost_per_mw", 200.0),
        mso_frac=fleet_config.get("mso_frac", 0.30),
        price_endogeneity_mode=price_mode,
        rho=rho,
        use_own_quantity_impact=local_config.get("use_own_quantity_impact", True),
        price_floor=local_config.get("price_floor"),
        price_cap=local_config.get("price_cap"),
        dispatch_rule=dispatch_config.get("rule", "rolling_horizon_dp"),
        initial_online_state=int(dispatch_config.get("initial_online_state", 0)),
        forecast_horizon_hours=int(dispatch_config.get("forecast_horizon_hours", 24)),
        discount_factor=float(dispatch_config.get("discount_factor", 1.0)),
        terminal_value=dispatch_config.get("terminal_value", "zero"),
        drop_last_incomplete_horizon=bool(dispatch_config.get("drop_last_incomplete_horizon", True)),
    )

    balance = build_hourly_balance(dispatch)
    metric_comparison = _comparison_for_metrics(comparison, dispatch_config)
    flexible_metrics = pd.DataFrame(
        [generation_error_metrics(metric_comparison["observed_flexible_gas_generation"], metric_comparison["simulated_flexible_gas_generation"])]
    )
    total_metrics = pd.DataFrame(
        [generation_error_metrics(metric_comparison["observed_gas_generation"], metric_comparison["simulated_total_gas_generation"])]
    )
    flexible_metrics.insert(0, "comparison", "flexible_generation")
    total_metrics.insert(0, "comparison", "total_gas_generation")
    metrics = pd.concat([flexible_metrics, total_metrics], ignore_index=True)

    dispatch.to_csv(processed_csv(paths, "dispatch", args.smoke_test))
    rule_diagnostics.to_csv(processed_csv(paths, "dispatch_rule_diagnostics", args.smoke_test), index=False)
    if dispatch_config.get("rule", "rolling_horizon_dp") == "finite_horizon_dp":
        rule_diagnostics.to_csv(processed_csv(paths, "dp_value_diagnostics", args.smoke_test), index=False)
    block_economics_path = processed_csv(paths, "block_economics", args.smoke_test)
    if dispatch_config.get("rule") == "blockwise_heuristic":
        rule_diagnostics.to_csv(block_economics_path, index=False)
    elif block_economics_path.exists():
        try:
            block_economics_path.unlink()
        except PermissionError:
            logger.warning("Could not remove stale non-blockwise diagnostics file: %s", block_economics_path)
    comparison.to_csv(processed_csv(paths, "dispatch_comparison", args.smoke_test), index_label="DateTime")
    comparison_table_name = "dispatch_comparison_2023_2025_summer_smoke" if args.smoke_test else "dispatch_comparison_2023_2025_summer"
    comparison.to_csv(table_csv(paths, comparison_table_name, False), index_label="DateTime")
    balance.to_csv(processed_csv(paths, "hourly_balance", args.smoke_test))
    summarize_balance(balance).to_csv(table_csv(paths, "dispatch_balance_summary", args.smoke_test), index=False)
    metrics.to_csv(table_csv(paths, "dispatch_quantity_metrics", args.smoke_test), index=False)
    baseline_diagnostics(comparison).to_csv(diagnostic_csv(paths, "baseline_sample_diagnostics", args.smoke_test), index=False)
    state_share_by_class(dispatch).to_csv(diagnostic_csv(paths, "state_shares_by_class", args.smoke_test), index=False)
    dispatch_transition_diagnostics(dispatch).to_csv(
        diagnostic_csv(paths, "dispatch_transition_diagnostics", args.smoke_test),
        index=False,
    )
    if rho is not None:
        rho.to_frame().to_csv(processed_csv(paths, f"rho_series_{price_mode}", args.smoke_test), index_label="DateTime")
        plot_rho_series(rho, figure_path(paths, f"rho_series_{price_mode}", args.smoke_test))
        plot_rho_distribution(rho, figure_path(paths, f"rho_distribution_{price_mode}", args.smoke_test))
        selected_class = efficiency_classes.sort_values("eta_full").iloc[len(efficiency_classes) // 2]["class_id"]
        plot_action_prices_for_class(
            dispatch,
            selected_class,
            figure_path(paths, f"action_prices_{price_mode}_{selected_class}", args.smoke_test),
        )
        if float(rho.abs().max()) <= 1e-12:
            _, _, baseline_comparison = run_exogenous_price_baseline(
                df=dataset_sample,
                must_run=must_run_sample,
                class_capacity=class_capacity_sample,
                efficiency_classes=efficiency_classes,
                price_col=dispatch_config.get("price_col", "da_price"),
                fuel_cost_col=dispatch_config.get("fuel_cost_col", "gas_mc"),
                availability_col=dispatch_config.get("availability_col", "gas_avail"),
                observed_generation_col=dispatch_config.get("observed_generation_col", "gas_act"),
                startup_cost_per_mw=dispatch_config.get("startup_cost_per_mw", 200.0),
                mso_frac=fleet_config.get("mso_frac", 0.30),
                price_endogeneity_mode="baseline",
            )
            max_gap = (
                comparison["simulated_flexible_gas_generation"]
                - baseline_comparison["simulated_flexible_gas_generation"]
            ).abs().max()
            pd.DataFrame(
                [{"check": "local_price_impact_rho_zero_matches_baseline", "max_abs_mw_gap": float(max_gap)}]
            ).to_csv(diagnostic_csv(paths, "rho_zero_equivalence_check", args.smoke_test), index=False)

    plot_observed_vs_simulated(
        comparison["observed_flexible_gas_generation"],
        comparison["simulated_flexible_gas_generation"],
        figure_path(paths, "observed_vs_simulated_flexible_generation", args.smoke_test),
        title="Observed vs simulated flexible gas generation",
    )
    plot_observed_vs_simulated(
        comparison["observed_gas_generation"],
        comparison["simulated_total_gas_generation"],
        figure_path(paths, "observed_vs_simulated_total_generation", args.smoke_test),
        title="Observed vs simulated total gas generation",
    )
    first_week = comparison.index[comparison.index < comparison.index.min() + pd.Timedelta(days=7)]
    if len(first_week):
        plot_state_heatmap(
            dispatch.loc[dispatch.index.get_level_values("DateTime").isin(first_week)],
            figure_path(paths, "dispatch_state_heatmap_selected_summer_week", args.smoke_test),
        )
    plot_hours_share(dispatch, figure_path(paths, "dispatch_state_shares", args.smoke_test))
    if not rule_diagnostics.empty and {"loss_integral_eur", "startup_total_eur", "decision"}.issubset(rule_diagnostics.columns):
        plot_block_economics(rule_diagnostics, figure_path(paths, "block_economics", args.smoke_test))
    else:
        stale_block_plot = figure_path(paths, "block_economics", args.smoke_test)
        if stale_block_plot.exists():
            try:
                stale_block_plot.unlink()
            except PermissionError:
                logger.warning("Could not remove stale non-blockwise diagnostics figure: %s", stale_block_plot)

    selected = efficiency_classes.sort_values("eta_full").iloc[[0, len(efficiency_classes) // 2, -1]]
    threshold_frames = {}
    for _, row in selected.iterrows():
        thresholds = compute_threshold_prices(dataset_sample[dispatch_config.get("fuel_cost_col", "gas_mc")], row["eta_full"], row["eta_mso"])
        threshold_frames[f"full_{row['class_id']}"] = thresholds["threshold_full"]
        threshold_frames[f"mso_{row['class_id']}"] = thresholds["threshold_mso"]
    plot_price_thresholds(
        dataset_sample[dispatch_config.get("price_col", "da_price")],
        pd.DataFrame(threshold_frames),
        figure_path(paths, "price_and_thresholds_selected_classes", args.smoke_test),
    )
    logger.info("Saved exogenous-price baseline dispatch for %s observations.", len(comparison))


def _comparison_for_metrics(comparison: pd.DataFrame, dispatch_config: dict) -> pd.DataFrame:
    """Drop final incomplete rolling-horizon hours from reported fit metrics."""
    rule = dispatch_config.get("rule", "rolling_horizon_dp")
    drop_incomplete = bool(dispatch_config.get("drop_last_incomplete_horizon", True))
    if (
        rule in {"rolling_horizon_dp", "rolling_startup_heuristic"}
        and drop_incomplete
        and "used_for_calibration_objective" in comparison.columns
    ):
        return comparison[comparison["used_for_calibration_objective"].fillna(True).astype(bool)]
    return comparison


if __name__ == "__main__":
    main()
