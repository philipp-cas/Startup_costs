from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from startup_costs.config import load_config
from startup_costs.development import add_development_arguments
from startup_costs.paths import ensure_project_directories, get_project_paths


def main() -> None:
    parser = add_development_arguments(argparse.ArgumentParser())
    args = parser.parse_args()
    config = load_config()
    paths = get_project_paths(config)
    ensure_project_directories(paths)

    comparison = build_comparison_frame(config, paths)
    output_csv = paths.results_diagnostics / "gas_capacity_source_comparison_2022_today.csv"
    comparison.to_csv(output_csv, index_label="DateTime")
    figure_dir = paths.results_figures / "gas_capacity_availability_comparison_2022_2026"
    figure_dir.mkdir(parents=True, exist_ok=True)

    plot_sources(
        comparison,
        figure_dir / "gas_capacity_source_comparison_hourly_2022_today.png",
        "Gas capacity and historical generation sources, hourly",
        start=None,
        end=None,
        mode="compact",
    )
    plot_sources(
        comparison,
        figure_dir / "gas_capacity_source_comparison_hourly_2024_06_03_week.png",
        "Gas capacity and historical generation sources, hourly: 2024-06-03 week",
        start="2024-06-03 00:00:00",
        end="2024-06-09 23:00:00",
        mode="compact",
    )
    plot_sources(
        comparison,
        figure_dir / "gas_capacity_source_comparison_hourly_2025_summer.png",
        "Gas capacity and historical generation sources, hourly: summer 2025",
        start="2025-05-01 00:00:00",
        end="2025-08-31 23:00:00",
        mode="compact",
    )
    plot_sources(
        comparison,
        figure_dir / "gas_capacity_source_comparison_focus_model_vs_generation_2025_summer.png",
        "Model gas_avail vs historical gas generation: summer 2025",
        start="2025-05-01 00:00:00",
        end="2025-08-31 23:00:00",
        mode="model_focus",
    )
    plot_sources(
        comparison,
        figure_dir / "gas_capacity_source_comparison_focus_model_vs_generation_2022_2026_hourly.png",
        "Model gas_avail vs historical gas generation: 2022-2026, hourly",
        start=None,
        end=None,
        mode="model_focus",
    )
    plot_sources(
        comparison,
        figure_dir / "gas_capacity_source_comparison_focus_model_vs_generation_2022_2026_daily_mean.png",
        "Model gas_avail vs historical gas generation: 2022-2026, daily mean",
        start=None,
        end=None,
        mode="model_focus",
        resample_freq="d",
    )
    plot_sources(
        comparison,
        figure_dir / "gas_capacity_source_comparison_focus_outage_sources_2025_summer.png",
        "Outage capacity sources vs historical gas generation: summer 2025",
        start="2025-05-01 00:00:00",
        end="2025-08-31 23:00:00",
        mode="outage_focus",
    )
    plot_sources(
        comparison,
        figure_dir / "gas_capacity_source_comparison_focus_outage_sources_2022_2026_hourly.png",
        "Outage capacity sources vs historical gas generation: 2022-2026, hourly",
        start=None,
        end=None,
        mode="outage_focus",
    )
    plot_sources(
        comparison,
        figure_dir / "gas_capacity_source_comparison_focus_outage_sources_2022_2026_daily_mean.png",
        "Outage capacity sources vs historical gas generation: 2022-2026, daily mean",
        start=None,
        end=None,
        mode="outage_focus",
        resample_freq="d",
    )
    summary = summarize_sources(comparison)
    summary.to_csv(paths.results_diagnostics / "gas_capacity_source_comparison_summary_2022_today.csv")
    print(f"Saved comparison data to {output_csv}")
    print(f"Saved comparison figures to {figure_dir}")


def build_comparison_frame(config: dict, paths) -> pd.DataFrame:
    """Load all available gas-capacity and generation sources into one hourly frame."""
    parfum_repo = Path(config["paths"]["parfum_repo"])
    gas_config = config["gas_availability"]
    saved = gas_config["saved_outputs"]

    registered = _read_datetime_csv(paths.data_processed / "gas_registered_availability.csv")
    comparison = registered.copy()
    comparison = comparison.rename(
        columns={
            "gas_outage_registered_capacity": "registered_capacity",
            "gas_outage_registered_available_capacity": "registered_available_capacity",
            "gas_outage_registered_unavailable_capacity": "registered_unavailable_capacity",
        }
    )
    idx = comparison.index

    production_unit_file = paths.data_processed / "gas_production_unit_capacity.csv"
    if production_unit_file.exists():
        production_unit = _read_datetime_csv(production_unit_file).reindex(idx).ffill().bfill()
        comparison = comparison.join(
            production_unit.rename(
                columns={
                    "gas_production_unit_capacity": "production_unit_capacity_14_1_b",
                    "gas_production_unit_count": "production_unit_count_14_1_b",
                }
            ),
            how="left",
        )
        if {"production_unit_capacity_14_1_b", "registered_unavailable_capacity"}.issubset(comparison.columns):
            comparison["production_unit_available_capacity_14_1_b_minus_outages"] = (
                comparison["production_unit_capacity_14_1_b"] - comparison["registered_unavailable_capacity"]
            ).clip(lower=0)

    saved_installed = _read_source_series(
        parfum_repo / saved["ts_ins_file"],
        gas_config.get("production_type", "Fossil Gas"),
        idx,
        "saved_total_installed_capacity",
    )
    saved_available = _read_source_series(
        parfum_repo / saved["ts_pt_av_abs_file"],
        gas_config.get("production_type", "Fossil Gas"),
        idx,
        "saved_outage_available_capacity",
    )
    saved_rel = _read_source_series(
        parfum_repo / saved["ts_pt_av_rel_file"],
        gas_config.get("production_type", "Fossil Gas"),
        idx,
        "saved_outage_availability_factor",
    )
    comparison = comparison.join([saved_installed, saved_available, saved_rel], how="left")

    canonical_path = paths.data_processed / "canonical_dataset.csv"
    if canonical_path.exists():
        canonical = _read_datetime_csv(canonical_path)
        canonical_cols = [
            "gas_installed_capacity",
            "gas_technical_avail",
            "gas_capacity_basis_mw",
            "gas_market_capacity_cap_mw",
            "gas_avail",
            "gas_act",
        ]
        existing = [column for column in canonical_cols if column in canonical.columns]
        comparison = comparison.join(canonical[existing].reindex(idx), how="left")

    generation_file = parfum_repo / config["parfum_default_sources"]["generation_file"]
    generation_col = config["parfum_default_sources"]["generation_col"]
    if generation_file.exists():
        generation = _read_datetime_excel(generation_file)
        if generation_col in generation.columns:
            comparison["historical_gas_generation"] = pd.to_numeric(
                generation[generation_col],
                errors="coerce",
            ).reindex(idx)

    return comparison


def plot_sources(
    df: pd.DataFrame,
    output_path: Path,
    title: str,
    start: str | None,
    end: str | None,
    mode: str = "compact",
    resample_freq: str | None = None,
) -> None:
    """Plot available gas capacity concepts and historical gas generation."""
    plot_data = df.copy()
    if start is not None or end is not None:
        plot_data = plot_data.loc[start:end]
    if resample_freq is not None:
        plot_data = plot_data.resample(resample_freq).mean(numeric_only=True)
    columns = _plot_columns_for_mode(mode)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 5.5))
    plotted = 0
    for column, label, linewidth, color, linestyle in columns:
        if column in plot_data.columns and plot_data[column].notna().any():
            ax.plot(
                plot_data.index,
                plot_data[column],
                label=label,
                linewidth=linewidth,
                color=color,
                linestyle=linestyle,
                alpha=0.9,
            )
            plotted += 1
    ax.set_title(title)
    ax.set_ylabel("MW")
    ax.grid(True, alpha=0.25)
    if plotted:
        ax.legend(loc="upper left", ncol=2, fontsize=8)
    else:
        ax.text(0.5, 0.5, "No data in selected window", ha="center", va="center", transform=ax.transAxes)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def _plot_columns_for_mode(mode: str) -> list[tuple[str, str, float, str, str]]:
    """Return a restrained line set for readable capacity diagnostics."""
    if mode == "model_focus":
        return [
            ("historical_gas_generation", "historical gas generation", 1.4, "black", "-"),
            ("gas_avail", "model gas_avail", 1.8, "tab:blue", "-"),
            ("gas_market_capacity_cap_mw", "empirical market cap", 1.2, "tab:blue", "--"),
        ]
    if mode == "outage_focus":
        return [
            ("historical_gas_generation", "historical gas generation", 1.4, "black", "-"),
            ("production_unit_capacity_14_1_b", "14.1.B production-unit capacity", 1.5, "tab:purple", "-"),
            (
                "production_unit_available_capacity_14_1_b_minus_outages",
                "14.1.B capacity minus registered outages",
                1.4,
                "tab:purple",
                "--",
            ),
            ("saved_outage_available_capacity", "saved outage available capacity", 1.5, "tab:green", "-"),
            ("registered_available_capacity", "registered outage available capacity", 1.5, "tab:red", "-"),
        ]
    if mode == "compact":
        return [
            ("historical_gas_generation", "historical gas generation", 1.4, "black", "-"),
            ("gas_avail", "model gas_avail", 1.7, "tab:blue", "-"),
            ("production_unit_capacity_14_1_b", "14.1.B production-unit capacity", 1.4, "tab:purple", "-"),
            ("saved_outage_available_capacity", "saved outage available capacity", 1.3, "tab:green", "-"),
        ]
    raise ValueError(f"Unsupported plot mode: {mode}")


def summarize_sources(df: pd.DataFrame) -> pd.DataFrame:
    """Create descriptive diagnostics for the compared capacity sources."""
    numeric = df.select_dtypes(include="number")
    summary = numeric.describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95]).T
    if {"historical_gas_generation", "registered_available_capacity"}.issubset(df.columns):
        summary.loc["max_generation_to_registered_available", "mean"] = (
            df["historical_gas_generation"] / df["registered_available_capacity"].replace(0, pd.NA)
        ).max()
    if {"historical_gas_generation", "saved_outage_available_capacity"}.issubset(df.columns):
        summary.loc["max_generation_to_saved_available", "mean"] = (
            df["historical_gas_generation"] / df["saved_outage_available_capacity"].replace(0, pd.NA)
        ).max()
    if {"historical_gas_generation", "gas_avail"}.issubset(df.columns):
        summary.loc["max_generation_to_model_gas_avail", "mean"] = (
            df["historical_gas_generation"] / df["gas_avail"].replace(0, pd.NA)
        ).max()
    if {"historical_gas_generation", "production_unit_capacity_14_1_b"}.issubset(df.columns):
        summary.loc["max_generation_to_production_unit_capacity_14_1_b", "mean"] = (
            df["historical_gas_generation"] / df["production_unit_capacity_14_1_b"].replace(0, pd.NA)
        ).max()
    if {"historical_gas_generation", "production_unit_available_capacity_14_1_b_minus_outages"}.issubset(df.columns):
        summary.loc["max_generation_to_production_unit_available_14_1_b_minus_outages", "mean"] = (
            df["historical_gas_generation"]
            / df["production_unit_available_capacity_14_1_b_minus_outages"].replace(0, pd.NA)
        ).max()
    return summary


def _read_datetime_csv(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, parse_dates=["DateTime"])
    return frame.set_index("DateTime").sort_index()


def _read_datetime_excel(path: Path) -> pd.DataFrame:
    frame = pd.read_excel(path, parse_dates=["DateTime"])
    return frame.set_index("DateTime").sort_index()


def _read_source_series(path: Path, column: str, index: pd.DatetimeIndex, name: str) -> pd.Series:
    frame = pd.read_csv(path)
    datetime_col = "DateTime" if "DateTime" in frame.columns else frame.columns[0]
    frame[datetime_col] = pd.to_datetime(frame[datetime_col], errors="coerce")
    frame = frame.set_index(datetime_col).sort_index()
    if column not in frame.columns:
        raise KeyError(f"{path} does not contain column {column!r}.")
    return pd.to_numeric(frame[column], errors="coerce").reindex(index).rename(name)


if __name__ == "__main__":
    main()
