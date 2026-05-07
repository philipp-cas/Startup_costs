from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import argparse

from startup_costs.config import load_config
from startup_costs.data.capacity_adjustment import summarize_capacity_adjustment
from startup_costs.data.dataset_builder import build_canonical_dataset
from startup_costs.data.gas_availability import summarize_gas_availability_candidates
from startup_costs.data.validation import diagnose_canonical_dataset, diagnose_time_index, missing_values_by_column
from startup_costs.development import add_development_arguments, apply_smoke_test_overrides, diagnostic_csv, log_run_context, processed_csv
from startup_costs.logging_utils import setup_logging
from startup_costs.paths import ensure_project_directories, get_project_paths


def main() -> None:
    parser = add_development_arguments(argparse.ArgumentParser())
    args = parser.parse_args()
    config = apply_smoke_test_overrides(load_config(), args.smoke_test)
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "01_build_dataset.log", logger_name="01_build_dataset")
    log_run_context(logger, "01_build_dataset", args.smoke_test)

    dataset = build_canonical_dataset(config)
    output = processed_csv(paths, "canonical_dataset", args.smoke_test)
    dataset.to_csv(output, index_label="DateTime")
    log_run_context(logger, "01_build_dataset", args.smoke_test, n_timestamps=len(dataset))
    logger.info("Saved canonical dataset to %s", output)
    logger.info("Columns: %s", list(dataset.columns))
    logger.info("Time range: %s to %s", dataset.index.min(), dataset.index.max())

    freq = config["project"].get("frequency", "60min")
    columns = config.get("columns", {})
    dispatch = config.get("dispatch", {})
    diagnose_time_index(dataset, freq).to_csv(diagnostic_csv(paths, "canonical_time_index", args.smoke_test), index=False)
    missing_values_by_column(dataset).to_csv(diagnostic_csv(paths, "canonical_missing_values", args.smoke_test))
    diagnose_canonical_dataset(
        dataset,
        price_col=dispatch.get("price_col", columns.get("price", "da_price")),
        generation_col=dispatch.get("observed_generation_col", columns.get("observed_generation", "gas_act")),
        availability_col=dispatch.get("availability_col", columns.get("availability", "gas_avail")),
        fuel_cost_col=dispatch.get("fuel_cost_col", columns.get("fuel_cost", "gas_mc")),
    ).to_csv(diagnostic_csv(paths, "canonical_quality_checks", args.smoke_test), index=False)
    if config.get("capacity_adjustment", {}).get("save_diagnostics", True):
        summarize_capacity_adjustment(dataset).to_csv(diagnostic_csv(paths, "gas_capacity_adjustment_summary", args.smoke_test))
    summarize_gas_availability_candidates(dataset).to_csv(
        diagnostic_csv(paths, "gas_availability_candidates_summary", args.smoke_test)
    )


if __name__ == "__main__":
    main()
