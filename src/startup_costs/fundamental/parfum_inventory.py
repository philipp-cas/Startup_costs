"""Read-only ParFUM repository inventory helpers."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from startup_costs.fundamental.interface import list_candidate_files, search_parfum_code

PARFUM_INPUT_SEARCH_TERMS = [
    "installed capacity",
    "available capacity",
    "gas availability",
    "gas generation",
    "generation by production type",
    "fuel costs",
    "gas costs",
    "CO2 costs",
    "day-ahead prices",
    "demand",
    "residual load",
    "renewable generation",
    "merit order",
    "market clearing",
    "price formation",
    "ParfumInput",
    "get_InstalledCapacity",
    "get_FuelCosts",
    "get_Availabilities",
    "get_Demand",
    "get_PowerPlant",
]


def build_parfum_inventory(parfum_repo: str | Path) -> dict[str, pd.DataFrame]:
    """Build read-only candidate file and code-reference inventories."""
    return {
        "candidate_files": list_candidate_files(parfum_repo),
        "code_references": search_parfum_code(parfum_repo, PARFUM_INPUT_SEARCH_TERMS),
        "possible_mappings": _possible_mappings(),
    }


def write_parfum_inventory_report(inventory: dict[str, pd.DataFrame], output_path: str | Path) -> Path:
    """Write a markdown ParFUM inventory report."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    files = inventory.get("candidate_files", pd.DataFrame())
    refs = inventory.get("code_references", pd.DataFrame())
    mappings = inventory.get("possible_mappings", pd.DataFrame())

    with path.open("w", encoding="utf-8") as handle:
        handle.write("# ParFUM Inventory\n\n")
        handle.write("Generated read-only. No ParFUM files are modified or executed.\n\n")
        handle.write("## Possible Input Mappings\n\n")
        _write_table(handle, mappings)
        handle.write("\n## Candidate Data Files\n\n")
        if files.empty:
            handle.write("No candidate CSV/Excel files found.\n")
        else:
            columns = ["relative_path", "suffix", "size_mb", "mentions_gas", "mentions_price", "mentions_availability", "mentions_generation"]
            _write_table(handle, files.head(150)[columns])
        handle.write("\n## Matched Code References\n\n")
        if refs.empty:
            handle.write("No code references found for configured terms.\n")
        else:
            _write_table(handle, refs.head(500))
        handle.write("\n## TODOs For Unclear Mappings\n\n")
        handle.write("- Identify the safest ParFUM market-clearing entry point for later fixed-point coupling.\n")
        handle.write("- Identify whether gas availability should be injected as capacity, availability factor, or technology-specific override.\n")
        handle.write("- Identify whether MSO generation should enter as must-run/fixed generation or as a lower bound in ParFUM.\n")
        handle.write("- Keep ParFUM read-only; write any temporary coupling inputs inside `Startup_costs`.\n")
    return path


def _possible_mappings() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "target": "day-ahead prices",
                "likely_file_or_term": "input_data/input_da_prices_2019_2025.csv",
                "status": "used by current baseline as observed price input",
            },
            {
                "target": "gas generation",
                "likely_file_or_term": "historical_data_generation_by_production_type_2019_2025.xlsx",
                "status": "used by current baseline as aggregate observed gas generation",
            },
            {
                "target": "gas available capacity",
                "likely_file_or_term": "historical_thermal_avail_DE_2019_2025.csv and input_installed_capacity_2019_2030.csv",
                "status": "used by current baseline as availability factor times installed capacity",
            },
            {
                "target": "fuel and CO2 costs",
                "likely_file_or_term": "input_fuel_costs_2019_2030.csv and input_co2_prices_2019_2030.csv",
                "status": "used by current baseline to derive gas_mc",
            },
            {
                "target": "market-clearing / price formation",
                "likely_file_or_term": "search code references for merit order, price, ParfumInput",
                "status": "TODO for fixed-point coupling",
            },
        ]
    )


def _write_table(handle, df: pd.DataFrame) -> None:
    if df.empty:
        handle.write("No rows.\n")
        return
    columns = list(df.columns)
    handle.write("| " + " | ".join(columns) + " |\n")
    handle.write("| " + " | ".join("---" for _ in columns) + " |\n")
    for _, row in df.iterrows():
        values = [str(row[column]).replace("|", "\\|").replace("\n", " ")[:300] for column in columns]
        handle.write("| " + " | ".join(values) + " |\n")
