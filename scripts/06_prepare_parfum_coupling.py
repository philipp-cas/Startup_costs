from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import argparse
from pathlib import Path

import pandas as pd

from startup_costs.config import load_config
from startup_costs.development import add_development_arguments, apply_smoke_test_overrides, processed_csv
from startup_costs.fundamental.parfum_coupling import (
    aggregate_gas_states_for_parfum,
    build_parfum_capacity_override,
    build_parfum_generation_override,
    export_parfum_coupling_files,
    summarize_parfum_coupling,
    validate_parfum_coupling_outputs,
)
from startup_costs.logging_utils import setup_logging
from startup_costs.paths import ensure_project_directories, get_project_paths


def main() -> None:
    parser = add_development_arguments(argparse.ArgumentParser())
    args = parser.parse_args()
    config = apply_smoke_test_overrides(load_config(), args.smoke_test)
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "06_prepare_parfum_coupling.log", logger_name="06_parfum_coupling")

    dispatch_path = processed_csv(paths, "dispatch", args.smoke_test)
    comparison_path = processed_csv(paths, "dispatch_comparison", args.smoke_test)
    dispatch_input_path = processed_csv(paths, "dispatch_input", args.smoke_test)
    if not dispatch_path.exists():
        raise FileNotFoundError(f"Dispatch output not found: {dispatch_path}. Run script 04 first.")

    dispatch = pd.read_csv(dispatch_path, parse_dates=["DateTime"]).set_index(["DateTime", "class_id"])
    comparison = _read_optional_time_csv(comparison_path)
    dispatch_input = _read_optional_time_csv(dispatch_input_path)

    gas_state_summary = aggregate_gas_states_for_parfum(
        dispatch=dispatch,
        config=config,
        dispatch_input=dispatch_input,
        comparison=comparison,
    )
    capacity_override = build_parfum_capacity_override(gas_state_summary, config)
    generation_override = build_parfum_generation_override(gas_state_summary, config)
    checks = validate_parfum_coupling_outputs(gas_state_summary, capacity_override, generation_override)

    if args.smoke_test:
        _export_smoke_outputs(gas_state_summary, capacity_override, generation_override, paths)
    else:
        export_parfum_coupling_files(gas_state_summary, capacity_override, generation_override, config, paths.project_root)

    report_path = paths.results_diagnostics / ("parfum_coupling_report_smoke.md" if args.smoke_test else "parfum_coupling_report.md")
    _write_coupling_report(report_path, gas_state_summary, checks, config, args.smoke_test)
    checks.to_csv(paths.results_diagnostics / ("parfum_coupling_validation_smoke.csv" if args.smoke_test else "parfum_coupling_validation.csv"), index=False)
    logger.info("Saved ParFUM coupling report to %s", report_path)


def _read_optional_time_csv(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    return pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime")


def _export_smoke_outputs(
    gas_state_summary: pd.DataFrame,
    capacity_override: pd.DataFrame,
    generation_override: pd.DataFrame,
    paths,
) -> None:
    gas_state_summary.to_csv(processed_csv(paths, "parfum_gas_state_summary", True), index_label="DateTime")
    capacity_override.to_csv(processed_csv(paths, "parfum_gas_capacity_override", True), index_label="DateTime")
    generation_override.to_csv(processed_csv(paths, "parfum_gas_generation_override", True), index_label="DateTime")


def _write_coupling_report(
    report_path: Path,
    gas_state_summary: pd.DataFrame,
    checks: pd.DataFrame,
    config: dict,
    smoke_test: bool,
) -> None:
    coupling = config.get("parfum_coupling", {})
    summary = summarize_parfum_coupling(gas_state_summary)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8") as handle:
        handle.write("# ParFUM Coupling Report\n\n")
        handle.write(f"Smoke test: `{smoke_test}`\n\n")
        handle.write("## Interpretation\n\n")
        handle.write(f"- interpretation: `{coupling.get('interpretation', 'dynamic_online_capacity')}`\n")
        handle.write(f"- ON_FULL treatment: `{coupling.get('on_full_treatment', 'fixed_generation')}`\n")
        handle.write(f"- ON_MSO treatment: `{coupling.get('on_mso_treatment', 'fixed_mso_plus_headroom')}`\n\n")
        handle.write(
            "ParFUM is not treated as a model that already solves the start-up-cost problem. "
            "The start-up-cost module determines dynamic gas states first; these states are then "
            "translated into capacity or generation inputs that can later condition ParFUM market clearing.\n\n"
        )
        handle.write("## State Mapping\n\n")
        handle.write("- `OFF`: class capacity is offline and unavailable to the market.\n")
        handle.write("- `ON_MSO`: class contributes fixed MSO generation and, when configured, online headroom.\n")
        handle.write("- `ON_FULL`: class contributes fixed full generation by default, or online capacity when configured.\n\n")
        handle.write("## Headline Diagnostics\n\n")
        for key, value in summary.items():
            handle.write(f"- {key}: {value:.4f}\n")
        handle.write("\n## Validation Checks\n\n")
        for _, row in checks.iterrows():
            handle.write(f"- {row['check']}: {row['count']}\n")
        handle.write("\n## Fixed-Point Placeholder\n\n")
        handle.write("Future fixed-point algorithm:\n\n")
        handle.write("1. Start with observed prices or ParFUM baseline prices.\n")
        handle.write("2. Run the start-up-cost module to determine dynamic gas states.\n")
        handle.write("3. Export dynamic gas states to ParFUM-compatible inputs.\n")
        handle.write("4. Run ParFUM market clearing.\n")
        handle.write("5. Obtain new prices.\n")
        handle.write("6. Re-run the start-up-cost module with updated prices.\n")
        handle.write("7. Iterate until prices and gas states converge.\n")


if __name__ == "__main__":
    main()
