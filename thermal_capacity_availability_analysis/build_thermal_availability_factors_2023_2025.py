from __future__ import annotations

import argparse
import os
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ANALYSIS_ROOT = Path(__file__).resolve().parent
DIAGNOSTICS_DIR = ANALYSIS_ROOT / "results" / "diagnostics"
DEFAULT_DB_HOST = "132.252.60.112"
DEFAULT_DB_PORT = 3306

OUTPUT_COLUMNS = {
    "gas": "Fossil Gas_DE_LU",
    "nuclear": "Nuclear_DE_LU",
    "hard_coal": "Fossil Hard coal_DE_LU",
    "lignite": "Fossil Brown coal/Lignite_DE_LU",
    "fossil_oil": "Fossil Oil_DE_LU",
}

PRODUCTION_TYPES = {
    "gas": "Fossil Gas",
    "hard_coal": "Fossil Hard coal",
    "lignite": "Fossil Brown coal/Lignite",
    "fossil_oil": "Fossil Oil",
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build hourly thermal availability-factor input candidates for ParFUM-style data."
    )
    parser.add_argument("--start-date", default="2023-01-01 00:00:00")
    parser.add_argument("--end-date", default="2025-12-31 23:00:00")
    parser.add_argument("--nuclear-exit", default="2023-04-16 00:00:00")
    parser.add_argument(
        "--output",
        default=str(DIAGNOSTICS_DIR / "input_thermal_availability_2023_2025_candidate.csv"),
    )
    parser.add_argument(
        "--diagnostics-output",
        default=str(DIAGNOSTICS_DIR / "thermal_availability_2023_2025_build_diagnostics.csv"),
    )
    args = parser.parse_args()

    DIAGNOSTICS_DIR.mkdir(parents=True, exist_ok=True)
    index = pd.date_range(args.start_date, args.end_date, freq="h")
    output = pd.DataFrame(index=index)
    diagnostics: list[dict[str, object]] = []

    generation_capacity = load_thermal_comparison()

    gas_rate = load_registered_outage_rate(PROJECT_ROOT / "data" / "processed" / "gas_registered_availability.csv", index)
    gas_share, gas_diag = build_market_active_share_from_previous_year(
        generation_capacity,
        technology="gas",
        target_index=index,
        outage_rate=gas_rate,
    )
    output[OUTPUT_COLUMNS["gas"]] = (gas_rate * gas_share).clip(lower=0, upper=1)
    diagnostics.extend(gas_diag)
    diagnostics.extend(summarize_series("gas", OUTPUT_COLUMNS["gas"], output[OUTPUT_COLUMNS["gas"]], "outage_rate * previous-year market-active share"))

    for technology, file_name in [
        ("hard_coal", "hard_coal_registered_availability.csv"),
        ("lignite", "lignite_registered_availability.csv"),
    ]:
        rate = load_registered_outage_rate(PROJECT_ROOT / "data" / "processed" / file_name, index)
        output[OUTPUT_COLUMNS[technology]] = rate.clip(lower=0, upper=1)
        diagnostics.extend(
            summarize_series(
                technology,
                OUTPUT_COLUMNS[technology],
                output[OUTPUT_COLUMNS[technology]],
                "registered outage available capacity / registered outage capacity",
            )
        )

    output[OUTPUT_COLUMNS["nuclear"]] = build_nuclear_availability(index, pd.Timestamp(args.nuclear_exit))
    diagnostics.extend(
        summarize_series(
            "nuclear",
            OUTPUT_COLUMNS["nuclear"],
            output[OUTPUT_COLUMNS["nuclear"]],
            f"1 before {args.nuclear_exit}, 0 from nuclear exit onward",
        )
    )

    oil_generation = load_or_fetch_fossil_oil_generation(index)
    oil_capacity = load_or_fetch_fossil_oil_capacity(index)
    oil_share, oil_diag = build_oil_market_active_share_from_previous_year(
        oil_generation,
        oil_capacity,
        index,
    )
    output[OUTPUT_COLUMNS["fossil_oil"]] = oil_share.clip(lower=0, upper=1)
    diagnostics.extend(oil_diag)
    diagnostics.extend(
        summarize_series(
            "fossil_oil",
            OUTPUT_COLUMNS["fossil_oil"],
            output[OUTPUT_COLUMNS["fossil_oil"]],
            "previous-year max generation / current-year 14.1.A installed capacity",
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


def load_thermal_comparison() -> pd.DataFrame:
    path = PROJECT_ROOT / "results" / "diagnostics" / "thermal_capacity_availability_comparison_2022_2026.csv"
    frame = pd.read_csv(path, parse_dates=["DateTime"])
    frame = frame.set_index("DateTime").sort_index()
    return frame


def load_registered_outage_rate(path: Path, target_index: pd.DatetimeIndex) -> pd.Series:
    frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    if "gas_outage_registered_availability_factor" in frame:
        rate = pd.to_numeric(frame["gas_outage_registered_availability_factor"], errors="coerce")
    else:
        available = pd.to_numeric(frame["gas_outage_registered_available_capacity"], errors="coerce")
        capacity = pd.to_numeric(frame["gas_outage_registered_capacity"], errors="coerce")
        rate = available / capacity.replace(0, pd.NA)
    return rate.reindex(target_index).ffill().bfill().clip(lower=0, upper=1)


def build_market_active_share_from_previous_year(
    frame: pd.DataFrame,
    *,
    technology: str,
    target_index: pd.DatetimeIndex,
    outage_rate: pd.Series,
) -> tuple[pd.Series, list[dict[str, object]]]:
    tech = frame.loc[frame["technology"].eq(technology)].copy()
    generation = pd.to_numeric(tech["actual_generation_mw"], errors="coerce")
    installed = pd.to_numeric(tech["base_capacity_installed_total_mw"], errors="coerce")
    tech = tech.assign(generation=generation, installed=installed)

    hourly_generation = tech["generation"].resample("h").mean()
    hourly_installed = tech["installed"].resample("h").mean()
    rate = outage_rate.reindex(hourly_generation.index).ffill().bfill()
    effective_capacity = hourly_generation / rate.replace(0, pd.NA)
    yearly_effective = effective_capacity.groupby(effective_capacity.index.year).max()
    yearly_installed = hourly_installed.groupby(hourly_installed.index.year).mean()

    shares = {}
    diagnostics = []
    target_years = sorted(set(target_index.year))
    for year in target_years:
        previous_year = year - 1
        source_year = previous_year if previous_year in yearly_effective.index else year
        if source_year not in yearly_effective.index or year not in yearly_installed.index:
            share = pd.NA
            source = "missing"
        else:
            share = float(yearly_effective.loc[source_year] / yearly_installed.loc[year])
            source = "previous_year" if source_year == previous_year else "same_year_fallback"
        shares[year] = share
        diagnostics.append(
            {
                "technology": technology,
                "year": year,
                "metric": "market_active_share",
                "value": share,
                "source": source,
                "source_year": source_year,
            }
        )

    result = pd.Series(index=target_index, dtype=float, name=f"{technology}_market_active_share")
    for year, share in shares.items():
        result.loc[result.index.year == year] = share
    return result.ffill().bfill().clip(lower=0, upper=1), diagnostics


def build_nuclear_availability(index: pd.DatetimeIndex, nuclear_exit: pd.Timestamp) -> pd.Series:
    result = pd.Series(1.0, index=index, name=OUTPUT_COLUMNS["nuclear"])
    result.loc[result.index >= nuclear_exit] = 0.0
    return result


def load_or_fetch_fossil_oil_generation(target_index: pd.DatetimeIndex) -> pd.Series:
    path = DIAGNOSTICS_DIR / "fossil_oil_16_1_b_c_generation_2022_2025_15min_zero_filled.csv"
    if path.exists():
        frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
        series = pd.to_numeric(frame.iloc[:, 0], errors="coerce")
    else:
        series = fetch_db_series(
            file_name="16.1.B&C",
            name="Generation",
            type_="Actual",
            production_type="Fossil Oil",
            specification="Generation",
            start=pd.Timestamp("2022-01-01 00:00:00"),
            end=target_index.max(),
        )
        full_index = pd.date_range("2022-01-01 00:00:00", target_index.max(), freq="15min")
        series = series.reindex(full_index).fillna(0.0).rename("fossil_oil_generation_16_1_b_c_mw")
        series.to_csv(path, index_label="DateTime")
    return series.resample("h").mean().reindex(target_index).fillna(0.0)


def load_or_fetch_fossil_oil_capacity(target_index: pd.DatetimeIndex) -> pd.Series:
    path = DIAGNOSTICS_DIR / "fossil_oil_14_1_a_installed_capacity.csv"
    if path.exists():
        annual = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index().iloc[:, 0]
    else:
        annual = fetch_db_series(
            file_name="14.1.A",
            name="Capacity",
            type_="Installed",
            production_type="Fossil Oil",
            specification="PerType",
            start=target_index.min() - pd.Timedelta(days=370),
            end=target_index.max() + pd.Timedelta(days=370),
        ).rename("fossil_oil_installed_capacity_14_1_a_mw")
        annual.to_csv(path, index_label="DateTime")
    return expand_annual_capacity_by_year(annual, target_index)


def build_oil_market_active_share_from_previous_year(
    generation: pd.Series,
    capacity: pd.Series,
    target_index: pd.DatetimeIndex,
) -> tuple[pd.Series, list[dict[str, object]]]:
    yearly_max_generation = generation.groupby(generation.index.year).max()
    yearly_capacity = capacity.groupby(capacity.index.year).mean()
    target_years = sorted(set(target_index.year))
    result = pd.Series(index=target_index, dtype=float, name="fossil_oil_market_active_share")
    diagnostics = []
    for year in target_years:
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
                "year": year,
                "metric": "market_active_share",
                "value": share,
                "source": source,
                "source_year": source_year,
            }
        )
    return result.ffill().bfill().clip(lower=0, upper=1), diagnostics


def fetch_db_series(
    *,
    file_name: str,
    name: str,
    type_: str,
    production_type: str,
    specification: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
) -> pd.Series:
    from sqlalchemy import create_engine

    user = os.environ.get("UEE_DB_USER")
    password = os.environ.get("UEE_DB_PASSWORD")
    if not user or not password:
        raise RuntimeError("UEE_DB_USER and UEE_DB_PASSWORD must be set for DB fetches.")
    engine = create_engine(
        f"mysql://{user}:{password}@{os.environ.get('UEE_DB_HOST', DEFAULT_DB_HOST)}:"
        f"{int(os.environ.get('UEE_DB_PORT', DEFAULT_DB_PORT))}/ENTSOE"
    )
    spec_query = f"""
    SELECT TimeSeriesID
    FROM spec
    WHERE FileName = '{file_name}'
      AND Name = '{name}'
      AND Type = '{type_}'
      AND ProductionType = '{production_type}'
      AND Specification = '{specification}'
      AND OutMapCode IN ('DE-LU', 'DE_LU', 'DE')
    """
    spec = pd.read_sql_query(spec_query, engine)
    if spec.empty:
        raise RuntimeError(f"No DB spec found for {file_name}, {production_type}.")
    ids = ", ".join(str(int(value)) for value in spec["TimeSeriesID"].dropna().unique())
    values_query = f"""
    SELECT DateTime, Value
    FROM vals
    WHERE TimeSeriesID IN ({ids})
      AND DateTime BETWEEN '{start.strftime('%Y-%m-%d %H:%M:%S')}'
      AND '{end.strftime('%Y-%m-%d %H:%M:%S')}'
    ORDER BY DateTime
    """
    values = pd.read_sql_query(values_query, engine)
    values["DateTime"] = pd.to_datetime(values["DateTime"], errors="coerce")
    values["Value"] = pd.to_numeric(values["Value"], errors="coerce")
    values = values.dropna(subset=["DateTime", "Value"])
    return values.groupby("DateTime")["Value"].sum().sort_index()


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
