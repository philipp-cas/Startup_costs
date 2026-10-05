from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from startup_costs.config import load_config  # noqa: E402


ANALYSIS_ROOT = Path(__file__).resolve().parent
DIAGNOSTICS_DIR = ANALYSIS_ROOT / "results" / "diagnostics"
FIGURES_DIR = ANALYSIS_ROOT / "results" / "figures"
DEFAULT_DB_HOST = "132.252.60.112"
DEFAULT_DB_PORT = 3306
DEFAULT_EFFECTIVE_MARKET_CAPACITY_MW = 21_500.0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build HTML diagnostics comparing gas generation, availability, and capacity sources."
    )
    parser.add_argument("--start-date", default="2025-01-01 00:00:00")
    parser.add_argument("--end-date", default="2025-12-31 23:45:00")
    parser.add_argument("--plot-freq", default="D", help="Resampling frequency for overview plots.")
    parser.add_argument(
        "--candidate-plot-freq",
        default="h",
        help="Resampling frequency for the single-panel generation versus availability-candidates plot.",
    )
    parser.add_argument("--history-start-date", default="2024-01-01 00:00:00")
    parser.add_argument("--history-end-date", default="2025-12-31 23:00:00")
    parser.add_argument("--history-plot-freq", default="h", help="Resampling frequency for the historical availability plot.")
    parser.add_argument(
        "--effective-market-capacity-mw",
        type=float,
        default=DEFAULT_EFFECTIVE_MARKET_CAPACITY_MW,
        help="Effective market-visible gas capacity used for scaled availability alternatives.",
    )
    parser.add_argument(
        "--fetch-energy-charts",
        action="store_true",
        help="Fetch Energy-Charts public_power and total_power gas benchmarks month by month.",
    )
    args = parser.parse_args()

    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    DIAGNOSTICS_DIR.mkdir(parents=True, exist_ok=True)

    config = load_config()
    start = pd.Timestamp(args.start_date)
    end = pd.Timestamp(args.end_date)
    history_start = pd.Timestamp(args.history_start_date)
    history_end = pd.Timestamp(args.history_end_date)

    generation = load_generation_comparison(start, end)
    energy_charts = load_or_fetch_energy_charts(start, end, fetch=args.fetch_energy_charts)
    if not energy_charts.empty:
        generation = generation.join(energy_charts.reindex(generation.index).ffill(), how="left")
    capacity = load_gas_capacity_availability(config, start, end)
    unit_capacity = load_gas_unit_capacity_latest_year(start, end)

    comparison = align_generation_capacity(
        generation,
        capacity,
        effective_market_capacity_mw=args.effective_market_capacity_mw,
    )
    summary = summarize_sources(comparison)
    summary_path = DIAGNOSTICS_DIR / "generation_availability_capacity_summary_fossil_gas_2025.csv"
    comparison_path = DIAGNOSTICS_DIR / "generation_availability_capacity_timeseries_fossil_gas_2025.csv"
    summary.to_csv(summary_path, index=False)
    comparison.to_csv(comparison_path, index_label="DateTime")

    overview = build_overview_dashboard(comparison, plot_freq=args.plot_freq)
    overview.write_html(
        FIGURES_DIR / "gas_generation_availability_capacity_dashboard_2025.html",
        include_plotlyjs="cdn",
    )

    duration = build_duration_curve(comparison)
    duration.write_html(
        FIGURES_DIR / "gas_generation_availability_capacity_duration_curves_2025.html",
        include_plotlyjs="cdn",
    )

    monthly = build_monthly_summary_chart(comparison)
    monthly.write_html(
        FIGURES_DIR / "gas_generation_availability_capacity_monthly_2025.html",
        include_plotlyjs="cdn",
    )

    availability_diagnostic = build_availability_diagnostic_chart(comparison, plot_freq=args.plot_freq)
    availability_diagnostic.write_html(
        FIGURES_DIR / "gas_availability_candidate_diagnostic_2025.html",
        include_plotlyjs="cdn",
    )

    candidate_overlay = build_generation_vs_available_capacity_candidates_chart(
        comparison,
        plot_freq=args.candidate_plot_freq,
    )
    candidate_overlay.write_html(
        FIGURES_DIR / "gas_actual_generation_vs_available_capacity_candidates_2025.html",
        include_plotlyjs="cdn",
    )

    history_capacity = add_availability_candidate_series(
        load_gas_capacity_availability(config, history_start, history_end),
        effective_market_capacity_mw=args.effective_market_capacity_mw,
    )
    history_generation = load_optional_generation_comparison(history_start, history_end)
    if not history_generation.empty:
        observed_generation = history_generation[["production_type_generation_mw"]]
        history_index = history_capacity.index.union(observed_generation.index).sort_values()
        history_capacity = history_capacity.reindex(history_index).ffill()
        history_capacity = history_capacity.join(observed_generation, how="left")
    history_summary = summarize_recommended_availability_by_year(history_capacity)
    history_summary_path = DIAGNOSTICS_DIR / "recommended_gas_availability_history_summary.csv"
    history_summary.to_csv(history_summary_path, index=False)
    history_fig = build_recommended_availability_history_chart(
        history_capacity,
        history_summary,
        plot_freq=args.history_plot_freq,
    )
    history_fig.write_html(
        FIGURES_DIR / "gas_recommended_availability_history.html",
        include_plotlyjs="cdn",
    )

    unit_fig = build_unit_capacity_ranking(unit_capacity)
    unit_fig.write_html(
        FIGURES_DIR / "gas_14_1_b_production_unit_capacity_ranking.html",
        include_plotlyjs="cdn",
    )

    print(f"Wrote {summary_path}")
    print(f"Wrote {comparison_path}")
    print(f"Wrote {history_summary_path}")
    print(f"Wrote HTML figures to {FIGURES_DIR}")


def load_generation_comparison(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    path = DIAGNOSTICS_DIR / "generation_source_comparison_fossil_gas_2025.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"Missing generation comparison file: {path}. Run compare_generation_sources.py first."
        )
    frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    return frame.loc[(frame.index >= start) & (frame.index <= end)]


def load_optional_generation_comparison(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    try:
        return load_generation_comparison(start, end)
    except FileNotFoundError as exc:
        print(f"Skipping optional historical generation overlay: {exc}")
        return pd.DataFrame()


def load_or_fetch_energy_charts(
    start: pd.Timestamp,
    end: pd.Timestamp,
    *,
    fetch: bool,
) -> pd.DataFrame:
    path = DIAGNOSTICS_DIR / "energy_charts_gas_generation_2025.csv"
    if path.exists() and not fetch:
        return pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    static = load_energy_charts_static_json_cache(start, end)
    if not static.empty and not fetch:
        static.to_csv(path, index_label="DateTime")
        return static
    if not fetch:
        return pd.DataFrame()

    result = static
    if result.empty:
        frames = []
        for source in ["public_power", "total_power"]:
            series = fetch_energy_charts_gas_series(source, start, end)
            if not series.empty:
                frames.append(series.rename(f"energy_charts_{source}_gas_mw"))
        result = pd.concat(frames, axis=1).sort_index() if frames else pd.DataFrame()
    if result.empty:
        return result
    result.to_csv(path, index_label="DateTime")
    return result


def load_energy_charts_static_json_cache(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    frames = []
    for source in ["public", "total", "entsoe"]:
        raw_path = DIAGNOSTICS_DIR / f"energy_charts_power_de_year_2025_{source}_raw.json"
        if not raw_path.exists():
            continue
        series = parse_energy_charts_static_json(raw_path)
        if not series.empty:
            frames.append(series.rename(f"energy_charts_{source}_gas_mw"))
    if not frames:
        return pd.DataFrame()
    result = pd.concat(frames, axis=1).sort_index()
    result = result[~result.index.duplicated(keep="last")]
    return result.loc[(result.index >= start) & (result.index <= end)]


def parse_energy_charts_static_json(path: Path) -> pd.Series:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if not payload:
        return pd.Series(dtype=float)
    timestamps = pd.to_datetime(payload[0].get("xAxisValues", []), unit="ms", utc=True).tz_convert(None)
    for entry in payload:
        name = localized_name(entry.get("name"))
        if name.lower().strip() == "fossil gas":
            data = pd.to_numeric(entry.get("data", []), errors="coerce")
            return pd.Series(data, index=timestamps, name=name)
    return pd.Series(dtype=float)


def localized_name(value: object) -> str:
    if isinstance(value, dict):
        return str(value.get("en") or value.get("de") or next(iter(value.values()), ""))
    if isinstance(value, list):
        return " | ".join(str(item) for item in value)
    return str(value)


def fetch_energy_charts_gas_series(source: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    chunks = []
    month_starts = pd.date_range(start.normalize(), end.normalize(), freq="MS")
    if start.normalize() not in month_starts:
        month_starts = pd.DatetimeIndex([start.normalize(), *month_starts])
    for month_start in month_starts:
        month_end = min(month_start + pd.offsets.MonthEnd(0), end.normalize())
        params = urllib.parse.urlencode(
            {
                "country": "de",
                "start": month_start.strftime("%Y-%m-%d"),
                "end": month_end.strftime("%Y-%m-%d"),
            }
        )
        url = f"https://api.energy-charts.info/{source}?{params}"
        payload = fetch_json_with_retries(url, retries=3, timeout_seconds=30)
        if payload:
            chunks.append(parse_energy_charts_gas_payload(payload))
    if not chunks:
        return pd.Series(dtype=float)
    series = pd.concat(chunks).sort_index()
    series = series[~series.index.duplicated(keep="last")]
    return series.loc[(series.index >= start) & (series.index <= end)]


def fetch_json_with_retries(url: str, retries: int, timeout_seconds: int) -> dict | None:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Startup-costs research script"})
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                return json.load(response)
        except Exception as exc:
            last_error = exc
            print(f"Energy-Charts request failed ({attempt}/{retries}): {url} -> {exc}")
            time.sleep(min(2 * attempt, 5))
    print(f"Skipping Energy-Charts URL after retries: {url}; last_error={last_error}")
    return None


def parse_energy_charts_gas_payload(payload: dict) -> pd.Series:
    timestamps = pd.to_datetime(payload.get("unix_seconds", []), unit="s", utc=True).tz_convert(None)
    for entry in payload.get("production_types", []):
        name = str(entry.get("name", "")).lower()
        if name in {"gas", "fossil gas"} or "gas" == name.strip():
            return pd.Series(pd.to_numeric(entry.get("data", []), errors="coerce"), index=timestamps)
    return pd.Series(dtype=float)


def load_gas_capacity_availability(config: dict, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    parfum_repo = Path(config["paths"]["parfum_repo"])
    installed = pd.Series(dtype=float, name="installed_capacity_production_type_mw")
    availability_factor = pd.Series(dtype=float, name="thermal_availability_factor")
    technical_available = pd.Series(dtype=float, name="technical_available_capacity_mw")
    try:
        installed = read_datetime_series(
            resolve_parfum_input(parfum_repo, "input_installed_capacity_2019_2030.csv"),
            "Fossil Gas_DE_LU",
            "installed_capacity_production_type_mw",
        )
        availability_factor = read_datetime_series(
            resolve_parfum_input(parfum_repo, "input_thermal_availability_2019_2030.csv"),
            "Fossil Gas_DE_LU",
            "thermal_availability_factor",
        )
        technical_available = (
            installed * availability_factor.reindex(installed.index).ffill().bfill()
        ).rename("technical_available_capacity_mw")
    except FileNotFoundError as exc:
        print(f"Skipping optional ParFUM reference series: {exc}")

    registered = read_csv_datetime_index(PROJECT_ROOT / "data" / "processed" / "gas_registered_availability.csv")
    production_unit_capacity = read_csv_datetime_index(
        PROJECT_ROOT / "data" / "processed" / "gas_production_unit_capacity.csv"
    )
    production_type_capacity_14_1_a = load_or_fetch_entsoe_14_1_a_capacity(start, end)

    hourly_index = pd.date_range(start.floor("h"), end.floor("h"), freq="h")
    result = pd.DataFrame(index=hourly_index)
    if not installed.empty:
        result = result.join(installed.reindex(hourly_index).ffill().bfill())
    if not availability_factor.empty:
        result = result.join(availability_factor.reindex(hourly_index).ffill().bfill())
    if not technical_available.empty:
        result = result.join(technical_available.reindex(hourly_index).ffill().bfill())
    if not production_type_capacity_14_1_a.empty:
        result = result.join(expand_annual_capacity_by_year(production_type_capacity_14_1_a, hourly_index))
    result = result.join(registered.reindex(hourly_index).ffill().bfill())
    result = result.join(production_unit_capacity.reindex(hourly_index).ffill().bfill())

    if {"gas_production_unit_capacity", "gas_outage_registered_unavailable_capacity"}.issubset(result.columns):
        result["production_unit_available_capacity_mw"] = (
            result["gas_production_unit_capacity"]
            - result["gas_outage_registered_unavailable_capacity"]
        ).clip(lower=0)

    result = result.rename(
        columns={
            "gas_outage_registered_capacity": "outage_registered_capacity_mw",
            "gas_outage_registered_available_capacity": "outage_registered_available_capacity_mw",
            "gas_outage_registered_unavailable_capacity": "outage_registered_unavailable_capacity_mw",
            "gas_production_unit_capacity": "production_unit_capacity_14_1_b_mw",
            "gas_production_unit_count": "production_unit_count_14_1_b",
        }
    )
    return result


def load_or_fetch_entsoe_14_1_a_capacity(start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    output_col = "installed_capacity_14_1_a_production_type_mw"
    path = DIAGNOSTICS_DIR / "entsoe_14_1_a_installed_capacity_per_production_type_fossil_gas.csv"
    if path.exists():
        frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
        if output_col in frame:
            return pd.to_numeric(frame[output_col], errors="coerce").rename(output_col)

    user = os.environ.get("UEE_DB_USER")
    password = os.environ.get("UEE_DB_PASSWORD")
    if not user or not password:
        print("Skipping ENTSO-E 14.1.A capacity fetch because UEE_DB_USER/UEE_DB_PASSWORD are not set.")
        return pd.Series(dtype=float, name=output_col)

    try:
        from sqlalchemy import create_engine
    except ImportError:
        print("Skipping ENTSO-E 14.1.A capacity fetch because sqlalchemy is not installed.")
        return pd.Series(dtype=float, name=output_col)

    host = os.environ.get("UEE_DB_HOST", DEFAULT_DB_HOST)
    port = int(os.environ.get("UEE_DB_PORT", DEFAULT_DB_PORT))
    engine = create_engine(f"mysql://{user}:{password}@{host}:{port}/ENTSOE")
    spec_query = """
    SELECT TimeSeriesID, FileName, Name, Type, ProductionType, Specification, Unit, ResolutionCode, OutMapCode
    FROM spec
    WHERE FileName = '14.1.A'
      AND Name = 'Capacity'
      AND Type = 'Installed'
      AND ProductionType = 'Fossil Gas'
      AND OutMapCode IN ('DE-LU', 'DE_LU')
    """
    spec = pd.read_sql_query(spec_query, engine)
    if spec.empty:
        print("Skipping ENTSO-E 14.1.A capacity fetch because no DE-LU Fossil Gas spec row was found.")
        return pd.Series(dtype=float, name=output_col)

    ts_ids = ", ".join(str(int(value)) for value in spec["TimeSeriesID"].dropna().unique())
    start_sql = (start - pd.Timedelta(days=370)).strftime("%Y-%m-%d %H:%M:%S")
    end_sql = (end + pd.Timedelta(days=370)).strftime("%Y-%m-%d %H:%M:%S")
    vals_query = f"""
    SELECT TimeSeriesID, DateTime, Value
    FROM vals
    WHERE TimeSeriesID IN ({ts_ids})
      AND DateTime BETWEEN '{start_sql}' AND '{end_sql}'
    ORDER BY DateTime
    """
    vals = pd.read_sql_query(vals_query, engine)
    if vals.empty:
        print("Skipping ENTSO-E 14.1.A capacity fetch because no vals rows were returned.")
        return pd.Series(dtype=float, name=output_col)

    vals["DateTime"] = pd.to_datetime(vals["DateTime"], errors="coerce")
    vals[output_col] = pd.to_numeric(vals["Value"], errors="coerce")
    vals = vals.dropna(subset=["DateTime", output_col]).sort_values("DateTime")
    result = vals.groupby("DateTime")[output_col].sum().rename(output_col)
    result.to_csv(path, index_label="DateTime")
    print(f"Wrote {path}")
    return result


def expand_annual_capacity_by_year(series: pd.Series, target_index: pd.DatetimeIndex) -> pd.Series:
    output = pd.Series(index=target_index, dtype=float, name=series.name)
    annual = pd.to_numeric(series, errors="coerce").dropna().sort_index()
    for timestamp, value in annual.items():
        effective_year = installed_capacity_effective_year(pd.Timestamp(timestamp))
        mask = target_index.year == effective_year
        output.loc[mask] = float(value)
    return output.ffill()


def installed_capacity_effective_year(timestamp: pd.Timestamp) -> int:
    # ENTSO-E 14.1.A is published before the year it refers to and represents
    # installed capacity effectively present on January 1 of the following year.
    if timestamp.month == 12 and timestamp.day == 31:
        return timestamp.year + 1
    return timestamp.year


def load_gas_unit_capacity_latest_year(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    path = PROJECT_ROOT / "data" / "external" / "entsoe_gas_production_unit_capacity_units.csv"
    frame = pd.read_csv(path, parse_dates=["period_start", "period_end"])
    frame["capacity_mw"] = pd.to_numeric(frame["capacity_mw"], errors="coerce")
    frame = frame.dropna(subset=["production_unit_id", "capacity_mw", "period_start", "period_end"])
    mask = (frame["period_start"] <= end) & (frame["period_end"] > start)
    frame = frame.loc[mask].copy()
    frame = frame.sort_values(["production_unit_id", "period_start"]).drop_duplicates(
        subset=["production_unit_id"], keep="last"
    )
    frame = frame.sort_values("capacity_mw", ascending=False).reset_index(drop=True)
    frame["rank"] = frame.index + 1
    frame["capacity_share"] = frame["capacity_mw"] / frame["capacity_mw"].sum()
    frame["cumulative_capacity_share"] = frame["capacity_share"].cumsum()
    return frame


def align_generation_capacity(
    generation: pd.DataFrame,
    capacity: pd.DataFrame,
    effective_market_capacity_mw: float = DEFAULT_EFFECTIVE_MARKET_CAPACITY_MW,
) -> pd.DataFrame:
    result = generation.join(capacity.reindex(generation.index).ffill().bfill(), how="left")
    result = add_availability_candidate_series(
        result,
        effective_market_capacity_mw=effective_market_capacity_mw,
    )
    capacity_columns = capacity_candidate_columns(result)
    for column in capacity_columns:
        result[f"headroom_vs_type_generation__{column}"] = result[column] - result["production_type_generation_mw"]
        result[f"type_generation_to__{column}"] = (
            result["production_type_generation_mw"] / result[column].replace(0, pd.NA)
        )
        if "unit_generation_mw" in result:
            result[f"unit_generation_to__{column}"] = (
                result["unit_generation_mw"] / result[column].replace(0, pd.NA)
            )
    return result


def add_availability_candidate_series(
    result: pd.DataFrame,
    effective_market_capacity_mw: float = DEFAULT_EFFECTIVE_MARKET_CAPACITY_MW,
) -> pd.DataFrame:
    result = result.copy()
    if {
        "installed_capacity_14_1_a_production_type_mw",
        "outage_registered_unavailable_capacity_mw",
    }.issubset(result.columns):
        result["available_capacity_14_1_a_minus_outages_mw"] = (
            result["installed_capacity_14_1_a_production_type_mw"]
            - result["outage_registered_unavailable_capacity_mw"]
        ).clip(lower=0)
    if {
        "installed_capacity_14_1_a_production_type_mw",
        "outage_registered_available_capacity_mw",
        "outage_registered_capacity_mw",
    }.issubset(result.columns):
        result["availability_factor_outage_available_to_14_1_a"] = (
            result["outage_registered_available_capacity_mw"]
            / result["installed_capacity_14_1_a_production_type_mw"].replace(0, pd.NA)
        ).clip(lower=0, upper=1)
        outage_factor = (
            result["outage_registered_available_capacity_mw"]
            / result["outage_registered_capacity_mw"].replace(0, pd.NA)
        ).clip(lower=0, upper=1)
        result["available_capacity_14_1_a_scaled_by_outage_factor_mw"] = (
            result["installed_capacity_14_1_a_production_type_mw"] * outage_factor
        )
        result["available_capacity_effective_market_outage_rate_mw"] = (
            effective_market_capacity_mw * outage_factor
        )
    if {
        "production_unit_available_capacity_mw",
        "production_unit_capacity_14_1_b_mw",
    }.issubset(result.columns):
        unit_factor = (
            result["production_unit_available_capacity_mw"]
            / result["production_unit_capacity_14_1_b_mw"].replace(0, pd.NA)
        ).clip(lower=0, upper=1)
        result["available_capacity_effective_market_14_1_b_unit_rate_mw"] = (
            effective_market_capacity_mw * unit_factor
        )
    return result


def summarize_sources(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for column in [
        "production_type_generation_mw",
        "unit_generation_mw",
        "energy_charts_public_gas_mw",
        "energy_charts_total_gas_mw",
        "energy_charts_entsoe_gas_mw",
        "energy_charts_public_power_gas_mw",
        "energy_charts_total_power_gas_mw",
        *capacity_candidate_columns(df),
    ]:
        if column not in df or df[column].dropna().empty:
            continue
        series = pd.to_numeric(df[column], errors="coerce").dropna()
        interval_hours = infer_interval_hours(series.index)
        is_generation = column in {
            "production_type_generation_mw",
            "unit_generation_mw",
            "energy_charts_public_gas_mw",
            "energy_charts_total_gas_mw",
            "energy_charts_entsoe_gas_mw",
            "energy_charts_public_power_gas_mw",
            "energy_charts_total_power_gas_mw",
        }
        rows.append(
            {
                "series": column,
                "rows": int(series.shape[0]),
                "mean_mw": float(series.mean()),
                "p05_mw": float(series.quantile(0.05)),
                "p50_mw": float(series.quantile(0.50)),
                "p95_mw": float(series.quantile(0.95)),
                "max_mw": float(series.max()),
                "annual_energy_twh_if_generation": float(series.sum() * interval_hours / 1_000_000)
                if is_generation
                else pd.NA,
            }
        )
    return pd.DataFrame(rows)


def build_overview_dashboard(df: pd.DataFrame, plot_freq: str) -> go.Figure:
    plot = resample_for_plot(df, plot_freq)
    capacity_columns = plot_capacity_candidate_columns(plot)
    ratio_columns = [f"type_generation_to__{column}" for column in capacity_columns]

    fig = make_subplots(
        rows=5,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        row_heights=[0.24, 0.20, 0.18, 0.18, 0.18],
        specs=[
            [{"type": "table"}],
            [{"type": "xy"}],
            [{"type": "xy"}],
            [{"type": "xy"}],
            [{"type": "xy"}],
        ],
        subplot_titles=[
            "Aggregated 2025 gas generation by source",
            "Generation: production type versus aggregated generation units",
            "Capacity and availability options",
            "Remaining capacity after observed gas generation",
            "Observed generation divided by capacity or availability",
        ],
    )
    add_generation_energy_table(fig, df, row=1)

    for column in generation_columns(plot):
        add_line(fig, plot, column, 2, short_label(column), generation_colors().get(column), legend_id="legend")

    colors = candidate_colors()
    for column in capacity_columns:
        add_line(fig, plot, column, 3, short_label(column), colors.get(column), legend_id="legend2")

    for column in capacity_columns:
        headroom_column = f"headroom_vs_type_generation__{column}"
        add_line(
            fig,
            plot,
            headroom_column,
            4,
            f"Remaining: {short_label(column)}",
            colors.get(column),
            hover_label=f"Remaining: {short_label(column)}",
            legend_id="legend3",
        )

    for column in ratio_columns:
        source_column = column.replace("type_generation_to__", "")
        add_line(
            fig,
            plot,
            column,
            5,
            f"Generation / {short_label(source_column)}",
            colors.get(source_column),
            legend_id="legend4",
        )
    if not plot.empty:
        fig.add_trace(
            go.Scatter(
                x=[plot.index.min(), plot.index.max()],
                y=[1.0, 1.0],
                mode="lines",
                name="Ratio reference = 1",
                line=dict(color="black", dash="dot"),
                legend="legend4",
                hoverinfo="skip",
            ),
            row=5,
            col=1,
        )
    fig.update_layout(
        title="Gas generation, availability, and capacity source comparison, 2025",
        hovermode="x unified",
        height=1600,
        margin=dict(r=330, b=80),
        legend=dict(
            title="Generation",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=1,
            yanchor="top",
            font=dict(size=12),
        ),
        legend2=dict(
            title="Capacity and availability",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=0.73,
            yanchor="top",
            font=dict(size=12),
        ),
        legend3=dict(
            title="Remaining capacity",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=0.47,
            yanchor="top",
            font=dict(size=12),
        ),
        legend4=dict(
            title="Ratios",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=0.22,
            yanchor="top",
            font=dict(size=12),
        ),
    )
    fig.update_yaxes(title_text="MW", row=2, col=1)
    fig.update_yaxes(title_text="MW", row=3, col=1)
    fig.update_yaxes(title_text="MW", row=4, col=1)
    fig.update_yaxes(title_text="ratio", row=5, col=1)
    return fig


def add_generation_energy_table(fig: go.Figure, df: pd.DataFrame, row: int) -> None:
    table = summarize_generation_energy(df)
    fig.add_trace(
        go.Table(
            columnwidth=[4.5, 0.9, 1.1, 1.5],
            header=dict(
                values=["Generation time series", "Rows", "Mean MW", "Aggregated 2025 TWh"],
                fill_color="#f2f2f2",
                align="left",
                font=dict(size=12),
                height=28,
            ),
            cells=dict(
                values=[
                    table["label"],
                    table["rows"],
                    table["mean_mw"].map(lambda value: f"{value:,.1f}"),
                    table["annual_generation_twh"].map(lambda value: f"{value:,.2f}"),
                ],
                align="left",
                font=dict(size=11),
                height=26,
            ),
        ),
        row=row,
        col=1,
    )


def summarize_generation_energy(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for column in generation_columns(df):
        series = pd.to_numeric(df[column], errors="coerce").dropna()
        if series.empty:
            continue
        interval_hours = infer_interval_hours(series.index)
        rows.append(
            {
                "label": short_label(column),
                "rows": int(series.shape[0]),
                "mean_mw": float(series.mean()),
                "annual_generation_twh": float(series.sum() * interval_hours / 1_000_000),
            }
        )
    return pd.DataFrame(rows)


def build_duration_curve(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    columns = [*generation_columns(df), *plot_capacity_candidate_columns(df)]
    colors = {**generation_colors(), **candidate_colors()}
    for column in columns:
        if column not in df:
            continue
        values = pd.to_numeric(df[column], errors="coerce").dropna().sort_values(ascending=False).reset_index(drop=True)
        if values.empty:
            continue
        exceedance = (values.index + 1) / len(values) * 100
        fig.add_trace(
            go.Scatter(
                x=exceedance,
                y=values,
                mode="lines",
                name=short_label(column),
                line=line_style(column, colors.get(column)),
                hovertemplate=(
                    f"{short_label(column)}<br>"
                    "exceeded in %{x:.1f}% of intervals<br>"
                    "value=%{y:,.1f} MW<extra></extra>"
                ),
            )
        )
    fig.update_layout(
        title="Duration curves: generation versus capacity and availability options",
        xaxis_title="Share of 2025 intervals exceeded (%)",
        yaxis_title="MW",
        hovermode="x unified",
        height=750,
        margin=dict(r=330),
        legend=dict(
            title="Generation, capacity, and availability",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=1,
            yanchor="top",
            font=dict(size=12),
        ),
    )
    return fig


def build_monthly_summary_chart(df: pd.DataFrame) -> go.Figure:
    monthly = df[[*generation_columns(df), *plot_capacity_candidate_columns(df)]].resample("MS").mean()
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.09,
        subplot_titles=[
            "Monthly average generation, capacity, and availability",
            "Observed generation as share of capacity or availability",
        ],
    )
    colors = {**generation_colors(), **candidate_colors()}
    for column in [*generation_columns(monthly), *plot_capacity_candidate_columns(monthly)]:
        add_line(fig, monthly, column, 1, short_label(column), colors.get(column), legend_id="legend")
    for column in plot_capacity_candidate_columns(monthly):
        ratio = monthly["production_type_generation_mw"] / monthly[column].replace(0, pd.NA)
        fig.add_trace(
            go.Scatter(
                x=monthly.index,
                y=ratio,
                mode="lines+markers",
                name=f"Generation / {short_label(column)}",
                line=line_style(column, colors.get(column)),
                legend="legend2",
                hovertemplate=(
                    f"Generation / {short_label(column)}<br>"
                    "%{x|%Y-%m}: %{y:.3f}<extra></extra>"
                ),
            ),
            row=2,
            col=1,
        )
    fig.add_hline(y=1.0, row=2, col=1, line_dash="dot", line_color="black")
    fig.update_layout(
        title="Monthly gas generation and capacity source comparison",
        height=850,
        hovermode="x unified",
        margin=dict(r=330, b=80),
        legend=dict(
            title="Monthly average MW",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=1,
            yanchor="top",
            font=dict(size=12),
        ),
        legend2=dict(
            title="Generation ratios",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=0.43,
            yanchor="top",
            font=dict(size=12),
        ),
    )
    fig.update_yaxes(title_text="MW", row=1, col=1)
    fig.update_yaxes(title_text="ratio", row=2, col=1)
    return fig


def build_availability_diagnostic_chart(df: pd.DataFrame, plot_freq: str) -> go.Figure:
    availability_columns = availability_candidate_columns(df)
    table = summarize_availability_adequacy(df, availability_columns)
    plot = resample_for_plot(df[["production_type_generation_mw", *availability_columns]], plot_freq)
    margins = pd.DataFrame(index=df.index)
    for column in availability_columns:
        margins[f"margin__{column}"] = df[column] - df["production_type_generation_mw"]
    margins_plot = resample_for_plot(margins, plot_freq)

    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=False,
        vertical_spacing=0.08,
        specs=[[{"type": "xy"}], [{"type": "xy"}], [{"type": "table"}]],
        row_heights=[0.42, 0.34, 0.24],
        subplot_titles=[
            "Observed gas generation versus availability options",
            "Remaining available capacity after observed generation",
            "Adequacy check against observed 16.1.B&C generation",
        ],
    )
    colors = {**generation_colors(), **candidate_colors()}
    add_line(
        fig,
        plot,
        "production_type_generation_mw",
        1,
        short_label("production_type_generation_mw"),
        generation_colors().get("production_type_generation_mw"),
        legend_id="legend",
    )
    for column in availability_columns:
        add_line(fig, plot, column, 1, short_label(column), colors.get(column), legend_id="legend")

    for column in availability_columns:
        margin_column = f"margin__{column}"
        add_line(
            fig,
            margins_plot,
            margin_column,
            2,
            f"Margin: {short_label(column)}",
            colors.get(column),
            hover_label=f"Margin: {short_label(column)}",
            legend_id="legend2",
        )
    fig.add_hline(y=0.0, row=2, col=1, line_dash="dot", line_color="black")

    fig.add_trace(
        go.Table(
            header=dict(
                values=[
                    "Availability option",
                    "Mean MW",
                    "Min margin MW",
                    "Intervals generation exceeds availability",
                    "Share",
                    "Highest generation / availability",
                ],
                align="left",
            ),
            cells=dict(
                values=[
                    table["label"],
                    table["mean_mw"].map("{:,.0f}".format),
                    table["min_margin_mw"].map("{:,.0f}".format),
                    table["intervals_generation_above"].map("{:,.0f}".format),
                    table["share_generation_above"].map("{:.2%}".format),
                    table["max_generation_to_available"].map("{:.3f}".format),
                ],
                align="left",
            ),
        ),
        row=3,
        col=1,
    )
    fig.update_layout(
        title="Gas availability option adequacy diagnostic, 2025",
        height=1050,
        hovermode="x unified",
        margin=dict(r=330, b=80),
        legend=dict(
            title="Generation and availability",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=1,
            yanchor="top",
            font=dict(size=12),
        ),
        legend2=dict(
            title="Remaining capacity",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=0.55,
            yanchor="top",
            font=dict(size=12),
        ),
    )
    fig.update_yaxes(title_text="MW", row=1, col=1)
    fig.update_yaxes(title_text="MW", row=2, col=1)
    return fig


def build_generation_vs_available_capacity_candidates_chart(df: pd.DataFrame, plot_freq: str) -> go.Figure:
    columns = ["production_type_generation_mw", *availability_candidate_columns(df)]
    columns = [column for column in columns if column in df.columns and not df[column].dropna().empty]
    plot = resample_for_plot(df[columns], plot_freq)
    factor_columns = availability_factor_candidate_columns(df)
    factor_plot = resample_for_plot(df[factor_columns], plot_freq) if factor_columns else pd.DataFrame()

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        row_heights=[0.72, 0.28],
        subplot_titles=[
            "Actual generation and available-capacity candidates",
            "Availability factors behind selected candidates",
        ],
    )
    colors = {**generation_colors(), **candidate_colors()}
    for column in columns:
        line_width = 3 if column == "production_type_generation_mw" else 1.8
        line = line_style(column, colors.get(column)) or {}
        line["width"] = line_width
        fig.add_trace(
            go.Scatter(
                x=plot.index,
                y=plot[column],
                mode="lines",
                name=short_label(column),
                line=line,
                hovertemplate=f"{full_label(column)}<br>%{{x}}<br>%{{y:,.1f}} MW<extra></extra>",
            ),
            row=1,
            col=1,
        )
    for column in factor_columns:
        if column not in factor_plot or factor_plot[column].dropna().empty:
            continue
        fig.add_trace(
            go.Scatter(
                x=factor_plot.index,
                y=factor_plot[column],
                mode="lines",
                name=short_label(column),
                line=dict(color=colors.get(column), width=2),
                legend="legend2",
                hovertemplate=f"{full_label(column)}<br>%{{x}}<br>%{{y:.1%}}<extra></extra>",
            ),
            row=2,
            col=1,
        )
    fig.add_hline(y=1.0, row=2, col=1, line_dash="dot", line_color="black")

    fig.update_layout(
        title="Actual gas generation versus available-capacity candidates, 2025",
        height=950,
        hovermode="x unified",
        margin=dict(r=360, b=80),
        legend=dict(
            title="MW time series",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=1,
            yanchor="top",
            font=dict(size=12),
        ),
        legend2=dict(
            title="Availability factors",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=0.28,
            yanchor="top",
            font=dict(size=12),
        ),
    )
    fig.update_xaxes(title_text="Time", row=2, col=1)
    fig.update_yaxes(title_text="MW", row=1, col=1)
    fig.update_yaxes(title_text="factor", tickformat=".0%", row=2, col=1)
    return fig


def build_recommended_availability_history_chart(
    df: pd.DataFrame,
    annual_summary: pd.DataFrame,
    plot_freq: str,
) -> go.Figure:
    recommended = "available_capacity_14_1_a_scaled_by_outage_factor_mw"
    generation_column = "production_type_generation_mw"
    comparison_columns = [
        "installed_capacity_14_1_a_production_type_mw",
        recommended,
        "available_capacity_effective_market_outage_rate_mw",
        "available_capacity_effective_market_14_1_b_unit_rate_mw",
        "available_capacity_14_1_a_minus_outages_mw",
        "outage_registered_available_capacity_mw",
        "production_unit_available_capacity_mw",
    ]
    comparison_columns = [column for column in comparison_columns if column in df.columns]
    plot_columns = [*comparison_columns]
    if generation_column in df.columns:
        plot_columns = [generation_column, *plot_columns]
    plot = resample_for_plot(df[plot_columns], plot_freq)

    factor = pd.DataFrame(index=df.index)
    if {"outage_registered_available_capacity_mw", "outage_registered_capacity_mw"}.issubset(df.columns):
        factor["outage_availability_rate"] = (
            df["outage_registered_available_capacity_mw"]
            / df["outage_registered_capacity_mw"].replace(0, pd.NA)
        ).clip(lower=0, upper=1)
    if "availability_factor_outage_available_to_14_1_a" in df.columns:
        factor["outage_available_to_14_1_a"] = df["availability_factor_outage_available_to_14_1_a"]
    factor_plot = resample_for_plot(factor, plot_freq)

    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=False,
        vertical_spacing=0.08,
        specs=[[{"type": "xy"}], [{"type": "xy"}], [{"type": "table"}]],
        row_heights=[0.46, 0.24, 0.30],
        subplot_titles=[
            "Observed gas generation versus recommended availability method",
            "Outage-report availability rate used for scaling",
            "Annual summary",
        ],
    )
    colors = candidate_colors()
    if generation_column in plot:
        add_line(
            fig,
            plot,
            generation_column,
            1,
            "Observed ENTSO-E 16.1.B&C generation by type",
            generation_colors().get(generation_column),
            hover_label=full_label(generation_column),
            legend_id="legend",
        )
    for column in comparison_columns:
        name = (
            "Recommended availability: 14.1.A capacity times outage availability rate"
            if column == recommended
            else short_label(column)
        )
        add_line(
            fig,
            plot,
            column,
            1,
            name,
            colors.get(column),
            hover_label=full_label(column),
            legend_id="legend",
        )
    if "outage_availability_rate" in factor_plot:
        fig.add_trace(
            go.Scatter(
                x=factor_plot.index,
                y=factor_plot["outage_availability_rate"],
                mode="lines",
                name="Outage availability rate",
                line=dict(color="#17becf", width=3),
                legend="legend2",
                hovertemplate="Outage availability rate<br>%{x}<br>%{y:.1%}<extra></extra>",
            ),
            row=2,
            col=1,
        )
    if "outage_available_to_14_1_a" in factor_plot:
        fig.add_trace(
            go.Scatter(
                x=factor_plot.index,
                y=factor_plot["outage_available_to_14_1_a"],
                mode="lines",
                name="Outage-covered available / 14.1.A installed",
                line=dict(color="#8c564b", width=2),
                legend="legend2",
                hovertemplate="Outage-covered available / 14.1.A installed<br>%{x}<br>%{y:.1%}<extra></extra>",
            ),
            row=2,
            col=1,
        )
    fig.add_hline(y=1.0, row=2, col=1, line_dash="dot", line_color="black")

    table = annual_summary.copy()
    if table.empty:
        table = pd.DataFrame(
            columns=[
                "year",
                "installed_capacity_14_1_a_mean_mw",
                "recommended_available_mean_mw",
                "recommended_available_p05_mw",
                "recommended_available_min_mw",
                "observed_generation_p99_mw",
                "observed_generation_max_mw",
                "outage_availability_rate_mean",
            ]
        )
    fig.add_trace(
        go.Table(
            header=dict(
                values=[
                    "Year",
                    "14.1.A installed MW",
                    "Recommended mean MW",
                    "Recommended p05 MW",
                    "Recommended min MW",
                    "Observed generation p99 MW",
                    "Observed generation max MW",
                    "Mean outage availability rate",
                ],
                align="left",
            ),
            cells=dict(
                values=[
                    table["year"],
                    table["installed_capacity_14_1_a_mean_mw"].map(format_optional_mw),
                    table["recommended_available_mean_mw"].map(format_optional_mw),
                    table["recommended_available_p05_mw"].map(format_optional_mw),
                    table["recommended_available_min_mw"].map(format_optional_mw),
                    table["observed_generation_p99_mw"].map(format_optional_mw),
                    table["observed_generation_max_mw"].map(format_optional_mw),
                    table["outage_availability_rate_mean"].map(format_optional_percent),
                ],
                align="left",
            ),
        ),
        row=3,
        col=1,
    )

    fig.update_layout(
        title="Historical check of recommended gas availability input",
        height=1050,
        hovermode="x unified",
        margin=dict(r=360, b=80),
        legend=dict(
            title="Capacity and availability",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=1,
            yanchor="top",
            font=dict(size=12),
        ),
        legend2=dict(
            title="Scaling factor",
            orientation="v",
            x=1.02,
            xanchor="left",
            y=0.48,
            yanchor="top",
            font=dict(size=12),
        ),
    )
    fig.update_yaxes(title_text="MW", row=1, col=1)
    fig.update_yaxes(title_text="availability rate", tickformat=".0%", row=2, col=1)
    return fig


def summarize_recommended_availability_by_year(df: pd.DataFrame) -> pd.DataFrame:
    required = {
        "installed_capacity_14_1_a_production_type_mw",
        "available_capacity_14_1_a_scaled_by_outage_factor_mw",
        "outage_registered_available_capacity_mw",
        "outage_registered_capacity_mw",
    }
    if not required.issubset(df.columns):
        return pd.DataFrame()

    frame = df.copy()
    frame["year"] = frame.index.year
    frame["outage_availability_rate"] = (
        frame["outage_registered_available_capacity_mw"]
        / frame["outage_registered_capacity_mw"].replace(0, pd.NA)
    ).clip(lower=0, upper=1)
    recommended = frame["available_capacity_14_1_a_scaled_by_outage_factor_mw"]
    frame = frame.assign(recommended_available_mw=recommended)
    rows = []
    for year, group in frame.groupby("year"):
        valid = group.dropna(
            subset=[
                "installed_capacity_14_1_a_production_type_mw",
                "recommended_available_mw",
                "outage_availability_rate",
            ]
        )
        if valid.empty:
            continue
        generation = pd.to_numeric(group.get("production_type_generation_mw"), errors="coerce").dropna()
        rows.append(
            {
                "year": int(year),
                "valid_intervals": int(valid.shape[0]),
                "installed_capacity_14_1_a_mean_mw": float(
                    valid["installed_capacity_14_1_a_production_type_mw"].mean()
                ),
                "recommended_available_mean_mw": float(valid["recommended_available_mw"].mean()),
                "recommended_available_p05_mw": float(valid["recommended_available_mw"].quantile(0.05)),
                "recommended_available_min_mw": float(valid["recommended_available_mw"].min()),
                "recommended_available_max_mw": float(valid["recommended_available_mw"].max()),
                "outage_availability_rate_mean": float(valid["outage_availability_rate"].mean()),
                "outage_availability_rate_p05": float(valid["outage_availability_rate"].quantile(0.05)),
                "outage_availability_rate_min": float(valid["outage_availability_rate"].min()),
                "observed_generation_p99_mw": float(generation.quantile(0.99)) if not generation.empty else pd.NA,
                "observed_generation_max_mw": float(generation.max()) if not generation.empty else pd.NA,
            }
        )
    return pd.DataFrame(rows)


def build_unit_capacity_ranking(unit_capacity: pd.DataFrame) -> go.Figure:
    top = unit_capacity.head(60).copy()
    bar_data = top.sort_values("capacity_mw", ascending=True)
    fig = make_subplots(
        rows=2,
        cols=1,
        vertical_spacing=0.08,
        subplot_titles=[
            "Largest ENTSO-E 14.1.B gas production units",
            "Cumulative share of ENTSO-E 14.1.B unit capacity",
        ],
    )
    bar_labels = bar_data["production_unit_name"].fillna(bar_data["production_unit_id"])
    fig.add_trace(
        go.Bar(
            x=bar_data["capacity_mw"],
            y=bar_labels,
            orientation="h",
            customdata=bar_data[["production_unit_id", "generation_unit_count"]],
            hovertemplate=(
                "%{y}<br>capacity=%{x:.1f} MW<br>"
                "production unit ID=%{customdata[0]}<br>"
                "linked generation units=%{customdata[1]}<extra></extra>"
            ),
            name="ENTSO-E 14.1.B unit capacity",
        ),
        row=1,
        col=1,
    )
    rank_labels = top["rank"].astype(str)
    fig.add_trace(
        go.Scatter(
            x=rank_labels,
            y=top["cumulative_capacity_share"],
            mode="lines+markers",
            name="Cumulative share of 14.1.B unit capacity",
            customdata=top[["production_unit_name", "production_unit_id", "capacity_mw"]],
            hovertemplate=(
                "rank %{x}<br>%{customdata[0]}<br>"
                "production unit ID=%{customdata[1]}<br>"
                "capacity=%{customdata[2]:.1f} MW<br>"
                "cumulative share=%{y:.1%}<extra></extra>"
            ),
            line=dict(color="#d62728"),
        ),
        row=2,
        col=1,
    )
    fig.update_layout(
        title=(
            "How concentrated the ENTSO-E 14.1.B gas unit-capacity dataset is "
            f"(total in file slice: {unit_capacity['capacity_mw'].sum():,.1f} MW)"
        ),
        height=1350,
        hovermode="x unified",
        margin=dict(l=260, r=80, b=80),
    )
    fig.update_xaxes(title_text="MW", row=1, col=1)
    fig.update_xaxes(title_text="Capacity rank", row=2, col=1)
    fig.update_yaxes(title_text="Share of total 14.1.B unit capacity", tickformat=".0%", row=2, col=1)
    return fig


def read_csv_datetime_index(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    frame["DateTime"] = pd.to_datetime(frame["DateTime"], utc=True, errors="coerce").dt.tz_localize(None)
    frame = frame.dropna(subset=["DateTime"]).set_index("DateTime").sort_index()
    for column in frame.columns:
        converted = pd.to_numeric(frame[column], errors="coerce")
        if converted.notna().any() or frame[column].isna().all():
            frame[column] = converted
    return frame


def resolve_parfum_input(parfum_repo: Path, file_name: str) -> Path:
    candidates = [
        parfum_repo / "input_data" / file_name,
        parfum_repo / "database" / "input_data_parfum" / file_name,
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(f"Could not find {file_name} in expected ParFUM input locations: {candidates}")


def read_datetime_series(path: Path, source_col: str, output_col: str) -> pd.Series:
    frame = pd.read_csv(path)
    frame["DateTime"] = pd.to_datetime(frame["DateTime"], utc=True, errors="coerce").dt.tz_localize(None)
    frame = frame.dropna(subset=["DateTime"]).set_index("DateTime").sort_index()
    if source_col not in frame:
        raise KeyError(f"{path} does not contain {source_col!r}")
    return pd.to_numeric(frame[source_col], errors="coerce").rename(output_col)


def resample_for_plot(df: pd.DataFrame, freq: str) -> pd.DataFrame:
    numeric = df.select_dtypes(include="number")
    return numeric.resample(freq).mean()


def format_optional_mw(value: object) -> str:
    if pd.isna(value):
        return ""
    return f"{float(value):,.0f}"


def format_optional_percent(value: object) -> str:
    if pd.isna(value):
        return ""
    return f"{float(value):.1%}"


def add_line(
    fig: go.Figure,
    df: pd.DataFrame,
    column: str,
    row: int,
    name: str,
    color: str | None,
    hover_label: str | None = None,
    legend_id: str = "legend",
) -> None:
    if column not in df or df[column].dropna().empty:
        return
    fig.add_trace(
        go.Scatter(
            x=df.index,
            y=df[column],
            mode="lines",
            name=name,
            line=line_style(source_column_name(column), color),
            legend=legend_id,
            hovertemplate=f"{hover_label or short_label(source_column_name(column))}<br>%{{x}}<br>%{{y:,.1f}} MW<extra></extra>",
        ),
        row=row,
        col=1,
    )


def capacity_candidate_columns(df: pd.DataFrame) -> list[str]:
    candidates = [
        "installed_capacity_production_type_mw",
        "technical_available_capacity_mw",
        "installed_capacity_14_1_a_production_type_mw",
        "available_capacity_14_1_a_minus_outages_mw",
        "available_capacity_14_1_a_scaled_by_outage_factor_mw",
        "available_capacity_effective_market_outage_rate_mw",
        "available_capacity_effective_market_14_1_b_unit_rate_mw",
        "outage_registered_capacity_mw",
        "outage_registered_available_capacity_mw",
        "production_unit_capacity_14_1_b_mw",
        "production_unit_available_capacity_mw",
    ]
    return [column for column in candidates if column in df.columns]


def availability_candidate_columns(df: pd.DataFrame) -> list[str]:
    candidates = [
        "installed_capacity_14_1_a_production_type_mw",
        "available_capacity_14_1_a_minus_outages_mw",
        "available_capacity_14_1_a_scaled_by_outage_factor_mw",
        "available_capacity_effective_market_outage_rate_mw",
        "available_capacity_effective_market_14_1_b_unit_rate_mw",
        "outage_registered_available_capacity_mw",
        "production_unit_available_capacity_mw",
    ]
    return [column for column in candidates if column in df.columns]


def availability_factor_candidate_columns(df: pd.DataFrame) -> list[str]:
    candidates = [
        "availability_factor_outage_available_to_14_1_a",
    ]
    return [column for column in candidates if column in df.columns]


def summarize_availability_adequacy(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    rows = []
    generation = pd.to_numeric(df["production_type_generation_mw"], errors="coerce")
    for column in columns:
        available = pd.to_numeric(df[column], errors="coerce")
        aligned = pd.concat([generation.rename("generation"), available.rename("available")], axis=1).dropna()
        if aligned.empty:
            continue
        margin = aligned["available"] - aligned["generation"]
        ratio = aligned["generation"] / aligned["available"].replace(0, pd.NA)
        above = margin < 0
        rows.append(
            {
                "label": short_label(column),
                "series": column,
                "mean_mw": float(aligned["available"].mean()),
                "min_margin_mw": float(margin.min()),
                "intervals_generation_above": int(above.sum()),
                "share_generation_above": float(above.mean()),
                "max_generation_to_available": float(ratio.max()),
            }
        )
    return pd.DataFrame(rows)


def plot_capacity_candidate_columns(df: pd.DataFrame) -> list[str]:
    return [column for column in capacity_candidate_columns(df) if column not in parfum_reference_columns()]


def parfum_reference_columns() -> set[str]:
    return {
        "installed_capacity_production_type_mw",
        "technical_available_capacity_mw",
    }


def line_style(column: str, color: str | None) -> dict | None:
    style = {}
    if color:
        style["color"] = color
    if column in parfum_reference_columns():
        style["dash"] = "dash"
    return style or None


def generation_columns(df: pd.DataFrame) -> list[str]:
    candidates = [
        "production_type_generation_mw",
        "unit_generation_mw",
        "energy_charts_public_gas_mw",
        "energy_charts_total_gas_mw",
        "energy_charts_entsoe_gas_mw",
        "energy_charts_public_power_gas_mw",
        "energy_charts_total_power_gas_mw",
    ]
    return [column for column in candidates if column in df.columns]


def generation_colors() -> dict[str, str]:
    return {
        "production_type_generation_mw": "#111111",
        "unit_generation_mw": "#d62728",
        "energy_charts_public_gas_mw": "#17becf",
        "energy_charts_total_gas_mw": "#bcbd22",
        "energy_charts_entsoe_gas_mw": "#7f7f7f",
        "energy_charts_public_power_gas_mw": "#17becf",
        "energy_charts_total_power_gas_mw": "#bcbd22",
    }


def candidate_colors() -> dict[str, str]:
    return {
        "installed_capacity_production_type_mw": "#1f77b4",
        "technical_available_capacity_mw": "#2ca02c",
        "installed_capacity_14_1_a_production_type_mw": "#1f77b4",
        "available_capacity_14_1_a_minus_outages_mw": "#2ca02c",
        "available_capacity_14_1_a_scaled_by_outage_factor_mw": "#17becf",
        "available_capacity_effective_market_outage_rate_mw": "#d62728",
        "available_capacity_effective_market_14_1_b_unit_rate_mw": "#9467bd",
        "availability_factor_outage_available_to_14_1_a": "#8c564b",
        "outage_registered_capacity_mw": "#9467bd",
        "outage_registered_available_capacity_mw": "#8c564b",
        "production_unit_capacity_14_1_b_mw": "#ff7f0e",
        "production_unit_available_capacity_mw": "#e377c2",
    }


def short_label(column: str) -> str:
    labels = {
        "production_type_generation_mw": "ENTSO-E 16.1.B&C generation by type",
        "unit_generation_mw": "ENTSO-E 16.1.A generation by unit",
        "energy_charts_public_gas_mw": "Energy-Charts public gas",
        "energy_charts_total_gas_mw": "Energy-Charts total gas",
        "energy_charts_entsoe_gas_mw": "Energy-Charts ENTSO-E gas",
        "energy_charts_public_power_gas_mw": "Energy-Charts public gas",
        "energy_charts_total_power_gas_mw": "Energy-Charts total gas",
        "installed_capacity_production_type_mw": "ParFUM ref: installed cap",
        "technical_available_capacity_mw": "ParFUM ref: installed * avail factor",
        "installed_capacity_14_1_a_production_type_mw": "ENTSO-E 14.1.A installed capacity by production type",
        "available_capacity_14_1_a_minus_outages_mw": "ENTSO-E 14.1.A capacity minus reported unavailable capacity",
        "available_capacity_14_1_a_scaled_by_outage_factor_mw": "ENTSO-E 14.1.A capacity times outage availability rate",
        "available_capacity_effective_market_outage_rate_mw": "Effective 21.5 GW capacity times outage availability rate",
        "available_capacity_effective_market_14_1_b_unit_rate_mw": "Effective 21.5 GW capacity times 14.1.B unit availability rate",
        "availability_factor_outage_available_to_14_1_a": "Outage available / ENTSO-E 14.1.A installed",
        "outage_registered_capacity_mw": "Capacity covered by outage reports",
        "outage_registered_available_capacity_mw": "Capacity covered by outage reports minus unavailable capacity",
        "production_unit_capacity_14_1_b_mw": "ENTSO-E 14.1.B installed capacity by production unit",
        "production_unit_available_capacity_mw": "ENTSO-E 14.1.B production-unit capacity minus unavailable capacity",
    }
    return labels.get(column, column)


def full_label(column: str) -> str:
    labels = {
        "production_type_generation_mw": "ENTSO-E 16.1.B&C actual generation per production type: Fossil Gas",
        "unit_generation_mw": "ENTSO-E 16.1.A actual generation per generation unit, aggregated over German TSO areas",
        "energy_charts_public_gas_mw": "Energy-Charts power chart, source=public, series=Fossil gas",
        "energy_charts_total_gas_mw": "Energy-Charts power chart, source=total, series=Fossil gas",
        "energy_charts_entsoe_gas_mw": "Energy-Charts power chart, source=entsoe, series=Fossil gas",
        "energy_charts_public_power_gas_mw": "Energy-Charts public_power gas benchmark",
        "energy_charts_total_power_gas_mw": "Energy-Charts total_power gas benchmark",
        "installed_capacity_production_type_mw": "Reference from current ParFUM input: installed Fossil Gas_DE_LU capacity",
        "technical_available_capacity_mw": "Reference from current ParFUM input: installed capacity multiplied by thermal availability factor",
        "installed_capacity_14_1_a_production_type_mw": "ENTSO-E 14.1.A Installed Capacity per Production Type: Fossil Gas DE-LU",
        "available_capacity_14_1_a_minus_outages_mw": "ENTSO-E 14.1.A installed capacity minus reported unavailable MW from outage events",
        "available_capacity_14_1_a_scaled_by_outage_factor_mw": "ENTSO-E 14.1.A installed capacity multiplied by outage-report available/registered capacity factor",
        "available_capacity_effective_market_outage_rate_mw": "Effective market-visible gas capacity of 21.5 GW multiplied by outage-report available/registered capacity factor",
        "available_capacity_effective_market_14_1_b_unit_rate_mw": "Effective market-visible gas capacity of 21.5 GW multiplied by 14.1.B production-unit available/installed capacity factor",
        "availability_factor_outage_available_to_14_1_a": "Outage-covered available capacity divided by ENTSO-E 14.1.A installed capacity per production type",
        "outage_registered_capacity_mw": "Installed capacity of units observed in ENTSO-E outage events",
        "outage_registered_available_capacity_mw": "Outage-registered capacity net of reported unavailable MW",
        "production_unit_capacity_14_1_b_mw": "ENTSO-E 14.1.B installed capacity per production unit",
        "production_unit_available_capacity_mw": "ENTSO-E 14.1.B production-unit capacity net of registered outage unavailability",
    }
    return labels.get(column, column)


def source_column_name(column: str) -> str:
    for prefix in ["headroom_vs_type_generation__", "type_generation_to__", "unit_generation_to__", "margin__"]:
        if column.startswith(prefix):
            return column.removeprefix(prefix)
    return column


def infer_interval_hours(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 1.0
    diffs = index.to_series().sort_values().diff().dropna()
    if diffs.empty:
        return 1.0
    return float(diffs.mode().iloc[0] / pd.Timedelta(hours=1))


if __name__ == "__main__":
    main()
