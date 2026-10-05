from __future__ import annotations

import argparse
import os
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_DIR = BASE_DIR / "inputs"
DEFAULT_DB_HOST = "132.252.60.112"
DEFAULT_DB_PORT = 3306

TECHNOLOGIES = {
    "gas": "Fossil Gas",
    "nuclear": "Nuclear unspecified",
    "hard_coal": "Fossil Hard coal",
    "lignite": "Fossil Brown coal/Lignite",
    "fossil_oil": "Fossil Oil",
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Fetch 16.1.B&C actual generation and 14.1.A installed capacity "
            "for all thermal technologies into this folder's input snapshot."
        )
    )
    parser.add_argument("--start-date", default="2023-01-01 00:00:00")
    parser.add_argument("--end-date", default="2025-12-31 23:45:00")
    parser.add_argument("--technologies", nargs="+", default=list(TECHNOLOGIES))
    args = parser.parse_args()

    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    start = pd.Timestamp(args.start_date)
    end = pd.Timestamp(args.end_date)
    label = date_label(start, end)
    target_index = pd.date_range(start, end, freq="15min")
    engine = create_engine(
        "mysql://"
        f"{os.environ['UEE_DB_USER']}:{os.environ['UEE_DB_PASSWORD']}"
        f"@{os.environ.get('UEE_DB_HOST', DEFAULT_DB_HOST)}:{int(os.environ.get('UEE_DB_PORT', DEFAULT_DB_PORT))}"
        "/ENTSOE"
    )

    long_frames = []
    summaries = []
    for technology in args.technologies:
        if technology not in TECHNOLOGIES:
            raise KeyError(f"Unknown technology: {technology}")
        production_type = TECHNOLOGIES[technology]

        generation_raw = fetch_generation_16_1_b_c(engine, production_type, start, end)
        generation = generation_raw.reindex(target_index).fillna(0.0)
        capacity_annual = fetch_capacity_14_1_a(
            engine,
            production_type,
            start - pd.Timedelta(days=370),
            end + pd.Timedelta(days=370),
        )
        capacity = expand_annual_capacity_by_year(capacity_annual, target_index)

        generation.name = f"{technology}_generation_16_1_b_c_mw"
        capacity_annual.name = f"{technology}_installed_capacity_14_1_a_mw"
        generation.to_csv(
            INPUT_DIR / f"{technology}_16_1_b_c_generation_{label}_15min_zero_filled.csv",
            index_label="DateTime",
        )
        capacity_annual.to_csv(INPUT_DIR / f"{technology}_14_1_a_installed_capacity.csv", index_label="DateTime")

        long_frame = pd.DataFrame(
            {
                "DateTime": target_index,
                "technology": technology,
                "production_type": production_type,
                "actual_generation_mw": generation.to_numpy(),
                "base_capacity_installed_total_mw": capacity.to_numpy(),
            }
        )
        long_frames.append(long_frame)
        summaries.append(
            {
                "technology": technology,
                "production_type": production_type,
                "generation_rows": int(generation.shape[0]),
                "generation_max_mw": float(generation.max()),
                "capacity_mean_mw": float(capacity.mean()),
            }
        )

    combined = pd.concat(long_frames, ignore_index=True)
    combined.to_csv(INPUT_DIR / f"thermal_generation_capacity_{label}_15min.csv", index=False)
    pd.DataFrame(summaries).to_csv(INPUT_DIR / f"thermal_generation_capacity_{label}_fetch_summary.csv", index=False)
    print(pd.DataFrame(summaries).to_string(index=False))


def date_label(start: pd.Timestamp, end: pd.Timestamp) -> str:
    return f"{start.year}_{end.year}"


def fetch_generation_16_1_b_c(
    engine,
    production_type: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
) -> pd.Series:
    spec_query = f"""
    SELECT TimeSeriesID
    FROM spec
    WHERE FileName = '16.1.B&C'
      AND Name = 'Generation'
      AND Type = 'Actual'
      AND ProductionType = {production_type!r}
      AND Specification = 'Generation'
      AND OutMapCode IN ('DE-LU', 'DE_LU')
    """
    spec = pd.read_sql_query(spec_query, engine)
    if spec.empty:
        raise RuntimeError(f"No 16.1.B&C generation spec found for {production_type}.")
    return fetch_vals(engine, spec["TimeSeriesID"], start, end).rename("actual_generation_mw")


def fetch_capacity_14_1_a(
    engine,
    production_type: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
) -> pd.Series:
    spec_query = f"""
    SELECT TimeSeriesID
    FROM spec
    WHERE FileName = '14.1.A'
      AND Name = 'Capacity'
      AND Type = 'Installed'
      AND ProductionType = {production_type!r}
      AND Specification = 'PerType'
      AND OutMapCode IN ('DE-LU', 'DE_LU')
    """
    spec = pd.read_sql_query(spec_query, engine)
    if spec.empty:
        raise RuntimeError(f"No 14.1.A installed-capacity spec found for {production_type}.")
    return fetch_vals(engine, spec["TimeSeriesID"], start, end).rename("installed_capacity_14_1_a_mw")


def fetch_vals(engine, ts_ids: pd.Series, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    ids = ", ".join(str(int(value)) for value in ts_ids.dropna().unique())
    query = f"""
    SELECT DateTime, Value
    FROM vals
    WHERE TimeSeriesID IN ({ids})
      AND DateTime BETWEEN '{start.strftime('%Y-%m-%d %H:%M:%S')}' AND '{end.strftime('%Y-%m-%d %H:%M:%S')}'
    ORDER BY DateTime
    """
    frame = pd.read_sql_query(query, engine)
    if frame.empty:
        return pd.Series(dtype=float)
    frame["DateTime"] = pd.to_datetime(frame["DateTime"], errors="coerce")
    frame["Value"] = pd.to_numeric(frame["Value"], errors="coerce")
    frame = frame.dropna(subset=["DateTime", "Value"])
    return frame.groupby("DateTime")["Value"].sum().sort_index()


def expand_annual_capacity_by_year(series: pd.Series, target_index: pd.DatetimeIndex) -> pd.Series:
    output = pd.Series(index=target_index, dtype=float, name=series.name)
    annual = pd.to_numeric(series, errors="coerce").dropna().sort_index()
    for timestamp, value in annual.items():
        effective_year = timestamp.year + 1 if timestamp.month == 12 and timestamp.day == 31 else timestamp.year
        output.loc[target_index.year == effective_year] = float(value)
    return output.ffill().bfill()


if __name__ == "__main__":
    main()
