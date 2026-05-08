from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import argparse
import pandas as pd

from startup_costs.config import load_config
from startup_costs.data.dataset_builder import build_canonical_dataset
from startup_costs.data.generation import build_flexible_generation_inputs
from startup_costs.data.sample import sample_from_config
from startup_costs.development import (
    add_development_arguments,
    apply_smoke_test_overrides,
    guard_large_sensitivity_run,
    log_run_context,
    processed_csv,
    startup_cost_grid_from_config,
)
from startup_costs.estimation.sensitivity import run_startup_cost_sensitivity, select_best_startup_costs
from startup_costs.fleet.efficiency_classes import build_efficiency_classes
from startup_costs.fleet.synthetic_fleet import allocate_flexible_capacity_to_classes
from startup_costs.fundamental.price_feedback import build_rho_series
from startup_costs.fundamental.price_modes import fail_if_fixed_point_selected, get_price_endogeneity_mode
from startup_costs.logging_utils import setup_logging
from startup_costs.must_run.weekly_minimum import compute_weekly_minimum_must_run
from startup_costs.paths import ensure_project_directories, get_project_paths
from startup_costs.stage1_reporting import write_stage1_calibration_outputs


def main() -> None:
    parser = add_development_arguments(argparse.ArgumentParser(), include_full_run=True)
    args = parser.parse_args()
    config = apply_smoke_test_overrides(load_config(), args.smoke_test)
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "05_startup_cost_sensitivity.log", logger_name="05_sensitivity")
    logger.info("Selected price_endogeneity_mode: %s", get_price_endogeneity_mode(config))
    logger.info("Selected dispatch.rule: %s", config.get("dispatch", {}).get("rule", "rolling_horizon_dp"))
    if get_price_endogeneity_mode(config) == "fixed_point":
        logger.info("fixed_point settings: %s", config.get("methodology", {}).get("fixed_point", {}))
    fail_if_fixed_point_selected(config)

    if args.smoke_test:
        _ensure_smoke_inputs(config, paths, logger)

    dataset = pd.read_csv(processed_csv(paths, "canonical_dataset", args.smoke_test), parse_dates=["DateTime"]).set_index("DateTime")
    must_run = pd.read_csv(processed_csv(paths, "must_run", args.smoke_test), parse_dates=["DateTime"]).set_index("DateTime")
    efficiency_classes = pd.read_csv(processed_csv(paths, "efficiency_classes", args.smoke_test))
    class_capacity = pd.read_csv(processed_csv(paths, "class_capacity", args.smoke_test), parse_dates=["DateTime"]).set_index(["DateTime", "class_id"])
    logger.info(
        "Loaded inputs: dataset_rows=%s must_run_rows=%s classes=%s class_capacity_rows=%s.",
        len(dataset),
        len(must_run),
        len(efficiency_classes),
        len(class_capacity),
    )

    dataset_sample = sample_from_config(dataset, config["sample"])
    must_run_sample = must_run["must_run_preferred"].reindex(dataset_sample.index)
    dispatch = config["dispatch"]
    fleet = config["fleet"]
    price_mode = get_price_endogeneity_mode(config)
    dispatch_rule = dispatch.get("rule", "rolling_horizon_dp")
    local_config = config.get("methodology", {}).get("local_price_impact", {})
    rho = build_rho_series(dataset_sample.index, config) if price_mode == "local_price_impact" else None
    if price_mode == "local_price_impact":
        logger.info("local_price_impact settings: %s", local_config)
    logger.info(
        "Sample selected: first=%s last=%s rows=%s years=%s summer_only=%s.",
        dataset_sample.index.min(),
        dataset_sample.index.max(),
        len(dataset_sample),
        config.get("sample", {}).get("years"),
        config.get("sample", {}).get("restrict_to_summer"),
    )

    flexible_inputs = build_flexible_generation_inputs(
        dataset_sample,
        observed_generation_col=dispatch.get("observed_generation_col", "gas_act"),
        availability_col=dispatch.get("availability_col", "gas_avail"),
        must_run=must_run_sample,
    )
    filtered_capacity = class_capacity.loc[class_capacity.index.get_level_values("DateTime").isin(dataset_sample.index)]
    logger.info(
        "Flexible input means: observed=%.1f MW must_run=%.1f MW available=%.1f MW flexible_capacity=%.1f MW.",
        float(flexible_inputs["observed_gas_generation"].mean()),
        float(flexible_inputs["estimated_must_run_generation"].mean()),
        float(flexible_inputs["available_gas_capacity"].mean()),
        float(flexible_inputs["flexible_available_gas_capacity"].mean()),
    )
    logger.info(
        "Dispatch parameters: rule=%s initial_online_state=%s horizon_hours=%s discount_factor=%s terminal_value=%s drop_last_incomplete_horizon=%s.",
        dispatch_rule,
        dispatch.get("initial_online_state", 0),
        dispatch.get("forecast_horizon_hours", 24),
        dispatch.get("discount_factor", 1.0),
        dispatch.get("terminal_value", "zero"),
        dispatch.get("drop_last_incomplete_horizon", True),
    )

    grid = startup_cost_grid_from_config(config)
    log_run_context(
        logger,
        "05_startup_cost_sensitivity",
        args.smoke_test,
        n_timestamps=len(dataset_sample),
        n_classes=len(efficiency_classes),
        startup_grid_size=len(grid),
        expected_dispatch_runs=len(grid),
    )
    guard_large_sensitivity_run(
        n_timestamps=len(dataset_sample),
        n_classes=len(efficiency_classes),
        grid_size=len(grid),
        smoke_test=args.smoke_test,
        full_run=args.full_run,
    )
    sensitivity = run_startup_cost_sensitivity(
        price=dataset_sample[dispatch.get("price_col", "da_price")],
        fuel_cost=dataset_sample[dispatch.get("fuel_cost_col", "gas_mc")],
        observed_flexible_generation=flexible_inputs["observed_flexible_gas_generation"],
        class_capacity=filtered_capacity,
        efficiency_classes=efficiency_classes,
        startup_cost_grid=grid,
        mso_frac=fleet.get("mso_frac", 0.30),
        price_endogeneity_mode=price_mode,
        rho=rho,
        rho_mode=local_config.get("mode") if price_mode == "local_price_impact" else None,
        rho_constant=local_config.get("rho_constant") if price_mode == "local_price_impact" else None,
        use_own_quantity_impact=local_config.get("use_own_quantity_impact", True),
        price_floor=local_config.get("price_floor"),
        price_cap=local_config.get("price_cap"),
        dispatch_rule=dispatch_rule,
        initial_online_state=int(dispatch.get("initial_online_state", 0)),
        forecast_horizon_hours=int(dispatch.get("forecast_horizon_hours", 24)),
        discount_factor=float(dispatch.get("discount_factor", 1.0)),
        terminal_value=dispatch.get("terminal_value", "zero"),
        drop_last_incomplete_horizon=bool(dispatch.get("drop_last_incomplete_horizon", True)),
        table_output_path=paths.results_tables / (f"startup_cost_sensitivity_2023_2025_summer_{price_mode}_{dispatch_rule}_smoke.csv" if args.smoke_test else f"startup_cost_sensitivity_2023_2025_summer_{price_mode}_{dispatch_rule}.csv"),
        figure_output_path=paths.results_figures / (f"startup_cost_sensitivity_2023_2025_summer_{price_mode}_{dispatch_rule}_smoke.png" if args.smoke_test else f"startup_cost_sensitivity_2023_2025_summer_{price_mode}_{dispatch_rule}.png"),
    )
    best = select_best_startup_costs(sensitivity, primary_objective=config.get("estimation", {}).get("primary_objective", "rmse"))
    best.to_csv(
        paths.results_tables / (f"best_startup_cost_parameters_2023_2025_summer_{price_mode}_{dispatch_rule}_smoke.csv" if args.smoke_test else f"best_startup_cost_parameters_2023_2025_summer_{price_mode}_{dispatch_rule}.csv"),
        index=False,
    )
    if rho is not None:
        rho.to_frame().to_csv(processed_csv(paths, f"rho_series_{price_mode}", args.smoke_test), index_label="DateTime")
    stage1_outputs = write_stage1_calibration_outputs(
        config=config,
        paths=paths,
        sensitivity=sensitivity,
        best_parameters=best,
        dataset_sample=dataset_sample,
        must_run=must_run_sample,
        flexible_inputs=flexible_inputs,
        class_capacity=filtered_capacity,
        efficiency_classes=efficiency_classes,
        price_mode=price_mode,
        dispatch_rule=dispatch_rule,
        smoke_test=args.smoke_test,
        rho=rho,
        rho_mode=local_config.get("mode") if price_mode == "local_price_impact" else None,
        rho_constant=local_config.get("rho_constant") if price_mode == "local_price_impact" else None,
        use_own_quantity_impact=local_config.get("use_own_quantity_impact", True),
        price_floor=local_config.get("price_floor"),
        price_cap=local_config.get("price_cap"),
    )
    diagnostics = pd.DataFrame(
        [
            {
                "smoke_test": args.smoke_test,
                "full_run": args.full_run,
                "price_endogeneity_mode": price_mode,
                "dispatch_rule": dispatch_rule,
                "primary_objective": config.get("estimation", {}).get("primary_objective", "rmse"),
                "n_timestamps": len(dataset_sample),
                "n_classes": len(efficiency_classes),
                "startup_grid_size": len(grid),
                "expected_dispatch_runs": len(grid),
                "first_timestamp": dataset_sample.index.min(),
                "last_timestamp": dataset_sample.index.max(),
            }
        ]
    )
    diagnostics.to_csv(
        paths.results_diagnostics / ("sensitivity_run_diagnostics_smoke.csv" if args.smoke_test else "sensitivity_run_diagnostics.csv"),
        index=False,
    )
    logger.info("Best start-up costs:\n%s", best[["selection_metric", "startup_cost_per_mw"]].to_string(index=False))
    logger.info("Sensitivity diagnostics saved to %s.", paths.results_diagnostics / ("sensitivity_run_diagnostics_smoke.csv" if args.smoke_test else "sensitivity_run_diagnostics.csv"))
    logger.info("Stage 1 tables: %s", stage1_outputs["stage1_sensitivity"].parent)
    logger.info("Stage 1 figures: %s", stage1_outputs["stage1_figures"])
    logger.info("Stage 1 report: %s", stage1_outputs["stage1_report"])

def _ensure_smoke_inputs(config: dict, paths, logger) -> None:
    """Create smoke-test prerequisite files if they are missing."""
    canonical_path = processed_csv(paths, "canonical_dataset", True)
    must_run_path = processed_csv(paths, "must_run", True)
    classes_path = processed_csv(paths, "efficiency_classes", True)
    capacity_path = processed_csv(paths, "class_capacity", True)
    dispatch_input_path = processed_csv(paths, "dispatch_input", True)

    if not canonical_path.exists():
        logger.info("Smoke canonical dataset missing; building %s.", canonical_path)
        dataset = build_canonical_dataset(config)
        dataset.to_csv(canonical_path, index_label="DateTime")
    else:
        dataset = pd.read_csv(canonical_path, parse_dates=["DateTime"]).set_index("DateTime")

    if not must_run_path.exists():
        logger.info("Smoke must-run file missing; creating weekly-minimum estimate.")
        dispatch = config["dispatch"]
        weekly = compute_weekly_minimum_must_run(
            dataset,
            observed_generation_col=dispatch.get("observed_generation_col", "gas_act"),
            frequency=config["project"].get("frequency", "60min"),
        )
        must_run = pd.DataFrame({"must_run_weekly_minimum": weekly, "must_run_preferred": weekly.clip(lower=0)})
        must_run.to_csv(must_run_path, index_label="DateTime")
    else:
        must_run = pd.read_csv(must_run_path, parse_dates=["DateTime"]).set_index("DateTime")

    logger.info("Building smoke efficiency classes and class capacity from current config.")
    fleet = config["fleet"]
    dispatch = config["dispatch"]
    efficiency_classes = build_efficiency_classes(
        n_classes=fleet.get("n_classes", 10),
        eta_min=fleet.get("eta_min", 0.33333333),
        eta_max=fleet.get("eta_max", 0.60),
        delta_eta_mso=fleet.get("delta_eta_mso", 0.06),
    )
    flexible_inputs = build_flexible_generation_inputs(
        dataset,
        observed_generation_col=dispatch.get("observed_generation_col", "gas_act"),
        availability_col=dispatch.get("availability_col", "gas_avail"),
        must_run=must_run["must_run_preferred"],
    )
    dataset_with_dispatch_inputs = dataset.copy()
    for column in [
        "observed_gas_generation",
        "available_gas_capacity",
        "estimated_must_run_generation",
        "observed_flexible_gas_generation",
        "flexible_available_gas_capacity",
    ]:
        dataset_with_dispatch_inputs[column] = flexible_inputs[column]
    dataset_with_dispatch_inputs.to_csv(canonical_path, index_label="DateTime")
    class_capacity = allocate_flexible_capacity_to_classes(
        flexible_inputs["flexible_available_gas_capacity"],
        efficiency_classes,
        mso_frac=fleet.get("mso_frac", 0.30),
    )
    efficiency_classes.to_csv(classes_path, index=False)
    class_capacity.to_csv(capacity_path)
    flexible_inputs.to_csv(processed_csv(paths, "dispatch_input", True), index_label="DateTime")
    flexible_inputs.to_csv(processed_csv(paths, "flexible_generation_inputs", True), index_label="DateTime")


if __name__ == "__main__":
    main()
