from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from startup_costs.config import load_config  # noqa: E402


DEFAULT_DB_HOST = "132.252.60.112"
DEFAULT_DB_PORT = 3306
GERMANY_MAP_CODE = "DE_LU"
GERMANY_UNIT_MAP_CODES = ["DE(50Hertz)", "DE(Amprion)", "DE(TenneT GER)", "DE(TransnetBW)"]
DEFAULT_COMPARISON_FREQ = "15min"
ANALYSIS_ROOT = Path(__file__).resolve().parent
DIAGNOSTICS_DIR = ANALYSIS_ROOT / "results" / "diagnostics"
LOG_DIR = ANALYSIS_ROOT / "results" / "logs"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare ENTSO-E generation by production type with generation-unit sums."
    )
    parser.add_argument("--production-type", default="Fossil Gas")
    parser.add_argument("--map-code", default=GERMANY_MAP_CODE)
    parser.add_argument("--start-date", default="2025-01-01 00:00:00")
    parser.add_argument("--end-date", default="2025-12-31 23:45:00")
    parser.add_argument(
        "--comparison-freq",
        default=DEFAULT_COMPARISON_FREQ,
        help="Common comparison frequency. 16.1.A PT60M unit rows are expanded to this grid.",
    )
    parser.add_argument(
        "--production-type-file",
        default=None,
        help="Optional override for 16.1.B&C production-type generation CSV/XLSX.",
    )
    parser.add_argument(
        "--unit-generation-file",
        default=None,
        help="Optional existing 16.1.A unit-generation CSV/XLSX. If omitted, use --fetch-db.",
    )
    parser.add_argument(
        "--fetch-db",
        action="store_true",
        help="Fetch 16.1.A Actual Generation per Generation Unit from the UEE ENTSO-E DB.",
    )
    parser.add_argument(
        "--save-unit-raw",
        action="store_true",
        help="Save fetched unit-level raw rows. Can be large.",
    )
    args = parser.parse_args()

    DIAGNOSTICS_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = setup_logger(LOG_DIR / "compare_generation_sources.log")

    config = load_config()
    start = pd.Timestamp(args.start_date)
    end = pd.Timestamp(args.end_date)
    production_type = args.production_type
    safe_name = _safe_name(production_type)

    production_type_series = load_production_type_generation(
        config=config,
        path_override=args.production_type_file,
        production_type=production_type,
        start=start,
        end=end,
    )

    unit_raw = pd.DataFrame()
    unit_series = pd.Series(dtype=float, name="unit_generation_mw")
    if args.unit_generation_file:
        unit_raw = load_unit_generation_file(args.unit_generation_file)
        unit_series = aggregate_unit_generation(
            unit_raw,
            production_type,
            start,
            end,
            comparison_freq=args.comparison_freq,
        )
    elif args.fetch_db:
        unit_raw = fetch_unit_generation_from_db(
            production_type=production_type,
            map_code=args.map_code,
            start=start,
            end=end,
            logger=logger,
        )
        unit_series = aggregate_unit_generation(
            unit_raw,
            production_type,
            start,
            end,
            comparison_freq=args.comparison_freq,
        )
    else:
        logger.warning("No unit-generation source provided. Only production-type generation is summarized.")

    comparison = build_comparison(production_type_series, unit_series)
    summary = summarize_comparison(comparison)

    comparison_path = DIAGNOSTICS_DIR / f"generation_source_comparison_{safe_name}_2025.csv"
    summary_path = DIAGNOSTICS_DIR / f"generation_source_comparison_{safe_name}_2025_summary.csv"
    comparison.to_csv(comparison_path, index_label="DateTime")
    summary.to_csv(summary_path, index=False)

    if args.save_unit_raw and not unit_raw.empty:
        raw_path = DIAGNOSTICS_DIR / f"generation_unit_actual_16_1_a_{safe_name}_2025_raw.csv"
        unit_raw.to_csv(raw_path, index=False)
        logger.info("Saved fetched unit raw rows to %s.", raw_path)

    logger.info("Saved comparison to %s and summary to %s.", comparison_path, summary_path)
    print(summary.to_string(index=False))


def setup_logger(log_path: Path) -> logging.Logger:
    logger = logging.getLogger("compare_generation_sources")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    return logger


def load_production_type_generation(
    config: dict,
    path_override: str | None,
    production_type: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
) -> pd.Series:
    sources = config.get("parfum_default_sources", {})
    parfum_repo = Path(config["paths"]["parfum_repo"])
    path = Path(path_override) if path_override else parfum_repo / sources["generation_file"]
    column = f"{production_type}_Actual"

    frame = _read_table(path)
    if "DateTime" not in frame.columns:
        raise KeyError(f"{path} must contain a DateTime column.")
    if column not in frame.columns:
        raise KeyError(f"{path} does not contain expected column {column!r}.")

    frame["DateTime"] = _to_naive_datetime(frame["DateTime"])
    frame = frame.dropna(subset=["DateTime"]).set_index("DateTime").sort_index()
    series = pd.to_numeric(frame[column], errors="coerce").rename("production_type_generation_mw")
    return series.loc[(series.index >= start) & (series.index <= end)]


def load_unit_generation_file(path_value: str) -> pd.DataFrame:
    path = Path(path_value)
    frame = _read_table(path)
    if "DateTime" not in frame.columns:
        raise KeyError(f"{path} must contain a DateTime column.")
    frame["DateTime"] = _to_naive_datetime(frame["DateTime"])
    return frame.dropna(subset=["DateTime"])


def fetch_unit_generation_from_db(
    production_type: str,
    map_code: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
    logger: logging.Logger,
) -> pd.DataFrame:
    try:
        from sqlalchemy import create_engine
    except ImportError as exc:
        raise ImportError("DB fetch requires sqlalchemy and a MySQL driver installed.") from exc

    user = os.environ.get("UEE_DB_USER")
    password = os.environ.get("UEE_DB_PASSWORD")
    host = os.environ.get("UEE_DB_HOST", DEFAULT_DB_HOST)
    port = int(os.environ.get("UEE_DB_PORT", DEFAULT_DB_PORT))
    if not user or not password:
        raise ValueError("Set UEE_DB_USER and UEE_DB_PASSWORD to fetch 16.1.A from the UEE DB.")

    engine = create_engine(f"mysql://{user}:{password}@{host}:{port}/ENTSOE")
    map_variants = resolve_unit_map_codes(map_code)
    map_list = ", ".join(repr(value) for value in map_variants)
    start_sql = start.strftime("%Y-%m-%d %H:%M:%S")
    end_sql = end.strftime("%Y-%m-%d %H:%M:%S")

    spec_query = f"""
    SELECT *
    FROM spec
    WHERE (FileName = '16.1.A' OR Name = '16.1.A')
      AND Type = 'Actual'
      AND OutMapCode IN ({map_list})
      AND ProductionType = {production_type!r}
    """
    logger.info("Querying DB spec for 16.1.A, %s, map_codes=%s.", production_type, map_variants)
    spec = pd.read_sql_query(spec_query, engine)
    if spec.empty:
        raise ValueError(
            "No 16.1.A spec rows found. Check FileName/Name, OutMapCode, Type, and ProductionType filters."
        )

    ts_ids = tuple(int(value) for value in spec["TimeSeriesID"].dropna().unique())
    ts_list = ", ".join(str(value) for value in ts_ids)
    vals_query = f"""
    SELECT TimeSeriesID, DateTime, Value
    FROM vals
    WHERE TimeSeriesID IN ({ts_list})
      AND DateTime BETWEEN '{start_sql}' AND '{end_sql}'
    """
    logger.info("Querying DB vals for %d unit time series.", len(ts_ids))
    vals = pd.read_sql_query(vals_query, engine)
    if vals.empty:
        raise ValueError("No 16.1.A vals rows returned for the requested period.")

    data = vals.merge(spec, on="TimeSeriesID", how="left")
    if "OutMapCode" in data.columns:
        data["MapCode"] = data["OutMapCode"].astype(str).str.replace("-", "_", regex=False)
    return data


def aggregate_unit_generation(
    unit_raw: pd.DataFrame,
    production_type: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
    comparison_freq: str = DEFAULT_COMPARISON_FREQ,
) -> pd.Series:
    if unit_raw.empty:
        return pd.Series(dtype=float, name="unit_generation_mw")

    frame = unit_raw.copy()
    if "DateTime" not in frame.columns:
        raise KeyError("Unit-generation data must contain DateTime.")
    frame["DateTime"] = _to_naive_datetime(frame["DateTime"])
    frame = frame.loc[(frame["DateTime"] >= start) & (frame["DateTime"] <= end)].copy()

    if "ProductionType" in frame.columns:
        frame = frame.loc[frame["ProductionType"].eq(production_type)].copy()
    if frame.empty:
        return pd.Series(dtype=float, name="unit_generation_mw")

    value_col = _first_existing(frame, ["Value", "Actual", "Generation", "generation_mw", "unit_generation_mw"])
    if value_col:
        frame[value_col] = pd.to_numeric(frame[value_col], errors="coerce")
        if "ResolutionCode" in frame.columns:
            frame = expand_interval_rows_to_frequency(
                frame,
                value_col=value_col,
                target_freq=comparison_freq,
                end=end,
            )
        return (
            frame[value_col]
            .groupby(frame["DateTime"])
            .sum(min_count=1)
            .sort_index()
            .rename("unit_generation_mw")
        )

    numeric_columns = [
        column
        for column in frame.columns
        if column != "DateTime" and pd.api.types.is_numeric_dtype(frame[column])
    ]
    if not numeric_columns:
        raise KeyError("Could not identify unit-generation value columns.")
    return frame.set_index("DateTime")[numeric_columns].sum(axis=1, min_count=1).rename("unit_generation_mw")


def resolve_unit_map_codes(map_code: str) -> list[str]:
    normalized = map_code.replace("-", "_")
    if normalized in {"DE", "DE_LU"}:
        return GERMANY_UNIT_MAP_CODES
    return sorted({map_code, map_code.replace("_", "-")})


def expand_interval_rows_to_frequency(
    frame: pd.DataFrame,
    value_col: str,
    target_freq: str,
    end: pd.Timestamp,
) -> pd.DataFrame:
    """Expand interval-average MW rows to a common timestamp grid.

    The UEE DB stores German 16.1.A gas unit rows mostly as PT60M and some as
    PT15M. Repeating one hourly MW value onto four 15-minute timestamps preserves
    MWh when the later annual sum multiplies by 0.25 hours.
    """
    target_delta = pd.Timedelta(target_freq)
    expanded_frames = []
    for resolution_code, group in frame.groupby("ResolutionCode", dropna=False):
        interval = _resolution_code_to_timedelta(resolution_code) or target_delta
        steps = max(int(interval / target_delta), 1)
        for step in range(steps):
            shifted = group[["DateTime", value_col]].copy()
            shifted["DateTime"] = shifted["DateTime"] + step * target_delta
            shifted = shifted.loc[shifted["DateTime"] <= end]
            expanded_frames.append(shifted)
    if not expanded_frames:
        return frame[["DateTime", value_col]].copy()
    return pd.concat(expanded_frames, ignore_index=True)


def build_comparison(type_series: pd.Series, unit_series: pd.Series) -> pd.DataFrame:
    comparison = pd.concat([type_series, unit_series], axis=1).sort_index()
    comparison["difference_mw"] = (
        comparison["unit_generation_mw"] - comparison["production_type_generation_mw"]
    )
    comparison["ratio_unit_to_type"] = (
        comparison["unit_generation_mw"] / comparison["production_type_generation_mw"].replace(0, pd.NA)
    )
    return comparison


def summarize_comparison(comparison: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for column, label in [
        ("production_type_generation_mw", "16.1.B_C_production_type"),
        ("unit_generation_mw", "16.1.A_generation_units"),
        ("difference_mw", "unit_minus_production_type"),
    ]:
        if column not in comparison.columns or comparison[column].dropna().empty:
            continue
        series = comparison[column].dropna()
        interval_hours = _infer_interval_hours(series.index)
        rows.append(
            {
                "series": label,
                "rows": int(series.shape[0]),
                "first_timestamp": series.index.min(),
                "last_timestamp": series.index.max(),
                "interval_hours_used_for_energy": interval_hours,
                "annual_sum_2025_mwh": float(series.sum() * interval_hours),
                "annual_sum_2025_twh": float(series.sum() * interval_hours / 1_000_000),
                "mean_mw": float(series.mean()),
                "max_mw": float(series.max()),
            }
        )

    if {"production_type_generation_mw", "unit_generation_mw"}.issubset(comparison.columns):
        aligned = comparison[["production_type_generation_mw", "unit_generation_mw"]].dropna()
        if not aligned.empty:
            interval_hours = _infer_interval_hours(aligned.index)
            type_mwh = aligned["production_type_generation_mw"].sum() * interval_hours
            unit_mwh = aligned["unit_generation_mw"].sum() * interval_hours
            ratio = unit_mwh / type_mwh if type_mwh else pd.NA
            rows.append(
                {
                    "series": "aligned_unit_to_type_ratio",
                    "rows": int(aligned.shape[0]),
                    "first_timestamp": aligned.index.min(),
                    "last_timestamp": aligned.index.max(),
                    "interval_hours_used_for_energy": interval_hours,
                    "annual_sum_2025_mwh": ratio,
                    "annual_sum_2025_twh": pd.NA,
                    "mean_mw": float(
                        (
                            aligned["unit_generation_mw"]
                            / aligned["production_type_generation_mw"].replace(0, pd.NA)
                        ).mean()
                    ),
                    "max_mw": pd.NA,
                }
            )
    return pd.DataFrame(rows)


def _read_table(path: Path) -> pd.DataFrame:
    if not path.exists() and path.suffix.lower() in {".xlsx", ".xls"}:
        csv_fallback = path.with_suffix(".csv")
        if csv_fallback.exists():
            path = csv_fallback

    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    raise ValueError(f"Unsupported file type: {path}")


def _to_naive_datetime(values: pd.Series) -> pd.Series:
    return pd.to_datetime(values, utc=True, errors="coerce").dt.tz_localize(None)


def _first_existing(frame: pd.DataFrame, candidates: list[str]) -> str | None:
    for column in candidates:
        if column in frame.columns:
            return column
    return None


def _infer_interval_hours(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 1.0
    diffs = index.to_series().sort_values().diff().dropna()
    if diffs.empty:
        return 1.0
    return float(diffs.mode().iloc[0] / pd.Timedelta(hours=1))


def _resolution_code_to_timedelta(value: object) -> pd.Timedelta | None:
    if not isinstance(value, str):
        return None
    if value.startswith("PT") and value.endswith("M"):
        return pd.Timedelta(minutes=int(value.removeprefix("PT").removesuffix("M")))
    if value.startswith("PT") and value.endswith("H"):
        return pd.Timedelta(hours=int(value.removeprefix("PT").removesuffix("H")))
    return None


def _safe_name(value: str) -> str:
    return (
        value.lower()
        .replace("/", "_")
        .replace(" ", "_")
        .replace("-", "_")
        .replace("__", "_")
    )


if __name__ == "__main__":
    main()
