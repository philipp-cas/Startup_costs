from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine


ANALYSIS_ROOT = Path(__file__).resolve().parent
DIAGNOSTICS_DIR = ANALYSIS_ROOT / "results" / "diagnostics"
DEFAULT_DB_HOST = "132.252.60.112"
DEFAULT_DB_PORT = 3306


def main() -> None:
    DIAGNOSTICS_DIR.mkdir(parents=True, exist_ok=True)
    start = pd.Timestamp("2025-01-01 00:00:00")
    end = pd.Timestamp("2025-12-31 23:45:00")
    engine = create_engine(
        "mysql://"
        f"{os.environ['UEE_DB_USER']}:{os.environ['UEE_DB_PASSWORD']}"
        f"@{os.environ.get('UEE_DB_HOST', DEFAULT_DB_HOST)}:{int(os.environ.get('UEE_DB_PORT', DEFAULT_DB_PORT))}"
        "/ENTSOE"
    )

    generation_raw = fetch_generation_16_1_b_c(engine, start, end)
    generation = generation_raw.reindex(pd.date_range(start, end, freq="15min")).fillna(0.0)
    generation.name = generation_raw.name
    capacity = fetch_capacity_14_1_a(engine, start, end)
    capacity_15min = expand_annual_capacity_by_year(capacity, generation.index)

    raw_generation_path = DIAGNOSTICS_DIR / "fossil_oil_16_1_b_c_generation_2025_raw.csv"
    generation_path = DIAGNOSTICS_DIR / "fossil_oil_16_1_b_c_generation_2025_15min_zero_filled.csv"
    capacity_path = DIAGNOSTICS_DIR / "fossil_oil_14_1_a_installed_capacity.csv"
    summary_path = DIAGNOSTICS_DIR / "fossil_oil_generation_capacity_summary_2025.csv"

    generation_raw.to_csv(raw_generation_path, index_label="DateTime")
    generation.to_csv(generation_path, index_label="DateTime")
    capacity.to_csv(capacity_path, index_label="DateTime")

    summary = summarize(generation, capacity_15min)
    summary.to_csv(summary_path, index=False)

    print(f"Wrote {raw_generation_path}")
    print(f"Wrote {generation_path}")
    print(f"Wrote {capacity_path}")
    print(f"Wrote {summary_path}")
    print(summary.to_string(index=False))


def fetch_generation_16_1_b_c(engine, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    spec_query = """
    SELECT TimeSeriesID
    FROM spec
    WHERE FileName = '16.1.B&C'
      AND Name = 'Generation'
      AND Type = 'Actual'
      AND ProductionType = 'Fossil Oil'
      AND Specification = 'Generation'
      AND OutMapCode IN ('DE-LU', 'DE_LU')
    """
    spec = pd.read_sql_query(spec_query, engine)
    if spec.empty:
        raise RuntimeError("No 16.1.B&C Fossil Oil generation spec found for DE-LU.")
    values = fetch_vals(engine, spec["TimeSeriesID"], start, end)
    return values.rename("fossil_oil_generation_16_1_b_c_mw")


def fetch_capacity_14_1_a(engine, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    spec_query = """
    SELECT TimeSeriesID
    FROM spec
    WHERE FileName = '14.1.A'
      AND Name = 'Capacity'
      AND Type = 'Installed'
      AND ProductionType = 'Fossil Oil'
      AND Specification = 'PerType'
      AND OutMapCode IN ('DE-LU', 'DE_LU')
    """
    spec = pd.read_sql_query(spec_query, engine)
    if spec.empty:
        raise RuntimeError("No 14.1.A Fossil Oil installed-capacity spec found for DE-LU.")
    values = fetch_vals(
        engine,
        spec["TimeSeriesID"],
        start - pd.Timedelta(days=370),
        end + pd.Timedelta(days=370),
    )
    return values.rename("fossil_oil_installed_capacity_14_1_a_mw")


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
    return output.ffill()


def summarize(generation: pd.Series, capacity: pd.Series) -> pd.DataFrame:
    generation = generation.dropna()
    capacity = capacity.dropna()
    interval_hours = infer_interval_hours(generation.index)
    rows = [
        {
            "series": generation.name,
            "rows": int(generation.shape[0]),
            "mean_mw": float(generation.mean()),
            "p95_mw": float(generation.quantile(0.95)),
            "max_mw": float(generation.max()),
            "annual_twh": float(generation.sum() * interval_hours / 1_000_000),
        },
        {
            "series": capacity.name,
            "rows": int(capacity.shape[0]),
            "mean_mw": float(capacity.mean()),
            "p95_mw": float(capacity.quantile(0.95)),
            "max_mw": float(capacity.max()),
            "annual_twh": pd.NA,
        },
    ]
    if not generation.empty and not capacity.empty:
        aligned = pd.concat([generation.rename("generation"), capacity.rename("capacity")], axis=1).dropna()
        if not aligned.empty:
            rows.append(
                {
                    "series": "generation_to_14_1_a_capacity",
                    "rows": int(aligned.shape[0]),
                    "mean_mw": float((aligned["generation"] / aligned["capacity"]).mean()),
                    "p95_mw": float((aligned["generation"] / aligned["capacity"]).quantile(0.95)),
                    "max_mw": float((aligned["generation"] / aligned["capacity"]).max()),
                    "annual_twh": pd.NA,
                }
            )
    return pd.DataFrame(rows)


def infer_interval_hours(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 1.0
    diffs = index.to_series().sort_values().diff().dropna()
    if diffs.empty:
        return 1.0
    return float(diffs.mode().iloc[0] / pd.Timedelta(hours=1))


if __name__ == "__main__":
    main()
