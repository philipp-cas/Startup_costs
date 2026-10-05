"""Build a second ParFUM-style availability file with technical and market-active variants.

The first five output columns are technical availability factors. Gas and
fossil oil are added again as market-active variants calculated with the gas
method: technical availability times a previous-year market-active share based
on max(generation / technical availability).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_DIR = BASE_DIR / "inputs"
OUTPUT_DIR = BASE_DIR / "outputs"

START_DATE = "2019-01-01 00:00:00"
END_DATE = "2025-12-31 23:00:00"
NUCLEAR_EXIT = "2023-04-16 00:00:00"

OUTPUT_FILE = OUTPUT_DIR / "input_thermal_availability_2019_2025_technical_plus_market_active.csv"
DIAGNOSTICS_FILE = OUTPUT_DIR / "input_thermal_availability_2019_2025_technical_plus_market_active_diagnostics.csv"

TECHNICAL_COLUMNS = {
    "gas": "Fossil Gas_DE_LU",
    "nuclear": "Nuclear_DE_LU",
    "hard_coal": "Fossil Hard coal_DE_LU",
    "lignite": "Fossil Brown coal/Lignite_DE_LU",
    "fossil_oil": "Fossil Oil_DE_LU",
}

MARKET_ACTIVE_COLUMNS = {
    "gas": "Fossil Gas_DE_LU_market_active",
    "fossil_oil": "Fossil Oil_DE_LU_market_active",
}


def main() -> None:
    output_index = pd.date_range(START_DATE, END_DATE, freq="h")
    extended_index = pd.date_range("2018-01-01 00:00:00", END_DATE, freq="h")

    diagnostics: list[dict[str, object]] = []
    output = pd.DataFrame(index=output_index)

    gas_technical_extended = load_technical_availability(
        registered_path=INPUT_DIR / "gas_registered_availability.csv",
        production_unit_capacity_path=INPUT_DIR / "gas_production_unit_capacity.csv",
        target_index=extended_index,
    )
    hard_coal_technical = load_technical_availability(
        registered_path=INPUT_DIR / "hard_coal_registered_availability.csv",
        production_unit_capacity_path=INPUT_DIR / "hard_coal_production_unit_capacity.csv",
        target_index=output_index,
    )
    lignite_technical = load_technical_availability(
        registered_path=INPUT_DIR / "lignite_registered_availability.csv",
        production_unit_capacity_path=INPUT_DIR / "lignite_production_unit_capacity.csv",
        target_index=output_index,
    )
    oil_technical_extended = load_technical_availability(
        registered_path=INPUT_DIR / "fossil_oil_registered_availability.csv",
        production_unit_capacity_path=INPUT_DIR / "fossil_oil_production_unit_capacity.csv",
        target_index=extended_index,
    )

    output[TECHNICAL_COLUMNS["gas"]] = gas_technical_extended.reindex(output_index)
    output[TECHNICAL_COLUMNS["nuclear"]] = build_nuclear_availability(output_index)
    output[TECHNICAL_COLUMNS["hard_coal"]] = hard_coal_technical
    output[TECHNICAL_COLUMNS["lignite"]] = lignite_technical
    output[TECHNICAL_COLUMNS["fossil_oil"]] = oil_technical_extended.reindex(output_index)

    gas_generation, gas_installed_capacity = load_gas_generation_and_capacity(extended_index)
    gas_market_share, gas_market_diagnostics = build_market_active_share(
        technology="gas",
        generation=gas_generation,
        technical_availability=gas_technical_extended,
        installed_capacity_14_1_a=gas_installed_capacity,
        target_index=output_index,
    )
    output[MARKET_ACTIVE_COLUMNS["gas"]] = (
        gas_technical_extended.reindex(output_index) * gas_market_share
    ).clip(lower=0, upper=1)
    diagnostics.extend(gas_market_diagnostics)

    oil_generation = load_fossil_oil_generation(extended_index)
    oil_installed_capacity = load_fossil_oil_installed_capacity(extended_index)
    oil_market_share, oil_market_diagnostics = build_market_active_share(
        technology="fossil_oil",
        generation=oil_generation,
        technical_availability=oil_technical_extended,
        installed_capacity_14_1_a=oil_installed_capacity,
        target_index=output_index,
    )
    output[MARKET_ACTIVE_COLUMNS["fossil_oil"]] = (
        oil_technical_extended.reindex(output_index) * oil_market_share
    ).clip(lower=0, upper=1)
    diagnostics.extend(oil_market_diagnostics)

    output = output[
        [
            TECHNICAL_COLUMNS["gas"],
            TECHNICAL_COLUMNS["nuclear"],
            TECHNICAL_COLUMNS["hard_coal"],
            TECHNICAL_COLUMNS["lignite"],
            TECHNICAL_COLUMNS["fossil_oil"],
            MARKET_ACTIVE_COLUMNS["gas"],
            MARKET_ACTIVE_COLUMNS["fossil_oil"],
        ]
    ]
    for column in output.columns:
        diagnostics.extend(summarize_series(column, output[column]))

    if output.isna().any().any():
        missing = output.isna().sum()
        raise RuntimeError(f"Output contains missing values:\n{missing[missing > 0]}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output.clip(lower=0, upper=1).to_csv(OUTPUT_FILE, index_label="DateTime")
    pd.DataFrame(diagnostics).to_csv(DIAGNOSTICS_FILE, index=False)
    print(f"Wrote {OUTPUT_FILE}")
    print(f"Wrote {DIAGNOSTICS_FILE}")
    print(output.describe().T[["mean", "min", "max"]].to_string())


def load_technical_availability(
    *,
    registered_path: Path,
    production_unit_capacity_path: Path,
    target_index: pd.DatetimeIndex,
) -> pd.Series:
    registered = pd.read_csv(registered_path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    production_unit = pd.read_csv(production_unit_capacity_path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    ensure_covers(registered, target_index, registered_path)
    ensure_covers(production_unit, target_index, production_unit_capacity_path)

    unavailable = pd.to_numeric(
        registered["gas_outage_registered_unavailable_capacity"],
        errors="coerce",
    ).reindex(target_index)
    capacity = pd.to_numeric(
        production_unit["gas_production_unit_capacity"],
        errors="coerce",
    ).reindex(target_index).ffill()

    year_boundary = (capacity.index.month == 12) & (capacity.index.day == 31) & (capacity.index.hour == 23)
    capacity.loc[year_boundary] = pd.NA
    capacity = capacity.ffill()

    if unavailable.isna().any():
        raise RuntimeError(f"Missing registered outage unavailability values in {registered_path}.")
    if capacity.isna().any():
        raise RuntimeError(f"Missing 14.1.B production-unit capacity values in {production_unit_capacity_path}.")

    valid_capacity = capacity.where(capacity > 0)
    available = (valid_capacity - unavailable).clip(lower=0)
    return (available / valid_capacity).clip(lower=0, upper=1)


def ensure_covers(frame: pd.DataFrame, target_index: pd.DatetimeIndex, path: Path) -> None:
    if frame.empty:
        raise RuntimeError(f"{path} is empty.")
    start = frame.index.min()
    end = frame.index.max()
    if start > target_index.min() or end < target_index.max():
        raise RuntimeError(
            f"{path} covers {start} to {end}, but the requested output needs "
            f"{target_index.min()} to {target_index.max()}."
        )


def build_nuclear_availability(index: pd.DatetimeIndex) -> pd.Series:
    result = pd.Series(1.0, index=index, name=TECHNICAL_COLUMNS["nuclear"])
    result.loc[result.index >= pd.Timestamp(NUCLEAR_EXIT)] = 0.0
    return result


def load_gas_generation_and_capacity(target_index: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series]:
    path = find_timeseries_file(
        pattern="thermal_generation_capacity_*_15min.csv",
        required_start=target_index.min(),
        required_end=target_index.max(),
    )
    frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    gas = frame.loc[frame["technology"].eq("gas")].copy()
    generation = pd.to_numeric(gas["actual_generation_mw"], errors="coerce").resample("h").mean()
    installed = pd.to_numeric(gas["base_capacity_installed_total_mw"], errors="coerce").resample("h").mean()
    return generation.reindex(target_index), installed.reindex(target_index).ffill().bfill()


def load_fossil_oil_generation(target_index: pd.DatetimeIndex) -> pd.Series:
    path = find_timeseries_file(
        pattern="fossil_oil_16_1_b_c_generation_*_15min_zero_filled.csv",
        required_start=target_index.min(),
        required_end=target_index.max(),
    )
    frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    series = pd.to_numeric(frame.iloc[:, 0], errors="coerce")
    return series.resample("h").mean().reindex(target_index).fillna(0.0)


def load_fossil_oil_installed_capacity(target_index: pd.DatetimeIndex) -> pd.Series:
    path = INPUT_DIR / "fossil_oil_14_1_a_installed_capacity.csv"
    annual = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index().iloc[:, 0]
    return expand_annual_capacity_by_year(annual, target_index)


def build_market_active_share(
    *,
    technology: str,
    generation: pd.Series,
    technical_availability: pd.Series,
    installed_capacity_14_1_a: pd.Series,
    target_index: pd.DatetimeIndex,
) -> tuple[pd.Series, list[dict[str, object]]]:
    effective_generation = generation / technical_availability.replace(0, pd.NA)
    yearly_effective_peak = effective_generation.groupby(effective_generation.index.year).max()
    yearly_generation_peak = generation.groupby(generation.index.year).max()
    yearly_valid_hours = effective_generation.notna().groupby(effective_generation.index.year).sum()
    yearly_capacity = installed_capacity_14_1_a.groupby(installed_capacity_14_1_a.index.year).mean()

    result = pd.Series(index=target_index, dtype=float, name=f"{technology}_market_active_share")
    diagnostics = []
    for year in sorted(set(target_index.year)):
        previous_year = int(year) - 1
        previous_year_is_valid = (
            previous_year in yearly_effective_peak.index
            and pd.notna(yearly_effective_peak.loc[previous_year])
            and previous_year in yearly_valid_hours.index
            and int(yearly_valid_hours.loc[previous_year]) > 0
        )
        target_year_is_valid = (
            int(year) in yearly_effective_peak.index
            and pd.notna(yearly_effective_peak.loc[int(year)])
            and int(year) in yearly_valid_hours.index
            and int(yearly_valid_hours.loc[int(year)]) > 0
        )
        source_year = previous_year if previous_year_is_valid else int(year)
        if not previous_year_is_valid and not target_year_is_valid:
            source_year = previous_year

        if (
            source_year not in yearly_effective_peak.index
            or pd.isna(yearly_effective_peak.loc[source_year])
            or year not in yearly_capacity.index
        ):
            share = pd.NA
            source = "missing"
        else:
            share = float(yearly_effective_peak.loc[source_year] / yearly_capacity.loc[year])
            source = "previous_year" if source_year == previous_year else "same_year_fallback"

        result.loc[result.index.year == year] = share
        diagnostics.append(
            {
                "technology": technology,
                "year": int(year),
                "metric": "market_active_share",
                "value": share,
                "source": source,
                "source_year": int(source_year),
                "source_year_generation_peak_mw": float(yearly_generation_peak.loc[source_year])
                if source_year in yearly_generation_peak.index
                else pd.NA,
                "source_year_outage_adjusted_generation_peak_mw": float(yearly_effective_peak.loc[source_year])
                if source_year in yearly_effective_peak.index
                else pd.NA,
                "source_year_outage_adjusted_valid_hours": int(yearly_valid_hours.loc[source_year])
                if source_year in yearly_valid_hours.index
                else pd.NA,
                "target_year_installed_capacity_14_1_a_mw": float(yearly_capacity.loc[year])
                if year in yearly_capacity.index
                else pd.NA,
            }
        )

    return result.ffill().bfill().clip(lower=0, upper=1), diagnostics


def expand_annual_capacity_by_year(series: pd.Series, target_index: pd.DatetimeIndex) -> pd.Series:
    output = pd.Series(index=target_index, dtype=float, name=series.name)
    annual = pd.to_numeric(series, errors="coerce").dropna().sort_index()
    for timestamp, value in annual.items():
        timestamp = pd.Timestamp(timestamp)
        effective_year = timestamp.year + 1 if timestamp.month == 12 and timestamp.day == 31 else timestamp.year
        output.loc[target_index.year == effective_year] = float(value)
    return output.ffill().bfill()


def find_timeseries_file(pattern: str, required_start: pd.Timestamp, required_end: pd.Timestamp) -> Path:
    candidates = sorted(INPUT_DIR.glob(pattern))
    covering: list[tuple[pd.Timestamp, pd.Timestamp, Path]] = []
    for path in candidates:
        date_range = read_datetime_range(path)
        if date_range is None:
            continue
        start, end = date_range
        if start <= required_start and end >= required_end:
            covering.append((start, end, path))
    if not covering:
        ranges = [
            f"{path.name}: {date_range[0]} to {date_range[1]}"
            for path in candidates
            if (date_range := read_datetime_range(path)) is not None
        ]
        raise RuntimeError(f"No file matching {pattern} covers {required_start} to {required_end}. Ranges: {ranges}")
    covering.sort(key=lambda item: (item[0], item[1]))
    return covering[0][2]


def read_datetime_range(path: Path) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    try:
        series = pd.read_csv(path, usecols=["DateTime"], parse_dates=["DateTime"])["DateTime"]
    except (ValueError, FileNotFoundError):
        return None
    if series.empty:
        return None
    return pd.Timestamp(series.min()), pd.Timestamp(series.max())


def summarize_series(column: str, series: pd.Series) -> list[dict[str, object]]:
    rows = []
    for year, group in series.groupby(series.index.year):
        valid = pd.to_numeric(group, errors="coerce").dropna()
        rows.append(
            {
                "technology": column,
                "year": int(year),
                "metric": "availability_factor_summary",
                "mean": float(valid.mean()) if not valid.empty else pd.NA,
                "p05": float(valid.quantile(0.05)) if not valid.empty else pd.NA,
                "min": float(valid.min()) if not valid.empty else pd.NA,
                "max": float(valid.max()) if not valid.empty else pd.NA,
                "sample_count": int(valid.count()),
            }
        )
    return rows


if __name__ == "__main__":
    main()
