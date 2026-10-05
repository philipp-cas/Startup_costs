"""Plot Hydro Run-of-river forecast alternatives versus historical actual share.

This is a plain script: adjust TARGET_YEARS below and run it.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import add_other_and_hydro_ror_availability as hydro_model


# =============================================================================
# Settings
# =============================================================================

BASE_DIR = Path(__file__).resolve().parents[1]
OUTPUT_DIR = BASE_DIR / "outputs"
FIGURE_DIR = OUTPUT_DIR / "figures"

TARGET_YEARS = [2024, 2025]
SMOOTHING_DAYS = 90

AVAILABILITY_FILE = OUTPUT_DIR / "input_thermal_availability_2019_2025_alternative.csv"

HYDRO_COLUMN = "Hydro Run-of-river and poundage_DE_LU"


def main() -> None:
    historical_share = hydro_model.load_historical_hydro_ror_share()
    forecast_frame = load_forecast()
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)

    all_metrics = []
    for target_year in TARGET_YEARS:
        metrics = plot_target_year(historical_share, forecast_frame, target_year)
        for variant, values in metrics.items():
            all_metrics.append({"target_year": target_year, "variant": variant, **values})

    print(pd.DataFrame(all_metrics).to_string(index=False))


def plot_target_year(
    historical_share: pd.Series,
    forecast_frame: pd.DataFrame,
    target_year: int,
) -> dict[str, dict[str, float]]:
    actual = historical_share.loc[str(target_year)]
    forecast = forecast_frame.loc[str(target_year), HYDRO_COLUMN]
    calendar_profile = build_calendar_day_hour_profile(historical_share, forecast.index, target_year)
    smoothed_calendar_profile = smooth_calendar_profile(calendar_profile, smoothing_days=SMOOTHING_DAYS)
    actual = actual.reindex(forecast.index)
    calendar_profile = calendar_profile.reindex(forecast.index)
    smoothed_calendar_profile = smoothed_calendar_profile.reindex(forecast.index)

    valid = actual.notna() & forecast.notna() & calendar_profile.notna() & smoothed_calendar_profile.notna()
    actual = actual.loc[valid]
    forecast = forecast.loc[valid]
    calendar_profile = calendar_profile.loc[valid]
    smoothed_calendar_profile = smoothed_calendar_profile.loc[valid]
    residual = forecast - actual
    calendar_residual = calendar_profile - actual
    smoothed_calendar_residual = smoothed_calendar_profile - actual

    metrics = {
        "seasonal_ols": calculate_metrics(actual, forecast),
        "calendar_day_hour_mean": calculate_metrics(actual, calendar_profile),
        f"smoothed_calendar_{SMOOTHING_DAYS}d": calculate_metrics(actual, smoothed_calendar_profile),
    }
    figure = build_figure(
        actual,
        forecast,
        calendar_profile,
        smoothed_calendar_profile,
        residual,
        calendar_residual,
        smoothed_calendar_residual,
        metrics,
        target_year,
    )

    output_html = FIGURE_DIR / f"hydro_ror_forecast_vs_actual_{target_year}.html"
    figure.write_html(output_html, include_plotlyjs="cdn")
    print(f"Wrote {output_html}")
    return metrics


def load_forecast() -> pd.DataFrame:
    frame = pd.read_csv(AVAILABILITY_FILE, parse_dates=["DateTime"])
    frame = frame.set_index("DateTime").sort_index()
    return frame


def build_calendar_day_hour_profile(
    historical_share: pd.Series,
    target_index: pd.DatetimeIndex,
    target_year: int,
) -> pd.Series:
    train_start, train_end = hydro_model.training_window_for_target_year(target_year)
    train = historical_share.loc[str(train_start) : str(train_end)].dropna().to_frame("share")
    train["month"] = train.index.month
    train["day"] = train.index.day
    train["hour"] = train.index.hour

    profile = train.groupby(["month", "day", "hour"])["share"].mean()
    fallback_month_hour = train.groupby(["month", "hour"])["share"].mean()
    fallback_hour = train.groupby("hour")["share"].mean()
    fallback_constant = float(train["share"].mean())

    values = []
    for timestamp in target_index:
        key = (timestamp.month, timestamp.day, timestamp.hour)
        if key in profile.index:
            values.append(float(profile.loc[key]))
            continue

        month_hour_key = (timestamp.month, timestamp.hour)
        if month_hour_key in fallback_month_hour.index:
            values.append(float(fallback_month_hour.loc[month_hour_key]))
            continue

        if timestamp.hour in fallback_hour.index:
            values.append(float(fallback_hour.loc[timestamp.hour]))
        else:
            values.append(fallback_constant)

    return pd.Series(values, index=target_index, name="calendar_day_hour_mean").clip(lower=0, upper=1)


def smooth_calendar_profile(profile: pd.Series, smoothing_days: int) -> pd.Series:
    window = int(smoothing_days * 24)
    if window < 1:
        return profile.copy()

    # Circular padding avoids artificial edge effects around Jan 1.
    padded = pd.concat([profile.iloc[-window:], profile, profile.iloc[:window]])
    smoothed = padded.rolling(window=window, center=True, min_periods=1).mean()
    smoothed = smoothed.iloc[window : window + len(profile)]
    smoothed.index = profile.index
    smoothed.name = f"smoothed_calendar_{smoothing_days}d"
    return smoothed.clip(lower=0, upper=1)


def calculate_metrics(actual: pd.Series, forecast: pd.Series) -> dict[str, float]:
    residual = forecast - actual
    sse = float((residual**2).sum())
    sst = float(((actual - actual.mean()) ** 2).sum())
    return {
        "actual_mean": float(actual.mean()),
        "forecast_mean": float(forecast.mean()),
        "bias_forecast_minus_actual": float(residual.mean()),
        "mae": float(residual.abs().mean()),
        "rmse": float(np.sqrt((residual**2).mean())),
        "r2_vs_actual_year": float(1 - sse / sst),
        "actual_min": float(actual.min()),
        "actual_max": float(actual.max()),
        "forecast_min": float(forecast.min()),
        "forecast_max": float(forecast.max()),
    }


def build_figure(
    actual: pd.Series,
    seasonal_ols: pd.Series,
    calendar_profile: pd.Series,
    smoothed_calendar_profile: pd.Series,
    seasonal_residual: pd.Series,
    calendar_residual: pd.Series,
    smoothed_calendar_residual: pd.Series,
    metrics: dict[str, dict[str, float]],
    target_year: int,
) -> go.Figure:
    ols = metrics["seasonal_ols"]
    calendar = metrics["calendar_day_hour_mean"]
    smoothed = metrics[f"smoothed_calendar_{SMOOTHING_DAYS}d"]
    title = (
        f"Hydro Run-of-river availability: forecast alternatives vs actual, {target_year}"
        f"<br><sup>OLS: RMSE={ols['rmse']:.3f}, bias={ols['bias_forecast_minus_actual']:.3f}, "
        f"R2={ols['r2_vs_actual_year']:.3f}; "
        f"calendar day/hour mean: RMSE={calendar['rmse']:.3f}, "
        f"bias={calendar['bias_forecast_minus_actual']:.3f}, "
        f"R2={calendar['r2_vs_actual_year']:.3f}; "
        f"smoothed {SMOOTHING_DAYS}d: RMSE={smoothed['rmse']:.3f}, "
        f"bias={smoothed['bias_forecast_minus_actual']:.3f}, "
        f"R2={smoothed['r2_vs_actual_year']:.3f}</sup>"
    )
    figure = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.72, 0.28],
        vertical_spacing=0.08,
        subplot_titles=(
            "Availability share",
            "Forecast minus actual",
        ),
    )

    figure.add_trace(
        go.Scatter(
            x=actual.index,
            y=actual,
            name="actual generation / installed capacity",
            mode="lines",
            line={"color": "rgba(31, 119, 180, 0.35)", "width": 1},
        ),
        row=1,
        col=1,
    )
    figure.add_trace(
        go.Scatter(
            x=seasonal_ols.index,
            y=seasonal_ols,
            name="seasonal OLS forecast",
            mode="lines",
            line={"color": "#d62728", "width": 2.2},
        ),
        row=1,
        col=1,
    )
    figure.add_trace(
        go.Scatter(
            x=calendar_profile.index,
            y=calendar_profile,
            name="variant 1: calendar day/hour mean",
            mode="lines",
            line={"color": "#2ca02c", "width": 1.8},
        ),
        row=1,
        col=1,
    )
    figure.add_trace(
        go.Scatter(
            x=smoothed_calendar_profile.index,
            y=smoothed_calendar_profile,
            name=f"smoothed calendar profile ({SMOOTHING_DAYS}d)",
            mode="lines",
            line={"color": "#9467bd", "width": 2.0},
        ),
        row=1,
        col=1,
    )
    figure.add_trace(
        go.Scatter(
            x=seasonal_residual.index,
            y=seasonal_residual,
            name="OLS - actual",
            mode="lines",
            line={"color": "#d62728", "width": 1},
        ),
        row=2,
        col=1,
    )
    figure.add_trace(
        go.Scatter(
            x=smoothed_calendar_residual.index,
            y=smoothed_calendar_residual,
            name=f"smoothed calendar profile ({SMOOTHING_DAYS}d) - actual",
            mode="lines",
            line={"color": "#9467bd", "width": 1},
        ),
        row=2,
        col=1,
    )
    figure.add_trace(
        go.Scatter(
            x=calendar_residual.index,
            y=calendar_residual,
            name="calendar day/hour mean - actual",
            mode="lines",
            line={"color": "#2ca02c", "width": 1},
        ),
        row=2,
        col=1,
    )
    figure.add_hline(y=0, line_width=1, line_dash="dash", line_color="#777", row=2, col=1)

    figure.update_layout(
        title=title,
        template="plotly_white",
        height=780,
        width=1300,
        hovermode="x unified",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
        margin={"l": 70, "r": 35, "t": 95, "b": 55},
    )
    figure.update_yaxes(title_text="Availability share", range=[0, 1], row=1, col=1)
    figure.update_yaxes(title_text="Error", row=2, col=1)
    figure.update_xaxes(title_text="DateTime", row=2, col=1)
    return figure


if __name__ == "__main__":
    main()
