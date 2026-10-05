"""Add Other availability column to the final CSV.

This is a plain script: adjust the settings below and run it. The script reads
the final ParFUM-style availability CSV, adds/replaces the Other column, removes
Hydro Run-of-river if it is present, and writes the same CSV again.

Other is calculated like Fossil Oil in the main availability builder:
previous-year maximum historical generation divided by current-year installed
capacity.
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

AVAILABILITY_FILE = OUTPUT_DIR / "input_thermal_availability_2019_2025_alternative.csv"
GENERATION_FILE = INPUT_DIR / "historical_data_generation_by_production_type_2019_2025.csv"
INSTALLED_CAPACITY_FILE = INPUT_DIR / "input_installed_capacity_2019_2025.csv"
DIAGNOSTICS_FILE = OUTPUT_DIR / "hydro_ror_availability_regression_diagnostics_2019_2025.csv"
OTHER_DIAGNOSTICS_FILE = OUTPUT_DIR / "other_availability_previous_year_peak_diagnostics_2019_2025.csv"

OTHER_COLUMN = "Other_DE_LU"
HYDRO_ROR_COLUMN = "Hydro Run-of-river and poundage_DE_LU"

OTHER_GENERATION_COLUMN = "Other unspecified_Actual"
OTHER_CAPACITY_COLUMN = "Other_DE_LU"
HYDRO_GENERATION_COLUMN = "Hydro Run-of-river head installation_Actual"
HYDRO_CAPACITY_COLUMN = "Hydro Run-of-river and poundage_DE_LU"

YEAR_HOURS = 365.25 * 24


# =============================================================================
# Workflow
# =============================================================================

def main() -> None:
    check_input_files()

    availability = pd.read_csv(AVAILABILITY_FILE, parse_dates=["DateTime"])
    availability = availability.set_index("DateTime").sort_index()
    availability.index = make_index_naive(availability.index)

    other_availability, other_diagnostics = build_other_availability(availability.index)
    availability[OTHER_COLUMN] = other_availability.reindex(availability.index)

    if HYDRO_ROR_COLUMN in availability.columns:
        availability = availability.drop(columns=[HYDRO_ROR_COLUMN])

    if availability[OTHER_COLUMN].isna().any():
        missing = int(availability[OTHER_COLUMN].isna().sum())
        raise RuntimeError(f"Other prediction has {missing} missing timestamps.")

    availability.to_csv(AVAILABILITY_FILE, index_label="DateTime")
    pd.DataFrame(other_diagnostics).to_csv(OTHER_DIAGNOSTICS_FILE, index=False)

    print(f"Wrote {AVAILABILITY_FILE}")
    print(f"Added/replaced column: {OTHER_COLUMN}")
    print(f"Removed column if present: {HYDRO_ROR_COLUMN}")
    print(f"Wrote {OTHER_DIAGNOSTICS_FILE}")


def check_input_files() -> None:
    for path, description in [
        (AVAILABILITY_FILE, "final availability CSV"),
        (GENERATION_FILE, "historical generation CSV"),
        (INSTALLED_CAPACITY_FILE, "installed-capacity CSV"),
    ]:
        if not path.exists():
            raise FileNotFoundError(f"Missing {description}: {path}")


def build_other_availability(target_index: pd.DatetimeIndex) -> tuple[pd.Series, list[dict[str, object]]]:
    generation_hourly, capacity_hourly = load_other_generation_and_capacity()
    yearly_max_generation = generation_hourly.groupby(generation_hourly.index.year).max()
    yearly_capacity = capacity_hourly.groupby(capacity_hourly.index.year).mean()

    result = pd.Series(index=target_index, dtype=float, name=OTHER_COLUMN)
    diagnostics = []

    for target_year in sorted(set(target_index.year)):
        previous_year = int(target_year) - 1
        source_year = previous_year if previous_year in yearly_max_generation.index else int(target_year)
        if source_year not in yearly_max_generation.index or target_year not in yearly_capacity.index:
            share = pd.NA
            source = "missing"
            peak_generation = pd.NA
            capacity = pd.NA
        else:
            peak_generation = float(yearly_max_generation.loc[source_year])
            capacity = float(yearly_capacity.loc[target_year])
            share = peak_generation / capacity if capacity > 0 else pd.NA
            source = "previous_year" if source_year == previous_year else "same_year_fallback"

        result.loc[result.index.year == target_year] = share
        diagnostics.append(
            {
                "technology": "other",
                "target_year": int(target_year),
                "source": source,
                "source_year": int(source_year),
                "source_year_max_generation_mw": peak_generation,
                "target_year_mean_capacity_mw": capacity,
                "raw_share_before_clip": share,
                "clipped_share": float(np.clip(float(share), 0.0, 1.0)) if pd.notna(share) else pd.NA,
                "method": "previous-year max Other unspecified generation / current-year mean Other installed capacity",
            }
        )

    return result.ffill().bfill().clip(lower=0, upper=1), diagnostics


def load_other_generation_and_capacity() -> tuple[pd.Series, pd.Series]:
    generation = pd.read_csv(
        GENERATION_FILE,
        usecols=["DateTime", OTHER_GENERATION_COLUMN],
        parse_dates=["DateTime"],
    )
    generation = generation.set_index("DateTime").sort_index()
    generation.index = make_index_naive(generation.index)
    generation_hourly = pd.to_numeric(generation[OTHER_GENERATION_COLUMN], errors="coerce").resample("h").mean()

    capacity = pd.read_csv(
        INSTALLED_CAPACITY_FILE,
        usecols=["DateTime", OTHER_CAPACITY_COLUMN],
        parse_dates=["DateTime"],
    )
    capacity = capacity.set_index("DateTime").sort_index()
    capacity.index = make_index_naive(capacity.index)
    capacity_hourly = pd.to_numeric(capacity[OTHER_CAPACITY_COLUMN], errors="coerce").reindex(
        generation_hourly.index,
        method="ffill",
    )

    return generation_hourly, capacity_hourly


def build_hydro_ror_availability(target_index: pd.DatetimeIndex) -> tuple[pd.Series, list[dict[str, object]]]:
    historical_share = load_historical_hydro_ror_share()

    result = pd.Series(index=target_index, dtype=float, name=HYDRO_ROR_COLUMN)
    diagnostics = []

    for target_year in sorted(set(target_index.year)):
        train_start, train_end = training_window_for_target_year(int(target_year))
        train = historical_share.loc[str(train_start) : str(train_end)].dropna()
        if train.empty:
            raise RuntimeError(
                f"No Hydro Run-of-river training data for target year {target_year} "
                f"and training window {train_start}-{train_end}."
            )

        beta = fit_ols(train.index, train.to_numpy())
        prediction_index = pd.date_range(
            f"{target_year}-01-01 00:00:00",
            f"{target_year}-12-31 23:00:00",
            freq="h",
        )
        prediction = pd.Series(
            seasonal_features(prediction_index) @ beta,
            index=prediction_index,
            name=HYDRO_ROR_COLUMN,
        ).clip(lower=0, upper=1)

        year_mask = result.index.year == target_year
        result.loc[year_mask] = prediction.reindex(result.index[year_mask]).to_numpy()

        diagnostics.append(
            {
                "target_year": int(target_year),
                "train_start_year": int(train_start),
                "train_end_year": int(train_end),
                "train_sample_count": int(train.shape[0]),
                "train_share_mean": float(train.mean()),
                "train_share_min": float(train.min()),
                "train_share_max": float(train.max()),
                "prediction_mean": float(prediction.mean()),
                "prediction_min": float(prediction.min()),
                "prediction_max": float(prediction.max()),
                "beta_const": float(beta[0]),
                "beta_year_sin": float(beta[1]),
                "beta_year_cos": float(beta[2]),
                "beta_halfyear_sin": float(beta[3]),
                "beta_halfyear_cos": float(beta[4]),
            }
        )

    return result.clip(lower=0, upper=1), diagnostics


def load_historical_hydro_ror_share() -> pd.Series:
    generation = pd.read_csv(
        GENERATION_FILE,
        usecols=["DateTime", HYDRO_GENERATION_COLUMN],
        parse_dates=["DateTime"],
    )
    generation = generation.set_index("DateTime").sort_index()
    generation.index = make_index_naive(generation.index)
    generation_hourly = pd.to_numeric(generation[HYDRO_GENERATION_COLUMN], errors="coerce").resample("h").mean()

    capacity = pd.read_csv(
        INSTALLED_CAPACITY_FILE,
        usecols=["DateTime", HYDRO_CAPACITY_COLUMN],
        parse_dates=["DateTime"],
    )
    capacity = capacity.set_index("DateTime").sort_index()
    capacity.index = make_index_naive(capacity.index)
    capacity_hourly = pd.to_numeric(capacity[HYDRO_CAPACITY_COLUMN], errors="coerce").reindex(
        generation_hourly.index,
        method="ffill",
    )

    valid = generation_hourly.notna() & capacity_hourly.notna() & (capacity_hourly > 0)
    share = generation_hourly.loc[valid] / capacity_hourly.loc[valid]
    return share.replace([np.inf, -np.inf], np.nan).dropna().clip(lower=0, upper=1)


def training_window_for_target_year(target_year: int) -> tuple[int, int]:
    if target_year <= 2022:
        return 2019, 2021
    if target_year == 2023:
        return 2020, 2022
    if target_year == 2024:
        return 2021, 2023
    if target_year == 2025:
        return 2022, 2024
    return 2023, 2025


def fit_ols(index: pd.DatetimeIndex, y: np.ndarray) -> np.ndarray:
    x = seasonal_features(index)
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    return beta


def seasonal_features(index: pd.DatetimeIndex) -> np.ndarray:
    index = make_index_naive(index)
    year_start = pd.to_datetime(index.year.astype(str) + "-01-01 00:00:00")
    hours_since_year_start = (index - year_start).total_seconds() / 3600.0
    angle = 2 * np.pi * hours_since_year_start / YEAR_HOURS

    return np.column_stack(
        [
            np.ones(len(index)),
            np.sin(angle),
            np.cos(angle),
            np.sin(2 * angle),
            np.cos(2 * angle),
        ]
    )


def make_index_naive(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    if index.tz is None:
        return index
    return index.tz_convert(None)


if __name__ == "__main__":
    main()
