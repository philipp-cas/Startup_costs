from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_DIR = BASE_DIR / "inputs"
OUTPUT_DIR = BASE_DIR / "outputs"

OUTPUT_COLUMNS = {
    "gas": "Fossil Gas_DE_LU",
    "nuclear": "Nuclear_DE_LU",
    "hard_coal": "Fossil Hard coal_DE_LU",
    "lignite": "Fossil Brown coal/Lignite_DE_LU",
    "fossil_oil": "Fossil Oil_DE_LU",
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Build an alternative ParFUM-style thermal availability time series "
            "from the local input snapshot in this folder."
        )
    )
    parser.add_argument("--start-date", default="2023-01-01 00:00:00")
    parser.add_argument("--end-date", default="2025-12-31 23:00:00")
    parser.add_argument("--nuclear-exit", default="2023-04-16 00:00:00")
    parser.add_argument(
        "--output",
        default=str(OUTPUT_DIR / "input_thermal_availability_2023_2025_alternative.csv"),
    )
    parser.add_argument(
        "--diagnostics-output",
        default=str(OUTPUT_DIR / "input_thermal_availability_2023_2025_alternative_diagnostics.csv"),
    )
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    index = pd.date_range(args.start_date, args.end_date, freq="h")
    output = pd.DataFrame(index=index)
    diagnostics: list[dict[str, object]] = []

    generation_capacity = load_generation_capacity_snapshot(index)

    gas_rate_index = pd.date_range(
        pd.Timestamp(year=int(index.min().year) - 1, month=1, day=1),
        index.max(),
        freq="h",
    )
    gas_rate = load_outage_rate_on_production_unit_capacity(
        registered_path=INPUT_DIR / "gas_registered_availability.csv",
        production_unit_capacity_path=INPUT_DIR / "gas_production_unit_capacity.csv",
        target_index=gas_rate_index,
    )
    gas_share, gas_share_diag = build_market_active_share_from_previous_year(
        generation_capacity,
        technology="gas",
        target_index=index,
        outage_rate=gas_rate,
    )
    output[OUTPUT_COLUMNS["gas"]] = (gas_rate.reindex(index) * gas_share).clip(lower=0, upper=1)
    diagnostics.extend(gas_share_diag)
    diagnostics.extend(
        summarize_series(
            "gas",
            OUTPUT_COLUMNS["gas"],
            output[OUTPUT_COLUMNS["gas"]],
            "14.1.B production-unit capacity net of registered outage unavailability, scaled by previous-year market-active share",
        )
    )

    for technology, input_name in [
        ("hard_coal", "hard_coal_registered_availability.csv"),
        ("lignite", "lignite_registered_availability.csv"),
    ]:
        rate = load_outage_rate_on_production_unit_capacity(
            registered_path=INPUT_DIR / input_name,
            production_unit_capacity_path=INPUT_DIR / f"{technology}_production_unit_capacity.csv",
            target_index=index,
        )
        output[OUTPUT_COLUMNS[technology]] = rate.clip(lower=0, upper=1)
        diagnostics.extend(
            summarize_series(
                technology,
                OUTPUT_COLUMNS[technology],
                output[OUTPUT_COLUMNS[technology]],
                "14.1.B production-unit capacity net of registered outage unavailability / 14.1.B production-unit capacity",
            )
        )

    nuclear_exit = pd.Timestamp(args.nuclear_exit)
    output[OUTPUT_COLUMNS["nuclear"]] = build_nuclear_availability(index, nuclear_exit)
    diagnostics.extend(
        summarize_series(
            "nuclear",
            OUTPUT_COLUMNS["nuclear"],
            output[OUTPUT_COLUMNS["nuclear"]],
            f"1 before {nuclear_exit}, 0 from nuclear exit onward",
        )
    )

    oil_generation = load_fossil_oil_generation(index)
    oil_capacity = load_fossil_oil_capacity(index)
    oil_share, oil_share_diag = build_oil_market_active_share_from_previous_year(
        generation=oil_generation,
        capacity=oil_capacity,
        target_index=index,
    )
    output[OUTPUT_COLUMNS["fossil_oil"]] = oil_share.clip(lower=0, upper=1)
    diagnostics.extend(oil_share_diag)
    diagnostics.extend(
        summarize_series(
            "fossil_oil",
            OUTPUT_COLUMNS["fossil_oil"],
            output[OUTPUT_COLUMNS["fossil_oil"]],
            "previous-year max 16.1.B&C generation / current-year 14.1.A installed capacity",
        )
    )

    output = output[
        [
            OUTPUT_COLUMNS["gas"],
            OUTPUT_COLUMNS["nuclear"],
            OUTPUT_COLUMNS["hard_coal"],
            OUTPUT_COLUMNS["lignite"],
            OUTPUT_COLUMNS["fossil_oil"],
        ]
    ]
    output.to_csv(args.output, index_label="DateTime")
    pd.DataFrame(diagnostics).to_csv(args.diagnostics_output, index=False)
    print(f"Wrote {args.output}")
    print(f"Wrote {args.diagnostics_output}")


def load_generation_capacity_snapshot(target_index: pd.DatetimeIndex) -> pd.DataFrame:
    required_start = pd.Timestamp(year=int(target_index.min().year) - 1, month=1, day=1)
    required_end = target_index.max()
    candidates = sorted(INPUT_DIR.glob("thermal_generation_capacity_*_15min.csv"))
    candidates.append(INPUT_DIR / "thermal_capacity_availability_comparison_2022_2026.csv")

    best: tuple[pd.Timestamp, pd.Timestamp, Path] | None = None
    for path in candidates:
        if not path.exists():
            continue
        date_range = read_datetime_range(path)
        if date_range is None:
            continue
        start, end = date_range
        if start <= required_start and end >= required_end:
            if best is None or start < best[0]:
                best = (start, end, path)

    if best is None:
        ranges = []
        for path in candidates:
            date_range = read_datetime_range(path) if path.exists() else None
            if date_range is not None:
                ranges.append(f"{path.name}: {date_range[0]} to {date_range[1]}")
        raise RuntimeError(
            "No generation/capacity snapshot covers the required gas market-active-share period "
            f"{required_start} to {required_end}. Available ranges: {ranges}"
        )

    frame = pd.read_csv(best[2], parse_dates=["DateTime"])
    return frame.set_index("DateTime").sort_index()


def read_datetime_range(path: Path) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    try:
        series = pd.read_csv(path, usecols=["DateTime"], parse_dates=["DateTime"])["DateTime"]
    except (ValueError, FileNotFoundError):
        return None
    if series.empty:
        return None
    return pd.Timestamp(series.min()), pd.Timestamp(series.max())


def load_registered_outage_rate(path: Path, target_index: pd.DatetimeIndex) -> pd.Series:
    frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()

    factor_col = next((col for col in frame.columns if col.endswith("_availability_factor")), None)
    if factor_col is not None:
        rate = pd.to_numeric(frame[factor_col], errors="coerce")
    else:
        capacity_col = next((col for col in frame.columns if col.endswith("_registered_capacity")), None)
        available_col = next((col for col in frame.columns if col.endswith("_registered_available_capacity")), None)
        if capacity_col is None or available_col is None:
            raise KeyError(f"Could not identify registered availability columns in {path}.")
        capacity = pd.to_numeric(frame[capacity_col], errors="coerce")
        available = pd.to_numeric(frame[available_col], errors="coerce")
        rate = available / capacity.replace(0, pd.NA)

    return rate.reindex(target_index).ffill().bfill().clip(lower=0, upper=1)


def load_outage_rate_on_production_unit_capacity(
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

    available = (capacity - unavailable).clip(lower=0)
    return (available / capacity.replace(0, pd.NA)).clip(lower=0, upper=1)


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


def build_market_active_share_from_previous_year(
    frame: pd.DataFrame,
    *,
    technology: str,
    target_index: pd.DatetimeIndex,
    outage_rate: pd.Series,
) -> tuple[pd.Series, list[dict[str, object]]]:
    tech = frame.loc[frame["technology"].eq(technology)].copy()
    tech["generation"] = pd.to_numeric(tech["actual_generation_mw"], errors="coerce")
    tech["installed"] = pd.to_numeric(tech["base_capacity_installed_total_mw"], errors="coerce")

    hourly_generation = tech["generation"].resample("h").mean()
    hourly_installed = tech["installed"].resample("h").mean()
    rate = outage_rate.reindex(hourly_generation.index).ffill().bfill()
    effective_capacity = hourly_generation / rate.replace(0, pd.NA)

    yearly_effective = effective_capacity.groupby(effective_capacity.index.year).max()
    yearly_installed = hourly_installed.groupby(hourly_installed.index.year).mean()

    result = pd.Series(index=target_index, dtype=float, name=f"{technology}_market_active_share")
    diagnostics = []
    for year in sorted(set(target_index.year)):
        previous_year = year - 1
        source_year = previous_year if previous_year in yearly_effective.index else year
        if source_year not in yearly_effective.index or year not in yearly_installed.index:
            share = pd.NA
            source = "missing"
        else:
            share = float(yearly_effective.loc[source_year] / yearly_installed.loc[year])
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
            }
        )

    return result.ffill().bfill().clip(lower=0, upper=1), diagnostics


def build_nuclear_availability(index: pd.DatetimeIndex, nuclear_exit: pd.Timestamp) -> pd.Series:
    result = pd.Series(1.0, index=index, name=OUTPUT_COLUMNS["nuclear"])
    result.loc[result.index >= nuclear_exit] = 0.0
    return result


def load_fossil_oil_generation(target_index: pd.DatetimeIndex) -> pd.Series:
    required_start = pd.Timestamp(year=int(target_index.min().year) - 1, month=1, day=1)
    required_end = target_index.max()
    path = find_timeseries_file(
        pattern="fossil_oil_16_1_b_c_generation_*_15min_zero_filled.csv",
        required_start=required_start,
        required_end=required_end,
    )
    frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    series = pd.to_numeric(frame.iloc[:, 0], errors="coerce").rename("fossil_oil_generation_mw")
    hourly = series.resample("h").mean()
    return hourly.loc[required_start:required_end]


def load_fossil_oil_capacity(target_index: pd.DatetimeIndex) -> pd.Series:
    path = INPUT_DIR / "fossil_oil_14_1_a_installed_capacity.csv"
    annual = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index().iloc[:, 0]
    return expand_annual_capacity_by_year(annual, target_index)


def find_timeseries_file(pattern: str, required_start: pd.Timestamp, required_end: pd.Timestamp) -> Path:
    candidates = sorted(INPUT_DIR.glob(pattern))
    covering = []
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


def build_oil_market_active_share_from_previous_year(
    *,
    generation: pd.Series,
    capacity: pd.Series,
    target_index: pd.DatetimeIndex,
) -> tuple[pd.Series, list[dict[str, object]]]:
    yearly_max_generation = generation.groupby(generation.index.year).max()
    yearly_capacity = capacity.groupby(capacity.index.year).mean()

    result = pd.Series(index=target_index, dtype=float, name="fossil_oil_market_active_share")
    diagnostics = []
    for year in sorted(set(target_index.year)):
        previous_year = year - 1
        source_year = previous_year if previous_year in yearly_max_generation.index else year
        if source_year not in yearly_max_generation.index or year not in yearly_capacity.index:
            share = pd.NA
            source = "missing"
        else:
            share = float(yearly_max_generation.loc[source_year] / yearly_capacity.loc[year])
            source = "previous_year" if source_year == previous_year else "same_year_fallback"
        result.loc[result.index.year == year] = share
        diagnostics.append(
            {
                "technology": "fossil_oil",
                "year": int(year),
                "metric": "market_active_share",
                "value": share,
                "source": source,
                "source_year": int(source_year),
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


def summarize_series(
    technology: str,
    column: str,
    series: pd.Series,
    source: str,
) -> list[dict[str, object]]:
    rows = []
    for year, group in series.groupby(series.index.year):
        valid = pd.to_numeric(group, errors="coerce").dropna()
        rows.append(
            {
                "technology": technology,
                "year": int(year),
                "metric": "availability_factor_summary",
                "column": column,
                "mean": float(valid.mean()) if not valid.empty else pd.NA,
                "p05": float(valid.quantile(0.05)) if not valid.empty else pd.NA,
                "min": float(valid.min()) if not valid.empty else pd.NA,
                "max": float(valid.max()) if not valid.empty else pd.NA,
                "source": source,
            }
        )
    return rows


if __name__ == "__main__":
    main()
