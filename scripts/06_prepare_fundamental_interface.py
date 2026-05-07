from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import pandas as pd

from startup_costs.config import load_config
from startup_costs.fundamental.interface import list_candidate_files
from startup_costs.logging_utils import setup_logging
from startup_costs.paths import ensure_project_directories, get_project_paths, require_existing_path


def main() -> None:
    config = load_config()
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "06_prepare_fundamental_interface.log", logger_name="06_fundamental")
    require_existing_path(paths.parfum_repo, "ParFUM repository")

    inventory = list_candidate_files(paths.parfum_repo)
    candidate = inventory[
        inventory[["mentions_gas", "mentions_price", "mentions_availability", "mentions_generation"]].any(axis=1)
    ] if not inventory.empty else inventory
    mappings = _build_mapping_table(config)
    mapping_path = paths.results_diagnostics / "parfum_default_mappings.csv"
    mappings.to_csv(mapping_path, index=False)

    report = paths.results_diagnostics / "parfum_inventory.md"
    with report.open("w", encoding="utf-8") as handle:
        handle.write("# ParFUM Inventory for Start-up Cost Integration\n\n")
        handle.write("This report is generated read-only. No ParFUM files are modified.\n\n")
        handle.write("## Baseline Input Mappings\n\n")
        handle.write("These mappings are used when `data_sources.use_parfum_defaults` is `true` in `config/config.yaml`.\n\n")
        handle.write("| target | ParFUM file | source column | transformation |\n")
        handle.write("| --- | --- | --- | --- |\n")
        for _, row in mappings.iterrows():
            handle.write(
                f"| {row['target']} | {row['relative_file']} | {row['source_column']} | {row['transformation']} |\n"
            )
        handle.write("\n")
        handle.write("## Candidate Data Files\n\n")
        if candidate.empty:
            handle.write("No CSV/XLS/XLSX candidate files found.\n")
        else:
            columns = ["relative_path", "suffix", "size_mb", "mentions_gas", "mentions_price", "mentions_availability", "mentions_generation"]
            handle.write("| relative_path | suffix | size_mb | gas | price | availability | generation |\n")
            handle.write("| --- | --- | ---: | --- | --- | --- | --- |\n")
            for _, row in candidate.head(100)[columns].iterrows():
                handle.write(
                    f"| {row['relative_path']} | {row['suffix']} | {row['size_mb']:.3f} | "
                    f"{row['mentions_gas']} | {row['mentions_price']} | {row['mentions_availability']} | {row['mentions_generation']} |\n"
                )
        handle.write("\n\n## Remaining TODO\n\n")
        handle.write("- Verify whether the current aggregate generation series is the preferred empirical target for all later specifications.\n")
        handle.write("- Verify whether gas availability should use the current historical availability-factor input or a newer thermal-availability pipeline output.\n")
        handle.write("- Identify the ParFUM entry point for market-clearing prices for the later endogenous-price extension.\n")
        handle.write("- Keep ParFUM read-only; reproduce only the necessary transformations in this project.\n")
    logger.info("Saved ParFUM diagnostic report to %s", report)
    logger.info("Saved ParFUM default mapping table to %s", mapping_path)


def _build_mapping_table(config: dict) -> pd.DataFrame:
    """Document the ParFUM default file and column mappings used by the baseline."""
    sources = config.get("parfum_default_sources", {})
    co2_factor = config.get("fuel_costs", {}).get("gas_co2_t_per_mwh_th", 0.20196)
    rows = [
        {
            "target": "da_price",
            "relative_file": sources.get("price_file"),
            "source_column": sources.get("price_col"),
            "transformation": "rename selected country price column to da_price",
        },
        {
            "target": "gas_act",
            "relative_file": sources.get("generation_file"),
            "source_column": sources.get("generation_col"),
            "transformation": "resample to configured frequency and rename to gas_act",
        },
        {
            "target": "gas_availability_factor",
            "relative_file": sources.get("availability_factor_file"),
            "source_column": sources.get("availability_factor_col"),
            "transformation": "resample to configured frequency",
        },
        {
            "target": "gas_installed_capacity",
            "relative_file": sources.get("installed_capacity_file"),
            "source_column": sources.get("installed_capacity_col"),
            "transformation": "forward-fill monthly installed capacity to model timestamps",
        },
        {
            "target": "gas_avail",
            "relative_file": "derived",
            "source_column": "gas_availability_factor, gas_installed_capacity",
            "transformation": "gas_avail = gas_availability_factor * gas_installed_capacity",
        },
        {
            "target": "gas_fuel_cost",
            "relative_file": sources.get("fuel_cost_file"),
            "source_column": sources.get("fuel_cost_col"),
            "transformation": "rename selected gas fuel-cost column",
        },
        {
            "target": "co2_price",
            "relative_file": sources.get("co2_price_file"),
            "source_column": sources.get("co2_price_col"),
            "transformation": "rename selected CO2 price column",
        },
        {
            "target": "gas_mc",
            "relative_file": "derived",
            "source_column": "gas_fuel_cost, co2_price",
            "transformation": f"gas_mc = gas_fuel_cost + co2_price * {co2_factor}",
        },
        {
            "target": "temperature",
            "relative_file": sources.get("temperature_file"),
            "source_column": sources.get("temperature_col"),
            "transformation": "rename selected country temperature column",
        },
    ]
    return pd.DataFrame(rows)


if __name__ == "__main__":
    main()
