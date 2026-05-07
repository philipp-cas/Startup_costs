"""General diagnostic plots."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def plot_missing_values(missing_table: pd.DataFrame, output_path: str | Path) -> None:
    """Plot missing values by column."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4))
    missing_table["missing_values"].plot(kind="bar", ax=ax)
    ax.set_ylabel("Missing values")
    ax.set_title("Missing values by column")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_rho_series(rho: pd.Series, output_path: str | Path) -> None:
    """Plot rho_t over time."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 3.5))
    rho.plot(ax=ax, linewidth=1)
    ax.set_ylabel("EUR/MWh per MW")
    ax.set_title("Local gas price-impact coefficient rho_t")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_rho_distribution(rho: pd.Series, output_path: str | Path) -> None:
    """Plot the distribution of rho_t."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(6, 4))
    rho.dropna().plot(kind="hist", bins=30, ax=ax)
    ax.set_xlabel("EUR/MWh per MW")
    ax.set_title("Distribution of rho_t")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_action_prices_for_class(dispatch: pd.DataFrame, class_id: str, output_path: str | Path) -> None:
    """Plot base, MSO, and full-load prices for one selected class."""
    reset = dispatch.reset_index()
    selected = reset[reset["class_id"] == class_id].set_index("DateTime")
    required = ["base_price", "price_mso_used", "price_full_used"]
    missing = [column for column in required if column not in selected]
    if missing:
        raise KeyError(f"dispatch missing action-price columns: {missing}")
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 3.5))
    selected[required].plot(ax=ax, linewidth=1)
    ax.set_ylabel("EUR/MWh")
    ax.set_title(f"Base and action-specific prices: {class_id}")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_gas_capacity_availability_generation(
    df: pd.DataFrame,
    output_path: str | Path,
    title: str = "Gas capacity, availability, and historical generation",
    resample_freq: str | None = "d",
) -> None:
    """Plot installed capacity, gas availability, and historical gas generation.

    The plot is meant as a capacity sanity check. It separates installed gas
    capacity, outage-based technical availability, the market-eligible capacity
    used inside this project, and historical gas generation. This makes visible
    whether the dispatch model is being offered more flexible gas capacity than
    historically appears to participate in the market.
    """
    required = ["gas_act", "gas_installed_capacity", "gas_technical_avail", "gas_avail"]
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise KeyError(f"capacity diagnostic plot missing required columns: {missing}")
    if not isinstance(df.index, pd.DatetimeIndex):
        raise TypeError("df must have a DatetimeIndex.")

    plot_data = df.copy()
    if resample_freq is not None:
        aggregations = {
            "gas_act": "mean",
            "gas_installed_capacity": "mean",
            "gas_technical_avail": "mean",
            "gas_avail": "mean",
        }
        optional = [
            "gas_capacity_basis_mw",
            "gas_outage_saved_available_capacity",
            "gas_outage_registered_available_capacity",
            "gas_market_capacity_cap_mw",
            "estimated_must_run_generation",
            "flexible_available_gas_capacity",
            "gas_availability_factor",
        ]
        for column in optional:
            if column in plot_data.columns:
                aggregations[column] = "mean"
        plot_data = plot_data.resample(resample_freq).agg(aggregations)

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 1, figsize=(12, 7), sharex=True, gridspec_kw={"height_ratios": [3, 1]})

    ax = axes[0]
    ax.plot(plot_data.index, plot_data["gas_installed_capacity"], label="installed capacity", linewidth=1.2)
    ax.plot(plot_data.index, plot_data["gas_technical_avail"], label="technical availability", linewidth=1.2)
    if "gas_outage_saved_available_capacity" in plot_data:
        ax.plot(plot_data.index, plot_data["gas_outage_saved_available_capacity"], label="saved outage availability", linewidth=1.0)
    if "gas_outage_registered_available_capacity" in plot_data:
        ax.plot(plot_data.index, plot_data["gas_outage_registered_available_capacity"], label="registered outage availability", linewidth=1.0)
    if "gas_capacity_basis_mw" in plot_data:
        ax.plot(plot_data.index, plot_data["gas_capacity_basis_mw"], label="configured capacity basis", linewidth=1.4)
    if "gas_market_capacity_cap_mw" in plot_data:
        ax.plot(plot_data.index, plot_data["gas_market_capacity_cap_mw"], label="market capacity cap", linewidth=1.2)
    ax.plot(plot_data.index, plot_data["gas_avail"], label="model gas_avail", linewidth=1.4)
    ax.plot(plot_data.index, plot_data["gas_act"], label="historical gas generation", linewidth=1.2)
    if "estimated_must_run_generation" in plot_data:
        ax.plot(plot_data.index, plot_data["estimated_must_run_generation"], label="estimated must-run", linewidth=1.0)
    if "flexible_available_gas_capacity" in plot_data:
        ax.plot(plot_data.index, plot_data["flexible_available_gas_capacity"], label="flexible available capacity", linewidth=1.0)
    ax.set_ylabel("MW")
    ax.set_title(title)
    ax.grid(True, alpha=0.25)
    ax.legend(loc="upper left", ncol=2, fontsize=8)

    ratio_ax = axes[1]
    if "gas_availability_factor" in plot_data:
        ratio_ax.plot(plot_data.index, plot_data["gas_availability_factor"], label="availability factor", linewidth=1.0)
    ratio_ax.plot(
        plot_data.index,
        (plot_data["gas_act"] / plot_data["gas_avail"].replace(0, pd.NA)).astype(float),
        label="generation / model gas_avail",
        linewidth=1.0,
    )
    ratio_ax.plot(
        plot_data.index,
        (plot_data["gas_act"] / plot_data["gas_technical_avail"].replace(0, pd.NA)).astype(float),
        label="generation / technical availability",
        linewidth=1.0,
    )
    ratio_ax.set_ylabel("ratio")
    ratio_ax.set_ylim(bottom=0)
    ratio_ax.grid(True, alpha=0.25)
    ratio_ax.legend(loc="upper left", ncol=3, fontsize=8)

    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
