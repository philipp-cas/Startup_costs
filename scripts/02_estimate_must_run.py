from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import argparse
import pandas as pd

from startup_costs.config import load_config
from startup_costs.data.generation import build_flexible_generation_inputs
from startup_costs.development import add_development_arguments, apply_smoke_test_overrides, processed_csv, table_csv, log_run_context
from startup_costs.logging_utils import setup_logging
from startup_costs.must_run.diagnostics import summarize_must_run
from startup_costs.must_run.quantile_regression import estimate_parfum_style_quantile_must_run, estimate_quantile_must_run
from startup_costs.must_run.weekly_minimum import compute_weekly_minimum_must_run
from startup_costs.paths import ensure_project_directories, get_project_paths


def main() -> None:
    parser = add_development_arguments(argparse.ArgumentParser())
    args = parser.parse_args()
    config = apply_smoke_test_overrides(load_config(), args.smoke_test)
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "02_estimate_must_run.log", logger_name="02_estimate_must_run")

    dataset_path = processed_csv(paths, "canonical_dataset", args.smoke_test)
    dataset = pd.read_csv(dataset_path, parse_dates=["DateTime"]).set_index("DateTime")
    log_run_context(logger, "02_estimate_must_run", args.smoke_test, n_timestamps=len(dataset))
    dispatch = config["dispatch"]
    columns = config.get("columns", {})
    must_run_config = config["must_run"]

    outputs = {}
    methods = must_run_config.get("methods", ["weekly_minimum", "quantile_regression"])
    preferred_method = must_run_config.get("preferred_method", "quantile_regression")
    logger.info("Must-run methods configured: %s | preferred: %s", methods, preferred_method)

    if "weekly_minimum" in methods or preferred_method == "weekly_minimum":
        weekly = compute_weekly_minimum_must_run(
            dataset,
            observed_generation_col=dispatch.get("observed_generation_col", "gas_act"),
            frequency=config["project"].get("frequency", "60min"),
        )
        outputs[weekly.name] = weekly

    temperature_col = columns.get("temperature", "temperature")
    if "quantile_regression" in methods or preferred_method == "quantile_regression":
        scheme = must_run_config.get("training_scheme", {})
        qr_config = must_run_config.get("quantile_regression", {})
        if qr_config.get("style", "parfum_hdd_cdd") == "parfum_hdd_cdd":
            quantile = estimate_parfum_style_quantile_must_run(
                config=config,
                target_index=dataset.index,
                coefficient_output_path=table_csv(paths, "must_run_quantile_coefficients", args.smoke_test),
            )
        elif temperature_col in dataset.columns:
            quantile = estimate_quantile_must_run(
                dataset,
                target_col=dispatch.get("observed_generation_col", "gas_act"),
                temperature_col=temperature_col,
                quantile=must_run_config.get("quantile", 0.05),
                heating_base=must_run_config.get("heating_base", 15),
                cooling_base=must_run_config.get("cooling_base", 25),
                early_years=scheme.get("early_years", [2019, 2020, 2021]),
                rolling_window_years=scheme.get("rolling_window_years", 3),
                future_train_years=scheme.get("future_train_years", [2023, 2024, 2025]),
                coefficient_output_path=table_csv(paths, "must_run_quantile_coefficients", args.smoke_test),
            )
        else:
            raise KeyError(
                f"Quantile-regression must-run requested, but {temperature_col} is unavailable "
                "and must_run.quantile_regression.style is not parfum_hdd_cdd."
            )
        outputs[quantile.name] = quantile

    result = pd.DataFrame(outputs)
    preferred_column = _preferred_column_for_method(preferred_method)
    if preferred_column not in result.columns:
        raise KeyError(f"Preferred must-run method {preferred_method!r} did not produce column {preferred_column!r}.")
    if result[preferred_column].isna().any():
        missing = int(result[preferred_column].isna().sum())
        if must_run_config.get("fallback_to_weekly_if_preferred_missing", False) and "must_run_weekly_minimum" in result:
            logger.warning(
                "Preferred must-run %s has %s missing values; filling from weekly minimum because fallback is enabled.",
                preferred_column,
                missing,
            )
            result["must_run_preferred"] = result[preferred_column].combine_first(result["must_run_weekly_minimum"]).clip(lower=0)
        else:
            raise ValueError(
                f"Preferred must-run {preferred_column} has {missing} missing values. "
                "Enable must_run.fallback_to_weekly_if_preferred_missing only if this is intended."
            )
    else:
        result["must_run_preferred"] = result[preferred_column].clip(lower=0)
    result["must_run_preferred_method"] = preferred_method
    result.to_csv(processed_csv(paths, "must_run", args.smoke_test), index_label="DateTime")
    summarize_must_run(result).to_csv(table_csv(paths, "must_run_summary", args.smoke_test))

    dispatch_input = build_flexible_generation_inputs(
        dataset,
        observed_generation_col=dispatch.get("observed_generation_col", "gas_act"),
        availability_col=dispatch.get("availability_col", "gas_avail"),
        must_run=result["must_run_preferred"],
    )
    dataset_with_dispatch_inputs = dataset.copy()
    for column in [
        "observed_gas_generation",
        "available_gas_capacity",
        "estimated_must_run_generation",
        "observed_flexible_gas_generation",
        "flexible_available_gas_capacity",
    ]:
        dataset_with_dispatch_inputs[column] = dispatch_input[column]
    dataset_with_dispatch_inputs.to_csv(dataset_path, index_label="DateTime")
    dispatch_input.to_csv(processed_csv(paths, "dispatch_input", args.smoke_test), index_label="DateTime")
    logger.info("Saved must-run estimates with columns: %s", list(result.columns))


def _preferred_column_for_method(method: str) -> str:
    if method == "quantile_regression":
        return "must_run_quantile_regression"
    if method == "weekly_minimum":
        return "must_run_weekly_minimum"
    raise ValueError("must_run.preferred_method must be 'quantile_regression' or 'weekly_minimum'.")


if __name__ == "__main__":
    main()
