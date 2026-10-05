from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_DIR = BASE_DIR / "inputs"
OUTPUT_DIR = BASE_DIR / "outputs"
FIGURE_DIR = OUTPUT_DIR / "figures"

DEFAULT_AVAILABILITY_FILE = OUTPUT_DIR / "input_thermal_availability_2023_2025_alternative.csv"
DEFAULT_TECHNICAL_PLUS_MARKET_FILE = (
    OUTPUT_DIR / "input_thermal_availability_2019_2025_technical_plus_market_active.csv"
)

MARKET_ACTIVE_AVAILABILITY_COLUMNS = {
    "gas": "Fossil Gas_DE_LU_market_active",
    "fossil_oil": "Fossil Oil_DE_LU_market_active",
}

TECHNOLOGIES = {
    "gas": {
        "label": "Fossil Gas",
        "availability_col": "Fossil Gas_DE_LU",
        "production_type": "Fossil Gas",
        "production_unit_capacity_file": "gas_production_unit_capacity.csv",
    },
    "hard_coal": {
        "label": "Fossil Hard coal",
        "availability_col": "Fossil Hard coal_DE_LU",
        "production_type": "Fossil Hard coal",
        "production_unit_capacity_file": "hard_coal_production_unit_capacity.csv",
    },
    "lignite": {
        "label": "Fossil Brown coal/Lignite",
        "availability_col": "Fossil Brown coal/Lignite_DE_LU",
        "production_type": "Fossil Brown coal/Lignite",
        "production_unit_capacity_file": "lignite_production_unit_capacity.csv",
    },
    "fossil_oil": {
        "label": "Fossil Oil",
        "availability_col": "Fossil Oil_DE_LU",
        "production_type": "Fossil Oil",
        "production_unit_capacity_file": "fossil_oil_production_unit_capacity.csv",
    },
    "other": {
        "label": "Other",
        "availability_col": "Other_DE_LU",
        "production_type": "Other",
        "generation_col": "Other unspecified_Actual",
        "capacity_col": "Other_DE_LU",
        "production_unit_capacity_file": None,
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build validation plots for the alternative thermal availability time series."
    )
    parser.add_argument(
        "--plot-freq",
        default="h",
        help="Resampling frequency used in the HTML plot. Default: hourly/original resolution.",
    )
    parser.add_argument(
        "--availability-file",
        default=str(DEFAULT_AVAILABILITY_FILE),
        help="Availability CSV to validate.",
    )
    parser.add_argument(
        "--technical-plus-market-file",
        default=str(DEFAULT_TECHNICAL_PLUS_MARKET_FILE),
        help=(
            "Optional seven-column availability CSV. If it covers the plotted period, "
            "the gas and fossil-oil market-active variants are added as extra MW lines."
        ),
    )
    parser.add_argument(
        "--output-html",
        default=str(FIGURE_DIR / "availability_validation_dashboard.html"),
        help="HTML dashboard output path.",
    )
    parser.add_argument(
        "--timeseries-output",
        default=str(OUTPUT_DIR / "availability_validation_timeseries.csv"),
        help="Validation time-series CSV output path.",
    )
    parser.add_argument(
        "--summary-output",
        default=str(OUTPUT_DIR / "availability_validation_summary.csv"),
        help="Validation summary CSV output path.",
    )
    args = parser.parse_args()

    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    frame = build_validation_frame(
        Path(args.availability_file),
        technical_plus_market_file=Path(args.technical_plus_market_file),
    )
    summary = summarize_validation(frame)

    Path(args.timeseries_output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.summary_output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_html).parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.timeseries_output, index_label="DateTime")
    summary.to_csv(args.summary_output, index=False)

    fig = build_dashboard(frame, summary, plot_freq=args.plot_freq)
    fig.write_html(args.output_html, include_plotlyjs="cdn")

    print(f"Wrote {args.output_html}")
    print(f"Wrote {args.timeseries_output}")
    print(f"Wrote {args.summary_output}")


def build_validation_frame(
    availability_file: Path,
    *,
    technical_plus_market_file: Path | None = None,
) -> pd.DataFrame:
    availability = pd.read_csv(availability_file, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    target_index = availability.index
    generation_capacity = load_generation_capacity_snapshot(target_index)
    technical_plus_market = load_technical_plus_market_availability(
        technical_plus_market_file,
        target_index,
    )

    frames = []
    for technology, meta in TECHNOLOGIES.items():
        tech = pd.DataFrame(index=target_index)
        tech["technology"] = technology
        tech["availability_factor"] = pd.to_numeric(availability[meta["availability_col"]], errors="coerce")

        if technology == "fossil_oil":
            tech["actual_generation_mw"] = load_fossil_oil_generation(target_index)
            tech["capacity_14_1_a_mw"] = load_fossil_oil_14_1_a_capacity(target_index)
        elif technology == "other":
            tech["actual_generation_mw"], tech["capacity_14_1_a_mw"] = load_historical_generation_capacity(
                generation_col=meta["generation_col"],
                capacity_col=meta["capacity_col"],
                target_index=target_index,
            )
        else:
            subset = generation_capacity.loc[generation_capacity["technology"].eq(technology)]
            tech["actual_generation_mw"] = (
                pd.to_numeric(subset["actual_generation_mw"], errors="coerce")
                .resample("h")
                .mean()
                .reindex(target_index)
            )
            tech["capacity_14_1_a_mw"] = (
                pd.to_numeric(subset["base_capacity_installed_total_mw"], errors="coerce")
                .resample("h")
                .mean()
                .reindex(target_index)
                .ffill()
                .bfill()
            )

        if meta["production_unit_capacity_file"] is None:
            tech["capacity_14_1_b_mw"] = pd.Series(index=target_index, dtype=float)
        else:
            tech["capacity_14_1_b_mw"] = load_production_unit_capacity(
                INPUT_DIR / meta["production_unit_capacity_file"],
                target_index,
            )
        tech["available_14_1_a_times_new_availability_mw"] = (
            tech["capacity_14_1_a_mw"] * tech["availability_factor"]
        )
        tech["available_14_1_b_times_new_availability_mw"] = (
            tech["capacity_14_1_b_mw"] * tech["availability_factor"]
        )
        market_active_col = MARKET_ACTIVE_AVAILABILITY_COLUMNS.get(technology)
        if market_active_col is not None and market_active_col in technical_plus_market.columns:
            tech["technical_market_active_availability_factor"] = pd.to_numeric(
                technical_plus_market[market_active_col],
                errors="coerce",
            ).reindex(target_index)
        else:
            tech["technical_market_active_availability_factor"] = pd.Series(index=target_index, dtype=float)
        tech["available_14_1_a_times_technical_market_active_mw"] = (
            tech["capacity_14_1_a_mw"] * tech["technical_market_active_availability_factor"]
        )
        tech["generation_div_14_1_a_new_available"] = (
            tech["actual_generation_mw"]
            / tech["available_14_1_a_times_new_availability_mw"].replace(0, pd.NA)
        )
        tech["generation_div_14_1_b_new_available"] = (
            tech["actual_generation_mw"]
            / tech["available_14_1_b_times_new_availability_mw"].replace(0, pd.NA)
        )
        frames.append(tech)

    return pd.concat(frames).sort_index()


def load_technical_plus_market_availability(
    path: Path | None,
    target_index: pd.DatetimeIndex,
) -> pd.DataFrame:
    if path is None or not path.exists():
        return pd.DataFrame(index=target_index)
    frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    if frame.index.min() > target_index.min() or frame.index.max() < target_index.max():
        return pd.DataFrame(index=target_index)
    columns = [
        column
        for column in MARKET_ACTIVE_AVAILABILITY_COLUMNS.values()
        if column in frame.columns
    ]
    if not columns:
        return pd.DataFrame(index=target_index)
    return frame[columns].reindex(target_index)


def load_generation_capacity_snapshot(target_index: pd.DatetimeIndex) -> pd.DataFrame:
    candidates = sorted(INPUT_DIR.glob("thermal_generation_capacity_*_15min.csv"))
    candidates.append(INPUT_DIR / "thermal_capacity_availability_comparison_2022_2026.csv")
    covering = []
    for path in candidates:
        if not path.exists():
            continue
        date_range = read_datetime_range(path)
        if date_range is None:
            continue
        start, end = date_range
        if start <= target_index.min() and end >= target_index.max():
            covering.append((start, end, path))
    if not covering:
        ranges = [
            f"{path.name}: {date_range[0]} to {date_range[1]}"
            for path in candidates
            if path.exists() and (date_range := read_datetime_range(path)) is not None
        ]
        raise RuntimeError(f"No generation/capacity snapshot covers {target_index.min()} to {target_index.max()}: {ranges}")

    covering.sort(key=lambda item: (item[0], item[1]))
    frame = pd.read_csv(covering[0][2], parse_dates=["DateTime"])
    return frame.set_index("DateTime").sort_index()


def read_datetime_range(path: Path) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    try:
        series = pd.read_csv(path, usecols=["DateTime"], parse_dates=["DateTime"])["DateTime"]
    except (FileNotFoundError, ValueError):
        return None
    if series.empty:
        return None
    return pd.Timestamp(series.min()), pd.Timestamp(series.max())


def load_fossil_oil_generation(target_index: pd.DatetimeIndex) -> pd.Series:
    path = find_timeseries_file(
        "fossil_oil_16_1_b_c_generation_*_15min_zero_filled.csv",
        target_index.min(),
        target_index.max(),
    )
    frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    series = pd.to_numeric(frame.iloc[:, 0], errors="coerce")
    return series.resample("h").mean().reindex(target_index).fillna(0.0)


def find_timeseries_file(pattern: str, required_start: pd.Timestamp, required_end: pd.Timestamp) -> Path:
    covering = []
    for path in sorted(INPUT_DIR.glob(pattern)):
        date_range = read_datetime_range(path)
        if date_range is None:
            continue
        start, end = date_range
        if start <= required_start and end >= required_end:
            covering.append((start, end, path))
    if not covering:
        raise RuntimeError(f"No input matching {pattern} covers {required_start} to {required_end}.")
    covering.sort(key=lambda item: (item[0], item[1]))
    return covering[0][2]


def load_fossil_oil_14_1_a_capacity(target_index: pd.DatetimeIndex) -> pd.Series:
    frame = pd.read_csv(
        INPUT_DIR / "fossil_oil_14_1_a_installed_capacity.csv",
        parse_dates=["DateTime"],
    ).set_index("DateTime").sort_index()
    series = pd.to_numeric(frame.iloc[:, 0], errors="coerce").dropna()
    output = pd.Series(index=target_index, dtype=float)
    for timestamp, value in series.items():
        effective_year = timestamp.year + 1 if timestamp.month == 12 and timestamp.day == 31 else timestamp.year
        output.loc[target_index.year == effective_year] = float(value)
    return output.ffill().bfill()


def load_historical_generation_capacity(
    *,
    generation_col: str,
    capacity_col: str,
    target_index: pd.DatetimeIndex,
) -> tuple[pd.Series, pd.Series]:
    generation = pd.read_csv(
        INPUT_DIR / "historical_data_generation_by_production_type_2019_2025.csv",
        usecols=["DateTime", generation_col],
        parse_dates=["DateTime"],
    ).set_index("DateTime").sort_index()
    generation.index = make_index_naive(generation.index)
    generation_hourly = (
        pd.to_numeric(generation[generation_col], errors="coerce")
        .resample("h")
        .mean()
        .reindex(target_index)
    )

    capacity = pd.read_csv(
        INPUT_DIR / "input_installed_capacity_2019_2025.csv",
        usecols=["DateTime", capacity_col],
        parse_dates=["DateTime"],
    ).set_index("DateTime").sort_index()
    capacity.index = make_index_naive(capacity.index)
    capacity_hourly = (
        pd.to_numeric(capacity[capacity_col], errors="coerce")
        .reindex(target_index, method="ffill")
        .ffill()
        .bfill()
    )

    return generation_hourly, capacity_hourly


def make_index_naive(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    if index.tz is None:
        return index
    return index.tz_convert(None)


def load_production_unit_capacity(path: Path, target_index: pd.DatetimeIndex) -> pd.Series:
    if not path.exists():
        return pd.Series(index=target_index, dtype=float)
    frame = pd.read_csv(path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    if "gas_production_unit_capacity" not in frame.columns:
        return pd.Series(index=target_index, dtype=float)
    return pd.to_numeric(frame["gas_production_unit_capacity"], errors="coerce").reindex(target_index).ffill()


def summarize_validation(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (technology, year), group in frame.groupby(["technology", frame.index.year]):
        valid = group.dropna(subset=["actual_generation_mw", "available_14_1_a_times_new_availability_mw"])
        rows.append(
            {
                "technology": technology,
                "year": int(year),
                "rows": int(len(group)),
                "actual_generation_mean_mw": float(valid["actual_generation_mw"].mean()),
                "actual_generation_max_mw": float(valid["actual_generation_mw"].max()),
                "capacity_14_1_a_mean_mw": float(valid["capacity_14_1_a_mw"].mean()),
                "available_14_1_a_new_mean_mw": float(
                    valid["available_14_1_a_times_new_availability_mw"].mean()
                ),
                "available_14_1_b_new_mean_mw": float(
                    valid["available_14_1_b_times_new_availability_mw"].mean()
                ),
                "available_14_1_a_technical_market_active_mean_mw": float(
                    valid["available_14_1_a_times_technical_market_active_mw"].mean()
                ),
                "generation_exceeds_14_1_a_new_available_hours": int(
                    (
                        valid["actual_generation_mw"]
                        > valid["available_14_1_a_times_new_availability_mw"]
                    ).sum()
                ),
                "generation_exceeds_14_1_a_technical_market_active_hours": int(
                    (
                        valid["actual_generation_mw"]
                        > valid["available_14_1_a_times_technical_market_active_mw"]
                    ).sum()
                ),
                "max_generation_div_14_1_a_new_available": float(
                    valid["generation_div_14_1_a_new_available"].max()
                ),
                "p99_generation_div_14_1_a_new_available": float(
                    valid["generation_div_14_1_a_new_available"].quantile(0.99)
                ),
            }
        )
    return pd.DataFrame(rows)


def build_dashboard(frame: pd.DataFrame, summary: pd.DataFrame, plot_freq: str) -> go.Figure:
    technologies = list(TECHNOLOGIES)
    subplot_titles = [
        f"{TECHNOLOGIES[technology]['label']}: generation vs capacity-derived availability"
        for technology in technologies
    ]
    fig = make_subplots(
        rows=len(technologies) + 1,
        cols=1,
        subplot_titles=[*subplot_titles, "Validation summary"],
        row_heights=[*[0.88 / len(technologies)] * len(technologies), 0.12],
        vertical_spacing=0.035,
        specs=[[{"type": "xy"}] for _ in technologies] + [[{"type": "table"}]],
    )

    colors = {
        "actual_generation_mw": "#111111",
        "capacity_14_1_a_mw": "#4c78a8",
        "available_14_1_a_times_new_availability_mw": "#f58518",
        "capacity_14_1_b_mw": "#54a24b",
        "available_14_1_b_times_new_availability_mw": "#b279a2",
        "available_14_1_a_times_technical_market_active_mw": "#e45756",
    }
    names = {
        "actual_generation_mw": "16.1.B&C actual generation",
        "capacity_14_1_a_mw": "14.1.A installed capacity",
        "available_14_1_a_times_new_availability_mw": "14.1.A x new availability",
        "capacity_14_1_b_mw": "14.1.B production-unit capacity",
        "available_14_1_b_times_new_availability_mw": "14.1.B x new availability",
        "available_14_1_a_times_technical_market_active_mw": "14.1.A x technical+market availability",
    }

    for row, technology in enumerate(technologies, start=1):
        tech = frame.loc[frame["technology"].eq(technology)].drop(columns=["technology"])
        plot = tech.resample(plot_freq).mean(numeric_only=True)
        for column in names:
            if column not in plot or plot[column].dropna().empty:
                continue
            fig.add_trace(
                go.Scatter(
                    x=plot.index,
                    y=plot[column],
                    mode="lines",
                    name=names[column],
                    legendgroup=column,
                    showlegend=row == 1,
                    line={
                        "color": colors[column],
                        "width": 2.2 if column == "actual_generation_mw" else 1.6,
                        "dash": line_dash(column),
                    },
                    hovertemplate=f"{names[column]}<br>%{{x}}<br>%{{y:,.1f}} MW<extra></extra>",
                ),
                row=row,
                col=1,
            )
        fig.update_yaxes(title_text="MW", rangemode="tozero", row=row, col=1)

    table = summary.copy()
    table["max_generation_div_14_1_a_new_available"] = table[
        "max_generation_div_14_1_a_new_available"
    ].map(lambda value: f"{value:.2f}")
    table["p99_generation_div_14_1_a_new_available"] = table[
        "p99_generation_div_14_1_a_new_available"
    ].map(lambda value: f"{value:.2f}")
    for column in [
        "actual_generation_mean_mw",
        "actual_generation_max_mw",
        "capacity_14_1_a_mean_mw",
        "available_14_1_a_new_mean_mw",
        "available_14_1_b_new_mean_mw",
        "available_14_1_a_technical_market_active_mean_mw",
    ]:
        table[column] = table[column].map(lambda value: f"{value:,.0f}")

    fig.add_trace(
        go.Table(
            header={"values": list(table.columns), "align": "left"},
            cells={"values": [table[column] for column in table.columns], "align": "left"},
        ),
        row=len(technologies) + 1,
        col=1,
    )
    fig.update_layout(
        title=f"Alternative thermal availability validation ({plot_freq} mean)",
        height=320 * len(technologies) + 360,
        hovermode="x unified",
        margin={"l": 80, "r": 30, "t": 90, "b": 60},
    )
    fig.update_xaxes(title_text="Date", row=len(technologies), col=1)
    return fig


def line_dash(column: str) -> str:
    if column == "available_14_1_a_times_technical_market_active_mw":
        return "dot"
    if "times_new_availability" in column:
        return "dash"
    return "solid"


if __name__ == "__main__":
    main()
