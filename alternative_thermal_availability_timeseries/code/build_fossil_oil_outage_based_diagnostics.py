"""Build diagnostic fossil-oil availability candidates from outage events.

This script does not overwrite the final ParFUM availability CSV. It compares
the current peak-generation method with an outage-based technical availability
candidate that is calculated analogously to the gas method.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_DIR = BASE_DIR / "inputs"
OUTPUT_DIR = BASE_DIR / "outputs"

START_DATE = "2019-01-01 00:00:00"
END_DATE = "2025-12-31 23:00:00"

FINAL_AVAILABILITY_FILE = OUTPUT_DIR / "input_thermal_availability_2019_2025_alternative.csv"
REGISTERED_OUTAGE_FILE = INPUT_DIR / "fossil_oil_registered_availability.csv"
PRODUCTION_UNIT_CAPACITY_FILE = INPUT_DIR / "fossil_oil_production_unit_capacity.csv"
GENERATION_FILE = INPUT_DIR / "fossil_oil_16_1_b_c_generation_2018_2025_15min_zero_filled.csv"
INSTALLED_CAPACITY_FILE = INPUT_DIR / "fossil_oil_14_1_a_installed_capacity.csv"

TIMESERIES_OUTPUT = OUTPUT_DIR / "fossil_oil_outage_based_availability_diagnostics_timeseries_2019_2025.csv"
SUMMARY_OUTPUT = OUTPUT_DIR / "fossil_oil_outage_based_availability_diagnostics_summary_2019_2025.csv"


def main() -> None:
    target_index = pd.date_range(START_DATE, END_DATE, freq="h")
    extended_index = pd.date_range("2018-01-01 00:00:00", END_DATE, freq="h")

    final_availability = load_final_oil_availability(target_index)
    generation = load_generation(extended_index)
    installed_capacity = load_installed_capacity(extended_index)
    production_unit_capacity = load_production_unit_capacity(extended_index)
    outage_unavailable = load_outage_unavailable(extended_index)

    technical_availability = calculate_technical_availability(
        production_unit_capacity=production_unit_capacity,
        outage_unavailable=outage_unavailable,
    )
    market_share, market_share_diag = build_market_active_share_from_previous_year(
        generation=generation,
        technical_availability=technical_availability,
        installed_capacity=installed_capacity,
        target_index=target_index,
    )
    outage_based_candidate = (technical_availability.reindex(target_index) * market_share).clip(lower=0, upper=1)

    frame = pd.DataFrame(
        {
            "actual_generation_mw": generation.reindex(target_index),
            "installed_capacity_14_1_a_mw": installed_capacity.reindex(target_index),
            "production_unit_capacity_14_1_b_mw": production_unit_capacity.reindex(target_index),
            "outage_unavailable_mw": outage_unavailable.reindex(target_index),
            "technical_availability_14_1_b_minus_outages": technical_availability.reindex(target_index),
            "market_active_share_previous_year_peak": market_share,
            "outage_based_candidate_availability": outage_based_candidate,
            "final_peak_generation_availability": final_availability,
        },
        index=target_index,
    )
    frame["coverage_14_1_b_to_14_1_a"] = (
        frame["production_unit_capacity_14_1_b_mw"]
        / frame["installed_capacity_14_1_a_mw"].replace(0, pd.NA)
    )
    frame["available_mw_outage_based_candidate"] = (
        frame["installed_capacity_14_1_a_mw"] * frame["outage_based_candidate_availability"]
    )
    frame["available_mw_final_peak_generation_method"] = (
        frame["installed_capacity_14_1_a_mw"] * frame["final_peak_generation_availability"]
    )

    summary = summarize(frame, market_share_diag)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_csv(TIMESERIES_OUTPUT, index_label="DateTime")
    summary.to_csv(SUMMARY_OUTPUT, index=False)
    print(f"Wrote {TIMESERIES_OUTPUT}")
    print(f"Wrote {SUMMARY_OUTPUT}")
    print(summary.to_string(index=False))


def load_final_oil_availability(target_index: pd.DatetimeIndex) -> pd.Series:
    frame = pd.read_csv(FINAL_AVAILABILITY_FILE, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    return pd.to_numeric(frame["Fossil Oil_DE_LU"], errors="coerce").reindex(target_index)


def load_generation(target_index: pd.DatetimeIndex) -> pd.Series:
    frame = pd.read_csv(GENERATION_FILE, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    series = pd.to_numeric(frame.iloc[:, 0], errors="coerce")
    return series.resample("h").mean().reindex(target_index).fillna(0.0)


def load_installed_capacity(target_index: pd.DatetimeIndex) -> pd.Series:
    frame = pd.read_csv(INSTALLED_CAPACITY_FILE, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    annual = pd.to_numeric(frame.iloc[:, 0], errors="coerce").dropna()
    output = pd.Series(index=target_index, dtype=float)
    for timestamp, value in annual.items():
        timestamp = pd.Timestamp(timestamp)
        effective_year = timestamp.year + 1 if timestamp.month == 12 and timestamp.day == 31 else timestamp.year
        output.loc[target_index.year == effective_year] = float(value)
    return output.ffill().bfill()


def load_production_unit_capacity(target_index: pd.DatetimeIndex) -> pd.Series:
    frame = pd.read_csv(PRODUCTION_UNIT_CAPACITY_FILE, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    return pd.to_numeric(frame["gas_production_unit_capacity"], errors="coerce").reindex(target_index).ffill().bfill()


def load_outage_unavailable(target_index: pd.DatetimeIndex) -> pd.Series:
    frame = pd.read_csv(REGISTERED_OUTAGE_FILE, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    return pd.to_numeric(frame["gas_outage_registered_unavailable_capacity"], errors="coerce").reindex(target_index).fillna(0.0)


def calculate_technical_availability(
    *,
    production_unit_capacity: pd.Series,
    outage_unavailable: pd.Series,
) -> pd.Series:
    valid_capacity = production_unit_capacity.where(production_unit_capacity > 0)
    available = (valid_capacity - outage_unavailable).clip(lower=0)
    return (available / valid_capacity).replace([np.inf, -np.inf], np.nan).clip(lower=0, upper=1)


def build_market_active_share_from_previous_year(
    *,
    generation: pd.Series,
    technical_availability: pd.Series,
    installed_capacity: pd.Series,
    target_index: pd.DatetimeIndex,
) -> tuple[pd.Series, list[dict[str, object]]]:
    effective_generation = generation / technical_availability.replace(0, pd.NA)
    yearly_effective_peak = effective_generation.groupby(effective_generation.index.year).max()
    yearly_effective_valid_hours = effective_generation.notna().groupby(effective_generation.index.year).sum()
    yearly_generation_peak = generation.groupby(generation.index.year).max()
    yearly_capacity = installed_capacity.groupby(installed_capacity.index.year).mean()

    result = pd.Series(index=target_index, dtype=float, name="fossil_oil_outage_based_market_active_share")
    diagnostics = []
    for year in sorted(set(target_index.year)):
        previous_year = int(year) - 1
        source_year = previous_year if previous_year in yearly_effective_peak.index else int(year)
        if source_year not in yearly_effective_peak.index or year not in yearly_capacity.index:
            share = pd.NA
        else:
            share = float(yearly_effective_peak.loc[source_year] / yearly_capacity.loc[year])
        result.loc[result.index.year == year] = share
        diagnostics.append(
            {
                "year": int(year),
                "source_year": int(source_year),
                "source_year_generation_peak_mw": float(yearly_generation_peak.loc[source_year])
                if source_year in yearly_generation_peak.index
                else pd.NA,
                "source_year_outage_adjusted_generation_peak_mw": float(yearly_effective_peak.loc[source_year])
                if source_year in yearly_effective_peak.index
                else pd.NA,
                "source_year_outage_adjusted_valid_hours": int(yearly_effective_valid_hours.loc[source_year])
                if source_year in yearly_effective_valid_hours.index
                else pd.NA,
                "target_year_installed_capacity_14_1_a_mw": float(yearly_capacity.loc[year])
                if year in yearly_capacity.index
                else pd.NA,
                "outage_based_market_active_share": share,
            }
        )
    return result.ffill().bfill().clip(lower=0, upper=1), diagnostics


def summarize(frame: pd.DataFrame, market_share_diag: list[dict[str, object]]) -> pd.DataFrame:
    market_diag = {row["year"]: row for row in market_share_diag}
    rows = []
    for year, group in frame.groupby(frame.index.year):
        rows.append(
            {
                "year": int(year),
                "rows": int(len(group)),
                "generation_max_mw": float(group["actual_generation_mw"].max()),
                "installed_capacity_14_1_a_mean_mw": float(group["installed_capacity_14_1_a_mw"].mean()),
                "production_unit_capacity_14_1_b_mean_mw": float(group["production_unit_capacity_14_1_b_mw"].mean()),
                "production_unit_capacity_14_1_b_positive_hours": int(
                    (group["production_unit_capacity_14_1_b_mw"] > 0).sum()
                ),
                "coverage_14_1_b_to_14_1_a_mean": float(group["coverage_14_1_b_to_14_1_a"].mean()),
                "coverage_14_1_b_to_14_1_a_max": float(group["coverage_14_1_b_to_14_1_a"].max()),
                "technical_availability_mean": float(group["technical_availability_14_1_b_minus_outages"].mean()),
                "final_peak_generation_availability_mean": float(group["final_peak_generation_availability"].mean()),
                "outage_based_candidate_availability_mean": float(group["outage_based_candidate_availability"].mean()),
                "outage_based_candidate_exceed_generation_hours": int(
                    (
                        group["actual_generation_mw"]
                        > group["available_mw_outage_based_candidate"]
                    ).sum()
                ),
                "final_peak_method_exceed_generation_hours": int(
                    (
                        group["actual_generation_mw"]
                        > group["available_mw_final_peak_generation_method"]
                    ).sum()
                ),
                **market_diag.get(int(year), {}),
            }
        )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    main()
