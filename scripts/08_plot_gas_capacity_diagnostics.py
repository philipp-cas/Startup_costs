from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import argparse

import pandas as pd

from startup_costs.config import load_config
from startup_costs.data.sample import sample_from_config
from startup_costs.development import add_development_arguments, apply_smoke_test_overrides, figure_path, processed_csv
from startup_costs.logging_utils import setup_logging
from startup_costs.paths import ensure_project_directories, get_project_paths
from startup_costs.plotting.diagnostics_plots import plot_gas_capacity_availability_generation


def main() -> None:
    parser = add_development_arguments(argparse.ArgumentParser())
    args = parser.parse_args()
    config = apply_smoke_test_overrides(load_config(), args.smoke_test)
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "08_plot_gas_capacity_diagnostics.log", logger_name="08_capacity_plots")

    dataset_path = processed_csv(paths, "canonical_dataset", args.smoke_test)
    df = pd.read_csv(dataset_path, parse_dates=["DateTime"]).set_index("DateTime").sort_index()
    logger.info("Loaded canonical dataset from %s with %s rows.", dataset_path, len(df))

    plot_gas_capacity_availability_generation(
        df,
        figure_path(paths, "gas_capacity_availability_generation_daily", args.smoke_test),
        title="Gas capacity, availability, and historical generation: full canonical sample",
        resample_freq="d",
    )

    sample = sample_from_config(df, config["sample"])
    plot_gas_capacity_availability_generation(
        sample,
        figure_path(paths, "gas_capacity_availability_generation_config_sample", args.smoke_test),
        title="Gas capacity, availability, and historical generation: configured sample",
        resample_freq="d",
    )

    week_start = pd.Timestamp("2024-06-03")
    week_end = week_start + pd.Timedelta(days=7) - pd.Timedelta(hours=1)
    if df.index.min() <= week_start and df.index.max() >= week_end:
        week = df.loc[week_start:week_end]
        plot_gas_capacity_availability_generation(
            week,
            figure_path(paths, "gas_capacity_availability_generation_selected_week_2024_06_03", args.smoke_test),
            title="Gas capacity, availability, and historical generation: 2024-06-03 week",
            resample_freq=None,
        )

    monthly = build_monthly_capacity_summary(df)
    summary_path = paths.results_diagnostics / (
        "gas_capacity_generation_monthly_summary_smoke.csv"
        if args.smoke_test
        else "gas_capacity_generation_monthly_summary.csv"
    )
    monthly.to_csv(summary_path, index=False)
    logger.info("Saved gas-capacity diagnostics to %s and figures to %s.", summary_path, paths.results_figures)


def build_monthly_capacity_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Summarize gas capacity and generation levels by month for diagnostics."""
    required = ["gas_act", "gas_installed_capacity", "gas_technical_avail", "gas_avail"]
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise KeyError(f"monthly gas-capacity summary missing required columns: {missing}")

    work = df.copy()
    work["month"] = work.index.strftime("%Y-%m")
    grouped = work.groupby("month", sort=True)
    monthly = pd.DataFrame({"month": sorted(work["month"].unique())})
    monthly["mean_installed_capacity_mw"] = grouped["gas_installed_capacity"].mean().to_numpy()
    monthly["mean_technical_availability_mw"] = grouped["gas_technical_avail"].mean().to_numpy()
    monthly["mean_model_gas_avail_mw"] = grouped["gas_avail"].mean().to_numpy()
    monthly["max_historical_generation_mw"] = grouped["gas_act"].max().to_numpy()
    monthly["mean_historical_generation_mw"] = grouped["gas_act"].mean().to_numpy()
    monthly["p95_historical_generation_mw"] = grouped["gas_act"].quantile(0.95).to_numpy()
    if "gas_availability_factor" in df.columns:
        monthly["mean_outage_availability_factor"] = grouped["gas_availability_factor"].mean().to_numpy()
    if "gas_market_capacity_cap_mw" in df.columns:
        monthly["mean_market_capacity_cap_mw"] = grouped["gas_market_capacity_cap_mw"].mean().to_numpy()
    work["generation_to_model_avail"] = work["gas_act"] / work["gas_avail"].replace(0, pd.NA)
    work["generation_to_technical_avail"] = work["gas_act"] / work["gas_technical_avail"].replace(0, pd.NA)
    work["model_avail_minus_generation_mw"] = work["gas_avail"] - work["gas_act"]
    grouped = work.groupby("month", sort=True)
    monthly["max_generation_to_model_avail"] = grouped["generation_to_model_avail"].max().astype(float).to_numpy()
    monthly["max_generation_to_technical_avail"] = grouped["generation_to_technical_avail"].max().astype(float).to_numpy()
    monthly["mean_model_avail_minus_generation_mw"] = grouped["model_avail_minus_generation_mw"].mean().to_numpy()
    return monthly


if __name__ == "__main__":
    main()
