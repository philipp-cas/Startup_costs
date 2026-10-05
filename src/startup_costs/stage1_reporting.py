"""Stage 1 calibration tables, plots, and markdown report."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from startup_costs.dispatch.baseline import run_exogenous_price_baseline
from startup_costs.estimation.loss_functions import generation_error_metrics

LOGGER = logging.getLogger(__name__)


def write_stage1_calibration_outputs(
    *,
    config: dict[str, Any],
    paths,
    sensitivity: pd.DataFrame,
    best_parameters: pd.DataFrame,
    dataset_sample: pd.DataFrame,
    must_run: pd.Series,
    flexible_inputs: pd.DataFrame,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    price_mode: str,
    dispatch_rule: str,
    smoke_test: bool,
    rho: pd.Series | None = None,
    rho_mode: str | None = None,
    rho_constant: float | None = None,
    use_own_quantity_impact: bool = True,
    price_floor: float | None = None,
    price_cap: float | None = None,
) -> dict[str, Path]:
    """Write the Stage 1 calibration package.

    Stage 1 is the historical ex-post calibration using observed prices as
    exogenous inputs. The dynamic gas states produced here are diagnostics of
    the calibration run. They are not a fixed state path for ParFUM; later model
    coupling should transfer the calibrated rule and parameters and recompute
    states recursively inside the fundamental-model workflow.
    """
    case_name = _case_name(config, smoke_test)
    table_dir = _stage1_dir(paths.results_tables, smoke_test, case_name)
    figure_dir = _stage1_dir(paths.results_figures, smoke_test, case_name)
    report_path = _stage1_report_path(paths.results_reports, smoke_test, case_name)
    for directory in [table_dir, figure_dir, report_path.parent]:
        directory.mkdir(parents=True, exist_ok=True)
    LOGGER.info("Writing Stage 1 output package: case=%s tables=%s figures=%s report=%s.", case_name, table_dir, figure_dir, report_path)

    sensitivity_path = table_dir / "startup_cost_sensitivity.csv"
    best_path = table_dir / "best_startup_cost_parameters.csv"
    sensitivity.to_csv(sensitivity_path, index=False)
    best_parameters.to_csv(best_path, index=False)

    primary_objective = config.get("estimation", {}).get("primary_objective", "rmse")
    primary_row = _primary_best_row(best_parameters, primary_objective)
    best_sc = float(primary_row["startup_cost_per_mw"])
    LOGGER.info("Selected best startup_cost_per_mw=%s by primary_objective=%s.", best_sc, primary_objective)

    LOGGER.info("Running best-dispatch reconstruction for reporting.")
    dispatch, diagnostics, comparison = _run_best_dispatch(
        config=config,
        dataset_sample=dataset_sample,
        must_run=must_run,
        class_capacity=class_capacity,
        efficiency_classes=efficiency_classes,
        price_mode=price_mode,
        dispatch_rule=dispatch_rule,
        startup_cost_per_mw=best_sc,
        rho=rho,
        rho_mode=rho_mode,
        rho_constant=rho_constant,
        use_own_quantity_impact=use_own_quantity_impact,
        price_floor=price_floor,
        price_cap=price_cap,
    )
    metric_comparison = _comparison_for_metrics(comparison, config["dispatch"])
    best_summary = _build_best_dispatch_summary(metric_comparison, dispatch)
    best_summary.to_csv(table_dir / "best_dispatch_summary.csv", index=False)
    _build_transition_summary(dispatch).to_csv(table_dir / "state_transition_summary.csv", index=False)
    _build_capacity_basis_diagnostics(dataset_sample, flexible_inputs).to_csv(
        table_dir / "capacity_basis_diagnostics.csv",
        index_label="DateTime",
    )
    diagnostics.to_csv(table_dir / "best_dispatch_rule_diagnostics.csv", index=False)

    static_comparison = None
    static_metrics = None
    if dispatch_rule != "static_merit_order":
        LOGGER.info("Running static merit-order benchmark for reporting.")
        _, _, static_comparison = _run_best_dispatch(
            config=config,
            dataset_sample=dataset_sample,
            must_run=must_run,
            class_capacity=class_capacity,
            efficiency_classes=efficiency_classes,
            price_mode=price_mode,
            dispatch_rule="static_merit_order",
            startup_cost_per_mw=best_sc,
            rho=rho,
            rho_mode=rho_mode,
            rho_constant=rho_constant,
            use_own_quantity_impact=use_own_quantity_impact,
            price_floor=price_floor,
            price_cap=price_cap,
        )
        static_metrics = pd.DataFrame(
            [generation_error_metrics(metric_comparison["observed_flexible_gas_generation"], static_comparison["simulated_flexible_gas_generation"])]
        )
        static_metrics.insert(0, "benchmark", "static_merit_order")
        static_metrics.to_csv(table_dir / "static_merit_order_benchmark.csv", index=False)

    LOGGER.info("Writing Stage 1 PNG and HTML figures.")
    _plot_objective_curve(sensitivity, primary_row, figure_dir / "objective_curve.png")
    _plot_flexible_timeseries(metric_comparison, figure_dir / "observed_vs_simulated_flexible_generation.png")
    _plot_representative_week(metric_comparison, static_comparison, figure_dir / "representative_week_flexible_generation.png")
    _plot_representative_week_total_generation(
        metric_comparison,
        static_comparison,
        figure_dir / "representative_week_total_gas_generation.png",
    )
    _plot_total_generation_with_static(
        metric_comparison,
        static_comparison,
        figure_dir / "observed_vs_simulated_total_gas_generation_with_static.png",
    )
    _plot_average_hourly_total_generation(
        metric_comparison,
        static_comparison,
        figure_dir / "average_hourly_total_gas_generation_profile.png",
    )
    _plot_analysis_period_generation_capacity(
        metric_comparison,
        static_comparison,
        figure_dir / "analysis_period_generation_capacity_comparison.png",
    )
    _plot_total_generation(metric_comparison, figure_dir / "observed_vs_simulated_total_gas_generation.png")
    _plot_scatter(metric_comparison, figure_dir / "observed_vs_simulated_flexible_scatter.png")
    _plot_residuals(metric_comparison, figure_dir / "flexible_generation_residuals.png")
    _plot_state_shares_grid(sensitivity, figure_dir / "state_shares_over_startup_cost_grid.png")
    _plot_start_shutdown_grid(sensitivity, figure_dir / "starts_shutdowns_over_startup_cost_grid.png")
    _plot_state_heatmap(dispatch, figure_dir / "state_heatmap_representative_week.png")
    _plot_capacity_basis(_build_capacity_basis_diagnostics(dataset_sample, flexible_inputs), figure_dir / "capacity_basis_diagnostics.png")
    _write_interactive_stage1_figures(
        sensitivity=sensitivity,
        primary_row=primary_row,
        metric_comparison=metric_comparison,
        static_comparison=static_comparison,
        dispatch=dispatch,
        capacity=_build_capacity_basis_diagnostics(dataset_sample, flexible_inputs),
        figure_dir=figure_dir,
    )

    _write_report(
        path=report_path,
        config=config,
        sensitivity=sensitivity,
        primary_row=primary_row,
        best_summary=best_summary.iloc[0],
        static_metrics=static_metrics,
        table_dir=table_dir,
        figure_dir=figure_dir,
        price_mode=price_mode,
        dispatch_rule=dispatch_rule,
        smoke_test=smoke_test,
        case_name=case_name,
    )
    LOGGER.info("Finished Stage 1 output package for case=%s.", case_name)

    return {
        "stage1_sensitivity": sensitivity_path,
        "stage1_best_parameters": best_path,
        "stage1_best_summary": table_dir / "best_dispatch_summary.csv",
        "stage1_report": report_path,
        "stage1_figures": figure_dir,
    }


def _stage1_dir(base: Path, smoke_test: bool, case_name: str) -> Path:
    path = base / "stage1_calibration"
    if smoke_test:
        path = path / "smoke"
    return path / case_name


def _stage1_report_path(base: Path, smoke_test: bool, case_name: str) -> Path:
    suffix = "_smoke" if smoke_test else ""
    return base / "stage1_calibration" / case_name / f"stage1_calibration_report{suffix}.md"


def _case_name(config: dict[str, Any], smoke_test: bool) -> str:
    configured = str(config.get("stage1_run", {}).get("case_name", "")).strip()
    if not configured:
        configured = "smoke" if smoke_test else "full"
    safe = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in configured)
    safe = safe.strip("._-")
    return safe or ("smoke" if smoke_test else "full")


def _primary_best_row(best_parameters: pd.DataFrame, primary_objective: str) -> pd.Series:
    label = f"best_primary_{primary_objective}"
    primary = best_parameters[best_parameters["selection_metric"] == label]
    if primary.empty:
        primary = best_parameters[best_parameters["selection_metric"].astype(str).str.startswith("best_primary_")]
    if primary.empty:
        raise ValueError("best_parameters does not contain a primary-objective row.")
    return primary.iloc[0]


def _run_best_dispatch(
    *,
    config: dict[str, Any],
    dataset_sample: pd.DataFrame,
    must_run: pd.Series,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    price_mode: str,
    dispatch_rule: str,
    startup_cost_per_mw: float,
    rho: pd.Series | None,
    rho_mode: str | None,
    rho_constant: float | None,
    use_own_quantity_impact: bool,
    price_floor: float | None,
    price_cap: float | None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    dispatch = config["dispatch"]
    fleet = config["fleet"]
    return run_exogenous_price_baseline(
        df=dataset_sample,
        must_run=must_run,
        class_capacity=class_capacity,
        efficiency_classes=efficiency_classes,
        price_col=dispatch.get("price_col", "da_price"),
        fuel_cost_col=dispatch.get("fuel_cost_col", "gas_mc"),
        availability_col=dispatch.get("availability_col", "gas_avail"),
        observed_generation_col=dispatch.get("observed_generation_col", "gas_act"),
        startup_cost_per_mw=startup_cost_per_mw,
        mso_frac=fleet.get("mso_frac", 0.30),
        price_endogeneity_mode=price_mode,
        rho=rho,
        use_own_quantity_impact=use_own_quantity_impact,
        price_floor=price_floor,
        price_cap=price_cap,
        dispatch_rule=dispatch_rule,
        initial_online_state=int(dispatch.get("initial_online_state", 0)),
        forecast_horizon_hours=int(dispatch.get("forecast_horizon_hours", 24)),
        discount_factor=float(dispatch.get("discount_factor", 1.0)),
        terminal_value=dispatch.get("terminal_value", "zero"),
        drop_last_incomplete_horizon=bool(dispatch.get("drop_last_incomplete_horizon", True)),
    )


def _comparison_for_metrics(comparison: pd.DataFrame, dispatch_config: dict[str, Any]) -> pd.DataFrame:
    if (
        dispatch_config.get("rule", "rolling_horizon_dp") == "rolling_horizon_dp"
        and bool(dispatch_config.get("drop_last_incomplete_horizon", True))
        and "used_for_calibration_objective" in comparison.columns
    ):
        return comparison[comparison["used_for_calibration_objective"].fillna(True).astype(bool)]
    return comparison


def _build_best_dispatch_summary(comparison: pd.DataFrame, dispatch: pd.DataFrame) -> pd.DataFrame:
    metrics = generation_error_metrics(
        comparison["observed_flexible_gas_generation"],
        comparison["simulated_flexible_gas_generation"],
    )
    state_shares = dispatch["state"].value_counts(normalize=True)
    row = {
        "mean_observed_flexible_generation_MW": float(comparison["observed_flexible_gas_generation"].mean()),
        "mean_simulated_flexible_generation_MW": float(comparison["simulated_flexible_gas_generation"].mean()),
        "RMSE": metrics["RMSE"],
        "nrmse": metrics["nrmse"],
        "MAE": metrics["MAE"],
        "bias": metrics["bias"],
        "under_MWh": metrics["under_MWh"],
        "over_MWh": metrics["over_MWh"],
        "total_abs_MWh": metrics["total_abs_MWh"],
        "total_starts": int(dispatch["startup"].fillna(False).astype(bool).sum()) if "startup" in dispatch else 0,
        "total_shutdowns": int(dispatch["shutdown"].fillna(False).astype(bool).sum()) if "shutdown" in dispatch else 0,
        "OFF_share": float(state_shares.get("OFF", 0.0)),
        "ON_MSO_share": float(state_shares.get("ON_MSO", 0.0)),
        "ON_FULL_share": float(state_shares.get("ON_FULL", 0.0)),
    }
    for column, name in [
        ("gas_online_capacity_MW", "average_online_capacity_MW"),
        ("gas_offline_capacity_MW", "average_offline_capacity_MW"),
        ("gas_mso_generation_MW", "average_MSO_generation_MW"),
        ("gas_full_generation_MW", "average_full_load_generation_MW"),
    ]:
        if column in comparison:
            row[name] = float(comparison[column].mean())
    return pd.DataFrame([row])


def _build_transition_summary(dispatch: pd.DataFrame) -> pd.DataFrame:
    reset = dispatch.reset_index()
    previous = pd.Series(
        np.where(reset["previous_online_state"].astype(int) == 1, "ON", "OFF"),
        index=reset.index,
    )
    transition = previous.str.cat(reset["state"].astype(str), sep=" -> ").rename("transition")
    order = ["OFF -> OFF", "OFF -> ON_MSO", "OFF -> ON_FULL", "ON -> OFF", "ON -> ON_MSO", "ON -> ON_FULL"]
    counts = transition.value_counts().reindex(order, fill_value=0)
    return counts.rename_axis("transition").reset_index(name="count")


def _build_capacity_basis_diagnostics(dataset_sample: pd.DataFrame, flexible_inputs: pd.DataFrame) -> pd.DataFrame:
    columns = {}
    for source, label in [
        ("gas_installed_capacity", "raw_installed_capacity_MW"),
        ("gas_technical_avail", "gas_technical_avail_MW"),
        ("gas_capacity_basis_mw", "gas_capacity_basis_MW"),
        ("gas_avail", "gas_avail_used_for_dispatch_MW"),
    ]:
        if source in dataset_sample.columns:
            columns[label] = pd.to_numeric(dataset_sample[source], errors="coerce")
    for source in [
        "observed_gas_generation",
        "estimated_must_run_generation",
        "observed_flexible_gas_generation",
        "flexible_available_gas_capacity",
    ]:
        if source in flexible_inputs.columns:
            columns[source] = pd.to_numeric(flexible_inputs[source], errors="coerce")
    return pd.DataFrame(columns, index=dataset_sample.index)


def _plot_objective_curve(sensitivity: pd.DataFrame, primary_row: pd.Series, output_path: Path) -> None:
    primary_objective = str(primary_row.get("primary_objective", "rmse"))
    primary_column = _objective_column(primary_objective)
    primary_label = _objective_label(primary_column)
    secondary_column = _secondary_objective_column(primary_column, sensitivity)

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(
        sensitivity["startup_cost_per_mw"],
        sensitivity[primary_column],
        marker="o",
        label=f"Primary: {primary_label}",
    )
    if secondary_column is not None:
        ax2 = ax.twinx()
        ax2.plot(
            sensitivity["startup_cost_per_mw"],
            sensitivity[secondary_column],
            marker="s",
            color="tab:orange",
            label=_objective_label(secondary_column),
        )
        ax2.set_ylabel(_objective_label(secondary_column))
        ax2.set_ylim(bottom=0)
        ax2.legend(loc="upper right")

    best_sc = float(primary_row["startup_cost_per_mw"])
    ax.axvline(best_sc, color="black", linestyle="--", linewidth=1, label=f"best {primary_objective}: {best_sc:g}")
    ax.set_xlabel("startup_cost_per_mw")
    ax.set_ylabel(primary_label)
    ax.set_title(f"Stage 1 objective curve: primary={primary_objective}")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left")
    _savefig(fig, output_path)


def _plot_flexible_timeseries(comparison: pd.DataFrame, output_path: Path) -> None:
    data = comparison[["observed_flexible_gas_generation", "simulated_flexible_gas_generation"]]
    data = _manageable_timeseries(data)
    fig, ax = plt.subplots(figsize=(12, 4))
    data.plot(ax=ax, linewidth=1)
    ax.set_ylabel("MW")
    ax.set_title("Observed vs simulated flexible gas generation")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    _savefig(fig, output_path)


def _plot_representative_week(comparison: pd.DataFrame, static_comparison: pd.DataFrame | None, output_path: Path) -> None:
    week = comparison.loc[comparison.index < comparison.index.min() + pd.Timedelta(days=7)].copy()
    data = week[["observed_flexible_gas_generation", "simulated_flexible_gas_generation"]].copy()
    if static_comparison is not None:
        data["static_merit_order_simulated_generation"] = static_comparison.reindex(week.index)["simulated_flexible_gas_generation"]
    fig, ax = plt.subplots(figsize=(12, 4))
    data.plot(ax=ax, linewidth=1)
    ax.set_ylabel("MW")
    ax.set_title("Representative week: flexible gas generation")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    _savefig(fig, output_path)


def _plot_representative_week_total_generation(
    comparison: pd.DataFrame,
    static_comparison: pd.DataFrame | None,
    output_path: Path,
) -> None:
    week = comparison.loc[comparison.index < comparison.index.min() + pd.Timedelta(days=7)].copy()
    data = week[["observed_gas_generation", "simulated_total_gas_generation"]].copy()
    data = data.rename(columns={"simulated_total_gas_generation": "rolling_horizon_dp_total_generation"})
    if static_comparison is not None:
        data["static_merit_order_total_generation"] = static_comparison.reindex(week.index)[
            "simulated_total_gas_generation"
        ]
    fig, ax = plt.subplots(figsize=(12, 4))
    data.plot(ax=ax, linewidth=1)
    ax.set_ylabel("MW")
    ax.set_title("Representative week: actual gas generation vs rolling DP and static merit order")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    _savefig(fig, output_path)


def _plot_total_generation(comparison: pd.DataFrame, output_path: Path) -> None:
    data = comparison[["observed_gas_generation", "simulated_total_gas_generation"]]
    data = _manageable_timeseries(data)
    fig, ax = plt.subplots(figsize=(12, 4))
    data.plot(ax=ax, linewidth=1)
    ax.set_ylabel("MW")
    ax.set_title("Observed vs simulated total gas generation")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    _savefig(fig, output_path)


def _plot_total_generation_with_static(
    comparison: pd.DataFrame,
    static_comparison: pd.DataFrame | None,
    output_path: Path,
) -> None:
    data = comparison[["observed_gas_generation", "simulated_total_gas_generation"]].copy()
    data = data.rename(columns={"simulated_total_gas_generation": "rolling_horizon_dp_total_generation"})
    if static_comparison is not None:
        data["static_merit_order_total_generation"] = static_comparison.reindex(comparison.index)[
            "simulated_total_gas_generation"
        ]
    data = _manageable_timeseries(data)
    fig, ax = plt.subplots(figsize=(12, 4))
    data.plot(ax=ax, linewidth=1)
    ax.set_ylabel("MW")
    ax.set_title("Actual gas generation vs rolling DP and static merit order")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    _savefig(fig, output_path)


def _plot_average_hourly_total_generation(
    comparison: pd.DataFrame,
    static_comparison: pd.DataFrame | None,
    output_path: Path,
) -> None:
    profile = _average_hourly_total_generation_profile(comparison, static_comparison)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    profile.plot(ax=ax, marker="o", linewidth=1.4)
    ax.set_xlabel("Hour of day")
    ax.set_ylabel("Average generation MW")
    ax.set_title("Average hourly total gas generation profile")
    ax.set_xticks(range(24))
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    _savefig(fig, output_path)


def _plot_analysis_period_generation_capacity(
    comparison: pd.DataFrame,
    static_comparison: pd.DataFrame | None,
    output_path: Path,
) -> None:
    """Plot actual generation, DP/static simulations, and availability."""
    columns = ["observed_gas_generation", "simulated_total_gas_generation"]
    if "available_gas_capacity" in comparison.columns:
        columns.append("available_gas_capacity")
    if "flexible_available_gas_capacity" in comparison.columns:
        columns.append("flexible_available_gas_capacity")
    data = comparison[columns].copy()
    data = data.rename(
        columns={
            "observed_gas_generation": "actual_gas_generation",
            "simulated_total_gas_generation": "rolling_horizon_dp_total_generation",
            "available_gas_capacity": "available_gas_capacity_used",
            "flexible_available_gas_capacity": "flexible_available_capacity",
        }
    )
    if static_comparison is not None:
        data["static_merit_order_total_generation"] = static_comparison.reindex(comparison.index)[
            "simulated_total_gas_generation"
        ]
    data = _manageable_timeseries(data)
    fig, ax = plt.subplots(figsize=(13, 5))
    line_style = {
        "actual_gas_generation": ("black", "-", 1.4),
        "rolling_horizon_dp_total_generation": ("tab:blue", "-", 1.2),
        "static_merit_order_total_generation": ("tab:orange", "--", 1.1),
        "available_gas_capacity_used": ("tab:green", "-", 1.2),
        "flexible_available_capacity": ("tab:green", ":", 1.0),
    }
    for column in data.columns:
        color, linestyle, linewidth = line_style.get(column, (None, "-", 1.0))
        ax.plot(data.index, data[column], label=column, color=color, linestyle=linestyle, linewidth=linewidth)
    ax.set_ylabel("MW")
    ax.set_title("Analysis period: actual gas generation, DP/static dispatch, and availability")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left", ncol=2, fontsize=8)
    _savefig(fig, output_path)


def _plot_scatter(comparison: pd.DataFrame, output_path: Path) -> None:
    observed = comparison["observed_flexible_gas_generation"]
    simulated = comparison["simulated_flexible_gas_generation"]
    limit = float(max(observed.max(), simulated.max()))
    fig, ax = plt.subplots(figsize=(5.5, 5.5))
    ax.scatter(observed, simulated, s=8, alpha=0.35)
    ax.plot([0, limit], [0, limit], color="black", linestyle="--", linewidth=1)
    ax.set_xlabel("Observed flexible generation MW")
    ax.set_ylabel("Simulated flexible generation MW")
    ax.set_title("Observed vs simulated flexible generation")
    ax.set_xlim(left=0)
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    _savefig(fig, output_path)


def _plot_residuals(comparison: pd.DataFrame, output_path: Path) -> None:
    residual = comparison["observed_flexible_gas_generation"] - comparison["simulated_flexible_gas_generation"]
    residual = _manageable_timeseries(residual.to_frame("residual_MW"))["residual_MW"]
    fig, ax = plt.subplots(figsize=(12, 4))
    residual.plot(ax=ax, linewidth=1)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_ylabel("Observed - simulated MW")
    ax.set_title("Flexible generation residuals")
    ax.grid(True, alpha=0.3)
    _savefig(fig, output_path)


def _plot_state_shares_grid(sensitivity: pd.DataFrame, output_path: Path) -> None:
    columns = [column for column in ["OFF_share", "ON_MSO_share", "ON_FULL_share"] if column in sensitivity.columns]
    if not columns:
        return
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for column in columns:
        ax.plot(sensitivity["startup_cost_per_mw"], sensitivity[column], marker="o", label=column)
    ax.set_xlabel("startup_cost_per_mw")
    ax.set_ylabel("Share of class-hours")
    ax.set_title("State shares over startup-cost grid")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    ax.legend()
    _savefig(fig, output_path)


def _plot_start_shutdown_grid(sensitivity: pd.DataFrame, output_path: Path) -> None:
    columns = [column for column in ["total_starts", "total_shutdowns"] if column in sensitivity.columns]
    if not columns:
        return
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for column in columns:
        ax.plot(sensitivity["startup_cost_per_mw"], sensitivity[column], marker="o", label=column)
    ax.set_xlabel("startup_cost_per_mw")
    ax.set_ylabel("Count")
    ax.set_title("Starts and shutdowns over startup-cost grid")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    ax.legend()
    _savefig(fig, output_path)


def _plot_state_heatmap(dispatch: pd.DataFrame, output_path: Path) -> None:
    week_index = dispatch.index.get_level_values("DateTime")
    selected = dispatch.loc[week_index < week_index.min() + pd.Timedelta(days=7)].reset_index()
    if selected.empty:
        return
    order = selected.groupby("class_id")["eta_full"].first().sort_values().index
    matrix = selected.pivot(index="DateTime", columns="class_id", values="state").reindex(columns=order)
    codes = matrix.apply(lambda column: column.map({"OFF": 0, "ON_MSO": 1, "ON_FULL": 2})).astype(float)
    fig, ax = plt.subplots(figsize=(12, 4.5))
    image = ax.imshow(codes.T, aspect="auto", interpolation="nearest", cmap="viridis", vmin=0, vmax=2)
    ax.set_title("Representative week: dispatch states by efficiency class")
    ax.set_xlabel("Hour")
    ax.set_ylabel("Class ordered by eta_full")
    cbar = fig.colorbar(image, ax=ax, ticks=[0, 1, 2])
    cbar.ax.set_yticklabels(["OFF", "ON_MSO", "ON_FULL"])
    _savefig(fig, output_path)


def _plot_capacity_basis(capacity: pd.DataFrame, output_path: Path) -> None:
    columns = [
        column
        for column in [
            "observed_gas_generation",
            "estimated_must_run_generation",
            "observed_flexible_gas_generation",
            "gas_avail_used_for_dispatch_MW",
            "flexible_available_gas_capacity",
        ]
        if column in capacity.columns
    ]
    if not columns:
        return
    data = _manageable_timeseries(capacity[columns])
    fig, ax = plt.subplots(figsize=(12, 4.5))
    data.plot(ax=ax, linewidth=1)
    ax.set_ylabel("MW")
    ax.set_title("Stage 1 gas capacity basis and flexible generation inputs")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.3)
    _savefig(fig, output_path)


def _write_interactive_stage1_figures(
    *,
    sensitivity: pd.DataFrame,
    primary_row: pd.Series,
    metric_comparison: pd.DataFrame,
    static_comparison: pd.DataFrame | None,
    dispatch: pd.DataFrame,
    capacity: pd.DataFrame,
    figure_dir: Path,
) -> None:
    """Write interactive HTML versions of the main Stage 1 diagnostics."""
    figure_dir.mkdir(parents=True, exist_ok=True)
    _html_objective_curve(sensitivity, primary_row, figure_dir / "objective_curve.html")
    _html_flexible_timeseries(
        metric_comparison,
        static_comparison,
        figure_dir / "observed_vs_simulated_flexible_generation.html",
    )
    _html_total_generation(
        metric_comparison,
        static_comparison,
        figure_dir / "observed_vs_simulated_total_gas_generation_with_static.html",
    )
    _html_average_hourly_total_generation(
        metric_comparison,
        static_comparison,
        figure_dir / "average_hourly_total_gas_generation_profile.html",
    )
    _html_generation_capacity(
        metric_comparison,
        static_comparison,
        figure_dir / "analysis_period_generation_capacity_comparison.html",
    )
    _html_residuals(metric_comparison, figure_dir / "flexible_generation_residuals.html")
    _html_scatter(metric_comparison, figure_dir / "observed_vs_simulated_flexible_scatter.html")
    _html_state_grid(sensitivity, figure_dir / "state_shares_over_startup_cost_grid.html")
    _html_start_shutdown_grid(sensitivity, figure_dir / "starts_shutdowns_over_startup_cost_grid.html")
    _html_state_heatmap(dispatch, figure_dir / "state_heatmap_representative_week.html")
    _html_capacity_basis(capacity, figure_dir / "capacity_basis_diagnostics.html")


def _html_objective_curve(sensitivity: pd.DataFrame, primary_row: pd.Series, output_path: Path) -> None:
    primary_objective = str(primary_row.get("primary_objective", "rmse"))
    primary_column = _objective_column(primary_objective)
    primary_label = _objective_label(primary_column)
    secondary_column = _secondary_objective_column(primary_column, sensitivity)
    hover_columns = ["RMSE", "MAE", "nrmse", "SSE", "total_abs_MWh", "bias"]

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Scatter(
            x=sensitivity["startup_cost_per_mw"],
            y=sensitivity[primary_column],
            mode="lines+markers",
            name=f"Primary: {primary_label}",
            customdata=sensitivity[hover_columns].to_numpy(),
            hovertemplate=(
                f"startup_cost=%{{x}}<br>{primary_label}=%{{y:.3f}}"
                "<br>RMSE=%{customdata[0]:.1f} MW"
                "<br>MAE=%{customdata[1]:.1f} MW"
                "<br>NRMSE=%{customdata[2]:.4f}"
                "<br>SSE=%{customdata[3]:,.0f}"
                "<br>total_abs_MWh=%{customdata[4]:,.0f}"
                "<br>bias=%{customdata[5]:.1f} MW<extra></extra>"
            ),
        ),
        secondary_y=False,
    )
    if secondary_column is not None:
        fig.add_trace(
            go.Scatter(
                x=sensitivity["startup_cost_per_mw"],
                y=sensitivity[secondary_column],
                mode="lines+markers",
                name=_objective_label(secondary_column),
                hovertemplate=f"startup_cost=%{{x}}<br>{_objective_label(secondary_column)}=%{{y:.4f}}<extra></extra>",
            ),
            secondary_y=True,
        )
    best_sc = float(primary_row["startup_cost_per_mw"])
    fig.add_vline(
        x=best_sc,
        line_dash="dash",
        line_color="black",
        annotation_text=f"best {primary_objective}: {best_sc:g}",
        annotation_position="top",
    )
    fig.update_layout(title=f"Stage 1 objective curve: primary={primary_objective}", hovermode="x unified")
    fig.update_xaxes(title_text="startup_cost_per_mw")
    fig.update_yaxes(title_text=primary_label, rangemode="tozero", secondary_y=False)
    if secondary_column is not None:
        fig.update_yaxes(title_text=_objective_label(secondary_column), rangemode="tozero", secondary_y=True)
    _write_html(fig, output_path)


def _html_flexible_timeseries(
    comparison: pd.DataFrame,
    static_comparison: pd.DataFrame | None,
    output_path: Path,
) -> None:
    data = comparison[["observed_flexible_gas_generation", "simulated_flexible_gas_generation"]].copy()
    data = data.rename(columns={"simulated_flexible_gas_generation": "rolling_horizon_dp_flexible_generation"})
    if static_comparison is not None:
        data["static_merit_order_flexible_generation"] = static_comparison.reindex(comparison.index)[
            "simulated_flexible_gas_generation"
        ]
    fig = _line_figure(data, "Observed vs simulated flexible gas generation")
    _write_html(fig, output_path)


def _html_total_generation(
    comparison: pd.DataFrame,
    static_comparison: pd.DataFrame | None,
    output_path: Path,
) -> None:
    data = comparison[["observed_gas_generation", "simulated_total_gas_generation"]].copy()
    data = data.rename(columns={"simulated_total_gas_generation": "rolling_horizon_dp_total_generation"})
    if static_comparison is not None:
        data["static_merit_order_total_generation"] = static_comparison.reindex(comparison.index)[
            "simulated_total_gas_generation"
        ]
    fig = _line_figure(data, "Actual gas generation vs rolling DP and static merit order")
    _write_html(fig, output_path)


def _html_average_hourly_total_generation(
    comparison: pd.DataFrame,
    static_comparison: pd.DataFrame | None,
    output_path: Path,
) -> None:
    profile = _average_hourly_total_generation_profile(comparison, static_comparison)
    fig = go.Figure()
    for column in profile.columns:
        fig.add_trace(
            go.Scatter(
                x=profile.index,
                y=profile[column],
                mode="lines+markers",
                name=column,
                hovertemplate="hour=%{x}<br>" + column + "=%{y:.1f} MW<extra></extra>",
            )
        )
    fig.update_layout(
        title="Average hourly total gas generation profile",
        xaxis_title="Hour of day",
        yaxis_title="Average generation MW",
        hovermode="x unified",
    )
    fig.update_xaxes(tickmode="linear", tick0=0, dtick=1)
    fig.update_yaxes(rangemode="tozero")
    _write_html(fig, output_path)


def _html_generation_capacity(
    comparison: pd.DataFrame,
    static_comparison: pd.DataFrame | None,
    output_path: Path,
) -> None:
    columns = ["observed_gas_generation", "simulated_total_gas_generation"]
    if "available_gas_capacity" in comparison.columns:
        columns.append("available_gas_capacity")
    if "flexible_available_gas_capacity" in comparison.columns:
        columns.append("flexible_available_gas_capacity")
    data = comparison[columns].copy()
    data = data.rename(
        columns={
            "observed_gas_generation": "actual_gas_generation",
            "simulated_total_gas_generation": "rolling_horizon_dp_total_generation",
            "available_gas_capacity": "available_gas_capacity_used",
            "flexible_available_gas_capacity": "flexible_available_capacity",
        }
    )
    if static_comparison is not None:
        data["static_merit_order_total_generation"] = static_comparison.reindex(comparison.index)[
            "simulated_total_gas_generation"
        ]
    fig = _line_figure(data, "Analysis period: actual gas generation, dispatch, and availability")
    _write_html(fig, output_path)


def _html_residuals(comparison: pd.DataFrame, output_path: Path) -> None:
    residual = (
        comparison["observed_flexible_gas_generation"]
        - comparison["simulated_flexible_gas_generation"]
    ).to_frame("observed_minus_simulated_flexible_MW")
    fig = _line_figure(residual, "Flexible generation residuals", start_y_at_zero=False)
    fig.add_hline(y=0, line_color="black", line_width=1)
    _write_html(fig, output_path)


def _html_scatter(comparison: pd.DataFrame, output_path: Path) -> None:
    observed = comparison["observed_flexible_gas_generation"]
    simulated = comparison["simulated_flexible_gas_generation"]
    residual = observed - simulated
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=observed,
            y=simulated,
            mode="markers",
            name="hour",
            marker={"size": 5, "opacity": 0.45},
            customdata=np.column_stack([comparison.index.astype(str), residual.to_numpy()]),
            hovertemplate=(
                "%{customdata[0]}<br>observed=%{x:.1f} MW"
                "<br>simulated=%{y:.1f} MW"
                "<br>residual=%{customdata[1]:.1f} MW<extra></extra>"
            ),
        )
    )
    limit = float(max(observed.max(), simulated.max()))
    fig.add_trace(
        go.Scatter(
            x=[0, limit],
            y=[0, limit],
            mode="lines",
            name="1:1",
            line={"color": "black", "dash": "dash"},
            hoverinfo="skip",
        )
    )
    fig.update_layout(
        title="Observed vs simulated flexible generation",
        xaxis_title="Observed flexible generation MW",
        yaxis_title="Simulated flexible generation MW",
    )
    fig.update_yaxes(rangemode="tozero")
    _write_html(fig, output_path)


def _html_state_grid(sensitivity: pd.DataFrame, output_path: Path) -> None:
    columns = [column for column in ["OFF_share", "ON_MSO_share", "ON_FULL_share"] if column in sensitivity.columns]
    if not columns:
        return
    fig = _line_figure(sensitivity.set_index("startup_cost_per_mw")[columns], "State shares over startup-cost grid")
    fig.update_xaxes(title_text="startup_cost_per_mw")
    fig.update_yaxes(title_text="Share of class-hours")
    _write_html(fig, output_path)


def _html_start_shutdown_grid(sensitivity: pd.DataFrame, output_path: Path) -> None:
    columns = [column for column in ["total_starts", "total_shutdowns"] if column in sensitivity.columns]
    if not columns:
        return
    fig = _line_figure(sensitivity.set_index("startup_cost_per_mw")[columns], "Starts and shutdowns over startup-cost grid")
    fig.update_xaxes(title_text="startup_cost_per_mw")
    fig.update_yaxes(title_text="Count")
    _write_html(fig, output_path)


def _html_state_heatmap(dispatch: pd.DataFrame, output_path: Path) -> None:
    week_index = dispatch.index.get_level_values("DateTime")
    selected = dispatch.loc[week_index < week_index.min() + pd.Timedelta(days=7)].reset_index()
    if selected.empty:
        return
    order = selected.groupby("class_id")["eta_full"].first().sort_values().index
    matrix = selected.pivot(index="DateTime", columns="class_id", values="state").reindex(columns=order)
    codes = matrix.apply(lambda column: column.map({"OFF": 0, "ON_MSO": 1, "ON_FULL": 2})).astype(float)
    fig = go.Figure(
        data=go.Heatmap(
            z=codes.T,
            x=codes.index,
            y=[str(value) for value in codes.columns],
            zmin=0,
            zmax=2,
            colorscale=[[0.0, "#2f3b52"], [0.5, "#2b8cbe"], [1.0, "#f6c85f"]],
            colorbar={"tickvals": [0, 1, 2], "ticktext": ["OFF", "ON_MSO", "ON_FULL"]},
            hovertemplate="DateTime=%{x}<br>class=%{y}<br>state_code=%{z}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Representative week: dispatch states by efficiency class",
        xaxis_title="Hour",
        yaxis_title="Class ordered by eta_full",
    )
    _write_html(fig, output_path)


def _html_capacity_basis(capacity: pd.DataFrame, output_path: Path) -> None:
    columns = [
        column
        for column in [
            "observed_gas_generation",
            "estimated_must_run_generation",
            "observed_flexible_gas_generation",
            "gas_avail_used_for_dispatch_MW",
            "flexible_available_gas_capacity",
            "gas_capacity_basis_MW",
            "gas_technical_avail_MW",
            "raw_installed_capacity_MW",
        ]
        if column in capacity.columns
    ]
    if not columns:
        return
    fig = _line_figure(capacity[columns], "Stage 1 gas capacity basis and flexible generation inputs")
    _write_html(fig, output_path)


def _line_figure(data: pd.DataFrame, title: str, *, start_y_at_zero: bool = True) -> go.Figure:
    fig = go.Figure()
    for column in data.columns:
        fig.add_trace(
            go.Scatter(
                x=data.index,
                y=data[column],
                mode="lines",
                name=column,
                hovertemplate="%{x}<br>" + column + "=%{y:.1f} MW<extra></extra>",
            )
        )
    fig.update_layout(
        title=title,
        xaxis_title="DateTime",
        yaxis_title="MW",
        hovermode="x unified",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
    )
    fig.update_xaxes(rangeslider={"visible": True})
    if start_y_at_zero:
        fig.update_yaxes(rangemode="tozero")
    return fig


def _average_hourly_total_generation_profile(
    comparison: pd.DataFrame,
    static_comparison: pd.DataFrame | None,
) -> pd.DataFrame:
    data = comparison[["observed_gas_generation", "simulated_total_gas_generation"]].copy()
    data = data.rename(
        columns={
            "observed_gas_generation": "historical_total_generation",
            "simulated_total_gas_generation": "rolling_horizon_dp_total_generation",
        }
    )
    if static_comparison is not None:
        data["static_merit_order_total_generation"] = static_comparison.reindex(comparison.index)[
            "simulated_total_gas_generation"
        ]
    profile = data.groupby(data.index.hour).mean(numeric_only=True)
    return profile.reindex(range(24))


def _write_html(fig: go.Figure, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(output_path, include_plotlyjs="cdn", full_html=True)


def _manageable_timeseries(data: pd.DataFrame) -> pd.DataFrame:
    return data


def _savefig(fig: plt.Figure, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def _write_report(
    *,
    path: Path,
    config: dict[str, Any],
    sensitivity: pd.DataFrame,
    primary_row: pd.Series,
    best_summary: pd.Series,
    static_metrics: pd.DataFrame | None,
    table_dir: Path,
    figure_dir: Path,
    price_mode: str,
    dispatch_rule: str,
    smoke_test: bool,
    case_name: str,
) -> None:
    sample = config["sample"]
    fleet = config["fleet"]
    dispatch = config["dispatch"]
    estimation = config["estimation"]
    gas_availability = config.get("gas_availability", {})
    capacity_adjustment = config.get("capacity_adjustment", {})
    primary_objective = estimation.get("primary_objective", "rmse")
    static_text = "Not computed."
    if static_metrics is not None and not static_metrics.empty:
        row = static_metrics.iloc[0]
        static_text = f"Static merit-order RMSE: {row['RMSE']:.3f} MW; total_abs_MWh: {row['total_abs_MWh']:.3f}."

    lines = [
        "# Stage 1 Calibration Report",
        "",
        f"Case name: `{case_name}`.",
        "",
        f"Run type: {'smoke test' if smoke_test else 'full Stage 1 calibration'}.",
        "",
        "## Purpose",
        "",
        "Stage 1 is the historical ex-post calibration and validation of the rolling 24-hour start-up-cost dispatch rule using observed day-ahead prices.",
        "The empirical exercise validates and calibrates the start-up-cost logic. It does not yet solve price endogeneity. The result is a calibrated rolling-horizon start-up-cost rule, not a fixed historical state path for ParFUM.",
        "",
        "Historical gas-state time series such as online capacity, offline capacity, MSO generation, starts, shutdowns, and headroom are diagnostics of this calibration step. They are not later copied into ParFUM. In a later coupling step, only the calibrated rule and parameter values should be transferred, and states should be recomputed recursively inside the model.",
        "",
        "## Configuration",
        "",
        f"- Sample years: {sample.get('years')}",
        f"- Summer months: {sample.get('summer_months') if sample.get('restrict_to_summer') else 'not restricted'}",
        f"- Price treatment: {price_mode}; observed prices are treated as exogenous in Stage 1.",
        f"- ParFUM coupling enabled: {config.get('parfum_coupling', {}).get('enabled', False)}",
        f"- Must-run method: {config.get('must_run', {}).get('preferred_method')}",
        f"- Gas capacity basis: {gas_availability.get('capacity_basis')}",
        f"- Capacity adjustment: enabled={capacity_adjustment.get('enabled')}, method={capacity_adjustment.get('method')}",
        f"- Synthetic classes: {fleet.get('n_classes')}",
        f"- eta_full grid: {fleet.get('eta_min')} to {fleet.get('eta_max')}",
        f"- eta_mso: eta_full - {fleet.get('delta_eta_mso')}",
        f"- mso_frac: {fleet.get('mso_frac')}",
        f"- Dispatch rule: {dispatch_rule}",
        f"- Forecast horizon hours: {dispatch.get('forecast_horizon_hours')}",
        f"- Discount factor: {dispatch.get('discount_factor')}",
        f"- Initial online state: {dispatch.get('initial_online_state')}",
        f"- Startup-cost grid: {estimation.get('startup_cost_grid', [estimation.get('startup_cost_grid_min'), estimation.get('startup_cost_grid_max'), estimation.get('startup_cost_grid_step')])}",
        f"- Primary objective: {primary_objective}",
        "",
        "The baseline best estimate is selected by RMSE of flexible gas generation." if str(primary_objective).lower() == "rmse" else f"The baseline best estimate is selected by {primary_objective}.",
        "",
        "## Rolling-Horizon DP",
        "",
        "The Stage 1 main rule is a receding-horizon DP. For each class and actual hour, the model solves an H-hour dynamic program, implements only the first action, updates the online state, and moves to the next hour. Start-up costs are charged only for OFF-to-online transitions. Terminal value is zero in the current implementation.",
        "",
        "## Best Startup Cost",
        "",
        f"- Best startup_cost_per_mw by primary objective: {float(primary_row['startup_cost_per_mw']):.6g}",
        f"- Primary objective value: {float(primary_row[_objective_column(primary_objective)]):.6g}",
        "",
        "## Fit Metrics At Best Startup Cost",
        "",
        f"- Mean observed flexible generation: {best_summary['mean_observed_flexible_generation_MW']:.3f} MW",
        f"- Mean simulated flexible generation: {best_summary['mean_simulated_flexible_generation_MW']:.3f} MW",
        f"- RMSE: {best_summary['RMSE']:.3f} MW",
        f"- NRMSE: {best_summary['nrmse']:.6f}",
        f"- MAE: {best_summary['MAE']:.3f} MW",
        f"- Bias: {best_summary['bias']:.3f} MW",
        f"- under_MWh: {best_summary['under_MWh']:.3f}",
        f"- over_MWh: {best_summary['over_MWh']:.3f}",
        f"- total_abs_MWh: {best_summary['total_abs_MWh']:.3f}",
        "",
        "`under_MWh` is observed flexible generation above simulated flexible generation. `over_MWh` is simulated flexible generation above observed flexible generation.",
        "",
        "## State Diagnostics",
        "",
        f"- Total starts: {int(best_summary['total_starts'])}",
        f"- Total shutdowns: {int(best_summary['total_shutdowns'])}",
        f"- OFF share: {best_summary['OFF_share']:.6f}",
        f"- ON_MSO share: {best_summary['ON_MSO_share']:.6f}",
        f"- ON_FULL share: {best_summary['ON_FULL_share']:.6f}",
        f"- Average online capacity: {best_summary.get('average_online_capacity_MW', np.nan):.3f} MW",
        f"- Average offline capacity: {best_summary.get('average_offline_capacity_MW', np.nan):.3f} MW",
        f"- Average MSO generation: {best_summary.get('average_MSO_generation_MW', np.nan):.3f} MW",
        f"- Average full-load generation: {best_summary.get('average_full_load_generation_MW', np.nan):.3f} MW",
        "",
        "## Static Benchmark",
        "",
        static_text,
        "",
        "## Outputs",
        "",
        f"- Tables: `{table_dir}`",
        f"- Figures: `{figure_dir}`",
        f"- Interactive HTML figures: `{figure_dir}`",
        f"- Sensitivity rows: {len(sensitivity)}",
        "",
        "## Caveats",
        "",
        "- Stage 1 uses observed realized prices as forecast proxies. Prices are exogenous here.",
        "- This is not a price-endogenous ParFUM coupling and not a fixed-point iteration.",
        "- Gas capacity used for dispatch is the configured market-eligible capacity basis after the Startup_costs capacity adjustment, not raw installed capacity directly.",
        "- The final incomplete rolling-horizon hours are excluded from calibration metrics when configured, but remain available in dispatch diagnostics.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _objective_column(primary_objective: str) -> str:
    mapping = {
        "rmse": "RMSE",
        "sse": "SSE",
        "mae": "MAE",
        "nrmse": "nrmse",
        "total_abs_mwh": "total_abs_MWh",
    }
    return mapping[str(primary_objective).strip().lower()]


def _objective_label(column: str) -> str:
    labels = {
        "RMSE": "RMSE MW",
        "SSE": "SSE MW^2",
        "MAE": "MAE MW",
        "nrmse": "NRMSE",
        "total_abs_MWh": "total_abs_MWh",
    }
    return labels.get(column, column)


def _secondary_objective_column(primary_column: str, sensitivity: pd.DataFrame) -> str | None:
    if primary_column != "RMSE" and "RMSE" in sensitivity:
        return "RMSE"
    if primary_column != "nrmse" and "nrmse" in sensitivity:
        return "nrmse"
    return None
