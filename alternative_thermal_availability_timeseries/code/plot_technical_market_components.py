"""Plot technical availability, market availability, and their combination."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_FILE = BASE_DIR / "outputs" / "input_thermal_availability_2019_2025_technical_plus_market_active.csv"
OUTPUT_FILE = BASE_DIR / "outputs" / "figures" / "technical_market_availability_components_2019_2025.html"

TECHNOLOGIES = {
    "Fossil Gas": {
        "technical_col": "Fossil Gas_DE_LU",
        "combined_col": "Fossil Gas_DE_LU_market_active",
    },
    "Fossil Oil": {
        "technical_col": "Fossil Oil_DE_LU",
        "combined_col": "Fossil Oil_DE_LU_market_active",
    },
}


def main() -> None:
    frame = pd.read_csv(INPUT_FILE, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    validate(frame)

    fig = make_subplots(
        rows=len(TECHNOLOGIES),
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        subplot_titles=[f"{technology}: availability components" for technology in TECHNOLOGIES],
    )

    for row, (technology, columns) in enumerate(TECHNOLOGIES.items(), start=1):
        technical = pd.to_numeric(frame[columns["technical_col"]], errors="coerce")
        combined = pd.to_numeric(frame[columns["combined_col"]], errors="coerce")
        market = (combined / technical.replace(0, pd.NA)).clip(lower=0, upper=1)

        add_line(
            fig,
            row=row,
            series=technical,
            name=f"{technology}: technical availability",
            color="#1f77b4",
            dash="solid",
        )
        add_line(
            fig,
            row=row,
            series=market,
            name=f"{technology}: market availability",
            color="#e45756",
            dash="dot",
            line_shape="hv",
        )
        add_line(
            fig,
            row=row,
            series=combined,
            name=f"{technology}: technical + market availability",
            color="#2ca02c",
            dash="dash",
        )
        fig.update_yaxes(title_text="availability factor", range=[0, 1.05], row=row, col=1)

    fig.update_xaxes(title_text="DateTime", row=len(TECHNOLOGIES), col=1)
    fig.update_layout(
        title="Technical, Market, and Combined Availability Components, 2019-2025",
        template="plotly_white",
        height=760,
        hovermode="x unified",
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.04,
            "xanchor": "left",
            "x": 0,
        },
        margin={"l": 70, "r": 30, "t": 110, "b": 60},
    )

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(OUTPUT_FILE, include_plotlyjs="cdn", full_html=True)
    print(f"Wrote {OUTPUT_FILE}")


def add_line(
    fig: go.Figure,
    *,
    row: int,
    series: pd.Series,
    name: str,
    color: str,
    dash: str,
    line_shape: str = "linear",
) -> None:
    fig.add_trace(
        go.Scattergl(
            x=series.index,
            y=series,
            mode="lines",
            name=name,
            line={"width": 1.5, "color": color, "dash": dash, "shape": line_shape},
            hovertemplate="%{x}<br>" + name + ": %{y:.3f}<extra></extra>",
        ),
        row=row,
        col=1,
    )


def validate(frame: pd.DataFrame) -> None:
    required_columns = [
        column
        for columns in TECHNOLOGIES.values()
        for column in [columns["technical_col"], columns["combined_col"]]
    ]
    missing = [column for column in required_columns if column not in frame.columns]
    if missing:
        raise RuntimeError(f"Missing expected columns in {INPUT_FILE}: {missing}")
    if frame[required_columns].isna().any().any():
        missing_counts = frame[required_columns].isna().sum()
        raise RuntimeError(f"Input contains missing values:\n{missing_counts[missing_counts > 0]}")


if __name__ == "__main__":
    main()
