"""Plot the 2019-2025 technical plus market-active availability file."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_FILE = BASE_DIR / "outputs" / "input_thermal_availability_2019_2025_technical_plus_market_active.csv"
OUTPUT_FILE = BASE_DIR / "outputs" / "figures" / "technical_plus_market_active_availability_2019_2025.html"

TECHNICAL_COLUMNS = [
    "Fossil Gas_DE_LU",
    "Nuclear_DE_LU",
    "Fossil Hard coal_DE_LU",
    "Fossil Brown coal/Lignite_DE_LU",
    "Fossil Oil_DE_LU",
]

MARKET_ACTIVE_COLUMNS = [
    "Fossil Gas_DE_LU_market_active",
    "Fossil Oil_DE_LU_market_active",
]


def main() -> None:
    frame = pd.read_csv(INPUT_FILE, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    validate(frame)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        subplot_titles=(
            "Technical availability",
            "Technical availability scaled by market-active share",
        ),
    )

    colors = {
        "Fossil Gas_DE_LU": "#1f77b4",
        "Nuclear_DE_LU": "#2ca02c",
        "Fossil Hard coal_DE_LU": "#4d4d4d",
        "Fossil Brown coal/Lignite_DE_LU": "#8c564b",
        "Fossil Oil_DE_LU": "#d62728",
        "Fossil Gas_DE_LU_market_active": "#17becf",
        "Fossil Oil_DE_LU_market_active": "#ff7f0e",
    }

    for column in TECHNICAL_COLUMNS:
        fig.add_trace(
            go.Scattergl(
                x=frame.index,
                y=frame[column],
                mode="lines",
                name=column,
                line={"width": 1.2, "color": colors[column]},
                hovertemplate="%{x}<br>" + column + ": %{y:.3f}<extra></extra>",
            ),
            row=1,
            col=1,
        )

    for column in MARKET_ACTIVE_COLUMNS:
        fig.add_trace(
            go.Scattergl(
                x=frame.index,
                y=frame[column],
                mode="lines",
                name=column,
                line={"width": 1.4, "color": colors[column]},
                hovertemplate="%{x}<br>" + column + ": %{y:.3f}<extra></extra>",
            ),
            row=2,
            col=1,
        )

    fig.update_yaxes(title_text="availability factor", range=[0, 1.02], row=1, col=1)
    fig.update_yaxes(title_text="availability factor", range=[0, 1.02], row=2, col=1)
    fig.update_xaxes(title_text="DateTime", row=2, col=1)
    fig.update_layout(
        title="Technical and Market-Active Availability, 2019-2025",
        template="plotly_white",
        height=850,
        hovermode="x unified",
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.03,
            "xanchor": "left",
            "x": 0,
        },
        margin={"l": 70, "r": 30, "t": 110, "b": 60},
    )

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(OUTPUT_FILE, include_plotlyjs="cdn", full_html=True)
    print(f"Wrote {OUTPUT_FILE}")


def validate(frame: pd.DataFrame) -> None:
    expected_columns = TECHNICAL_COLUMNS + MARKET_ACTIVE_COLUMNS
    missing = [column for column in expected_columns if column not in frame.columns]
    if missing:
        raise RuntimeError(f"Missing expected columns in {INPUT_FILE}: {missing}")
    if frame.empty:
        raise RuntimeError(f"{INPUT_FILE} is empty.")
    if frame[expected_columns].isna().any().any():
        missing_counts = frame[expected_columns].isna().sum()
        raise RuntimeError(f"Input contains missing values:\n{missing_counts[missing_counts > 0]}")


if __name__ == "__main__":
    main()
