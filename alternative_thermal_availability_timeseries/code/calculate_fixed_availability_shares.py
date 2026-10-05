"""Calculate fixed availability-share suggestions from historical data.

This script is deliberately plain: adjust the settings below and run it.
It writes a CSV review list only. It does not read or write any Excel workbook.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


# =============================================================================
# Settings
# =============================================================================

BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_DIR = BASE_DIR / "inputs"
OUTPUT_DIR = BASE_DIR / "outputs"

START_YEAR = 2019
END_YEAR = 2025
MAP_CODE = "DE_LU"

GENERATION_FILE = INPUT_DIR / "historical_data_generation_by_production_type_2019_2025.csv"
INSTALLED_CAPACITY_FILE = INPUT_DIR / "input_installed_capacity_2019_2025.csv"
OUTPUT_FILE = OUTPUT_DIR / "fixed_availability_share_suggestions_2019_2025.csv"

# Set this to a list such as ["Biomass", "Nuclear", "Solar"] if you only want
# selected technologies. Leave it as None to calculate all capacity columns.
PRODUCTION_TYPES: list[str] | None = None


# =============================================================================
# Name matching
# =============================================================================

GENERATION_ALIASES = {
    "Hydro Run-of-river and poundage": "Hydro Run-of-river head installation_Actual",
    "Hydro Pumped Storage": "Hydro-electric pure pumped storage head installation_Actual",
    "Hydro Water Reservoir": "Hydro-electric storage head installation_Actual",
    "Nuclear": "Nuclear unspecified_Actual",
    "Other": "Other unspecified_Actual",
    "Solar": "Solar unspecified_Actual",
}

INSTALLED_TO_GENERATION_ALIASES = {
    "Fossil Hard Coal": "Fossil Hard coal",
}

OUTPUT_COLUMNS = [
    "production_type",
    "map_code",
    "generation_column",
    "installed_capacity_column",
    "start_year",
    "end_year",
    "suggested_avail_share_fix",
    "raw_mean_share_before_clip",
    "mean_generation_mw",
    "max_generation_mw",
    "mean_installed_capacity_mw",
    "max_installed_capacity_mw",
    "sample_count",
    "status",
    "reason",
]


# =============================================================================
# Workflow
# =============================================================================

def main() -> None:
    check_settings()

    generation = load_generation()
    installed_capacity = load_installed_capacity(generation.index)

    production_types = PRODUCTION_TYPES
    if production_types is None:
        production_types = infer_production_types_from_capacity(installed_capacity.columns)

    suggestions = build_suggestions(
        production_types=production_types,
        generation=generation,
        installed_capacity=installed_capacity,
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    suggestions.to_csv(OUTPUT_FILE, index=False)

    ok_count = int((suggestions["status"] == "ok").sum())
    skipped_count = int((suggestions["status"] == "skipped").sum())
    print(f"Wrote {OUTPUT_FILE}")
    print(f"Rows: {len(suggestions)}; ok: {ok_count}; skipped: {skipped_count}")


def check_settings() -> None:
    if END_YEAR < START_YEAR:
        raise ValueError(f"END_YEAR ({END_YEAR}) must be >= START_YEAR ({START_YEAR}).")
    require_file(GENERATION_FILE, "historical generation CSV")
    require_file(INSTALLED_CAPACITY_FILE, "installed-capacity CSV")


def load_generation() -> pd.DataFrame:
    frame = pd.read_csv(GENERATION_FILE, parse_dates=["DateTime"])
    frame = frame.set_index("DateTime").sort_index()
    frame.index = make_index_naive(frame.index)
    return frame.loc[str(START_YEAR) : str(END_YEAR)]


def load_installed_capacity(target_index: pd.DatetimeIndex) -> pd.DataFrame:
    frame = pd.read_csv(INSTALLED_CAPACITY_FILE, parse_dates=["DateTime"])
    frame = frame.set_index("DateTime").sort_index()
    frame.index = make_index_naive(frame.index)
    frame = frame.loc[str(START_YEAR) : str(END_YEAR)]

    # Installed capacity is less frequent than generation. Use the latest known
    # capacity for each quarter-hourly generation timestamp.
    return frame.reindex(target_index, method="ffill")


def require_file(path: Path, description: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Missing {description}: {path}")


def make_index_naive(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    if index.tz is None:
        return index
    return index.tz_convert(None)


def infer_production_types_from_capacity(columns: pd.Index) -> list[str]:
    suffix = f"_{MAP_CODE}"
    production_types = [
        column[: -len(suffix)]
        for column in columns
        if column.endswith(suffix)
    ]
    return sorted(production_types)


def build_suggestions(
    production_types: list[str],
    generation: pd.DataFrame,
    installed_capacity: pd.DataFrame,
) -> pd.DataFrame:
    rows = []
    generation_columns = set(generation.columns)
    installed_columns = set(installed_capacity.columns)

    for production_type in production_types:
        generation_column = find_generation_column(production_type, generation_columns)
        installed_column = find_capacity_column(production_type, installed_columns)

        row = empty_output_row(production_type, generation_column, installed_column)

        if generation_column is None:
            row["reason"] = "no historical generation column found"
        elif installed_column is None:
            row["reason"] = "no installed-capacity column found"
        else:
            generation_series = pd.to_numeric(generation[generation_column], errors="coerce")
            capacity_series = pd.to_numeric(installed_capacity[installed_column], errors="coerce")
            row.update(calculate_availability_share(generation_series, capacity_series))
            if row["sample_count"] > 0:
                row["status"] = "ok"
            else:
                row["reason"] = "no overlapping valid timestamps with capacity > 0"

        rows.append(row)

    return pd.DataFrame(rows, columns=OUTPUT_COLUMNS)


def empty_output_row(
    production_type: str,
    generation_column: str | None,
    installed_column: str | None,
) -> dict[str, object]:
    return {
        "production_type": production_type,
        "map_code": MAP_CODE,
        "generation_column": generation_column,
        "installed_capacity_column": installed_column,
        "start_year": START_YEAR,
        "end_year": END_YEAR,
        "suggested_avail_share_fix": np.nan,
        "raw_mean_share_before_clip": np.nan,
        "mean_generation_mw": np.nan,
        "max_generation_mw": np.nan,
        "mean_installed_capacity_mw": np.nan,
        "max_installed_capacity_mw": np.nan,
        "sample_count": 0,
        "status": "skipped",
        "reason": "",
    }


def find_generation_column(production_type: str, generation_columns: set[str]) -> str | None:
    normalized_type = INSTALLED_TO_GENERATION_ALIASES.get(production_type, production_type)
    candidates = [
        f"{production_type}_Actual",
        f"{normalized_type}_Actual",
        GENERATION_ALIASES.get(production_type),
        GENERATION_ALIASES.get(normalized_type),
    ]
    for candidate in candidates:
        if candidate and candidate in generation_columns:
            return candidate
    return None


def find_capacity_column(production_type: str, installed_columns: set[str]) -> str | None:
    candidate = f"{production_type}_{MAP_CODE}"
    if candidate in installed_columns:
        return candidate
    return None


def calculate_availability_share(
    generation: pd.Series,
    installed_capacity: pd.Series,
) -> dict[str, float | int]:
    valid = generation.notna() & installed_capacity.notna() & (installed_capacity > 0)
    valid_generation = generation.loc[valid]
    valid_capacity = installed_capacity.loc[valid]

    if valid_generation.empty:
        return {
            "sample_count": 0,
            "mean_generation_mw": float(generation.mean(skipna=True)),
            "max_generation_mw": float(generation.max(skipna=True)),
            "mean_installed_capacity_mw": float(installed_capacity.mean(skipna=True)),
            "max_installed_capacity_mw": float(installed_capacity.max(skipna=True)),
        }

    ratio = (valid_generation / valid_capacity).replace([np.inf, -np.inf], np.nan).dropna()
    if ratio.empty:
        raw_share = np.nan
        clipped_share = np.nan
        sample_count = 0
    else:
        raw_share = float(ratio.mean())
        clipped_share = float(np.clip(raw_share, 0.0, 1.0))
        sample_count = int(ratio.shape[0])

    return {
        "suggested_avail_share_fix": clipped_share,
        "raw_mean_share_before_clip": raw_share,
        "mean_generation_mw": float(valid_generation.mean(skipna=True)),
        "max_generation_mw": float(valid_generation.max(skipna=True)),
        "mean_installed_capacity_mw": float(valid_capacity.mean(skipna=True)),
        "max_installed_capacity_mw": float(valid_capacity.max(skipna=True)),
        "sample_count": sample_count,
    }


if __name__ == "__main__":
    main()
