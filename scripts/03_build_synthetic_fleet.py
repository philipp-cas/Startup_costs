from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import argparse
import pandas as pd

from startup_costs.config import load_config
from startup_costs.data.generation import build_flexible_generation_inputs
from startup_costs.development import add_development_arguments, apply_smoke_test_overrides, log_run_context, processed_csv
from startup_costs.fleet.efficiency_classes import build_efficiency_classes
from startup_costs.fleet.synthetic_fleet import allocate_flexible_capacity_to_classes
from startup_costs.logging_utils import setup_logging
from startup_costs.paths import ensure_project_directories, get_project_paths


def main() -> None:
    parser = add_development_arguments(argparse.ArgumentParser())
    args = parser.parse_args()
    config = apply_smoke_test_overrides(load_config(), args.smoke_test)
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "03_build_synthetic_fleet.log", logger_name="03_build_synthetic_fleet")

    dataset = pd.read_csv(processed_csv(paths, "canonical_dataset", args.smoke_test), parse_dates=["DateTime"]).set_index("DateTime")
    must_run = pd.read_csv(processed_csv(paths, "must_run", args.smoke_test), parse_dates=["DateTime"]).set_index("DateTime")
    fleet = config["fleet"]
    dispatch = config["dispatch"]

    efficiency_classes = build_efficiency_classes(
        n_classes=fleet.get("n_classes", 100),
        eta_min=fleet.get("eta_min", 0.40),
        eta_max=fleet.get("eta_max", 0.60),
        delta_eta_mso=fleet.get("delta_eta_mso", 0.06),
    )
    log_run_context(logger, "03_build_synthetic_fleet", args.smoke_test, n_timestamps=len(dataset), n_classes=len(efficiency_classes))
    flexible_inputs = build_flexible_generation_inputs(
        dataset,
        observed_generation_col=dispatch.get("observed_generation_col", "gas_act"),
        availability_col=dispatch.get("availability_col", "gas_avail"),
        must_run=must_run["must_run_preferred"],
    )
    class_capacity = allocate_flexible_capacity_to_classes(
        flexible_capacity=flexible_inputs["flexible_available_gas_capacity"],
        efficiency_classes=efficiency_classes,
        mso_frac=fleet.get("mso_frac", 0.30),
    )

    efficiency_classes.to_csv(processed_csv(paths, "efficiency_classes", args.smoke_test), index=False)
    class_capacity.to_csv(processed_csv(paths, "class_capacity", args.smoke_test))
    flexible_inputs.to_csv(processed_csv(paths, "dispatch_input", args.smoke_test), index_label="DateTime")
    flexible_inputs.to_csv(processed_csv(paths, "flexible_generation_inputs", args.smoke_test), index_label="DateTime")
    logger.info("Saved %s efficiency classes and class capacity table.", len(efficiency_classes))


if __name__ == "__main__":
    main()
