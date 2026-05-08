"""Dispatch diagnostic plots."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def plot_observed_vs_simulated(
    observed: pd.Series,
    simulated: pd.Series,
    output_path: str | Path,
    title: str = "Observed vs simulated gas generation",
) -> None:
    """Plot observed and simulated generation time series."""
    aligned = pd.concat({"observed": observed, "simulated": simulated}, axis=1)
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 4))
    aligned.plot(ax=ax, linewidth=1)
    ax.set_title(title)
    ax.set_ylabel("MW")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_state_heatmap(dispatch: pd.DataFrame, output_path: str | Path) -> None:
    """Plot class states as a simple heatmap-like image."""
    state_codes = {"OFF": 0, "ON_MSO": 1, "ON_FULL": 2}
    matrix = dispatch["state"].map(state_codes).unstack("class_id").sort_index()
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.imshow(matrix.T, aspect="auto", interpolation="nearest", cmap="viridis")
    ax.set_title("Dispatch states")
    ax.set_ylabel("Class")
    ax.set_xlabel("Time")
    ax.set_yticks(range(len(matrix.columns)))
    ax.set_yticklabels(matrix.columns)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_hours_share(dispatch: pd.DataFrame, output_path: str | Path) -> None:
    """Plot shares of hours by dispatch state."""
    counts = dispatch.reset_index().groupby(["class_id", "state"]).size()
    shares = (counts / counts.groupby(level=0).transform("sum"))
    shares = shares.rename("share").reset_index()
    pivot = shares.pivot(index="class_id", columns="state", values="share").fillna(0)
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4))
    pivot.plot(kind="bar", stacked=True, ax=ax)
    ax.set_ylabel("Share of hours")
    ax.set_title("Dispatch state shares")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_price_thresholds(
    price: pd.Series,
    thresholds: pd.DataFrame,
    output_path: str | Path,
    title: str = "Price and marginal-cost thresholds",
) -> None:
    """Plot observed price against selected threshold series."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 4))
    price.rename("price").plot(ax=ax, linewidth=1.2)
    thresholds.plot(ax=ax, linewidth=0.9, alpha=0.8)
    ax.set_title(title)
    ax.set_ylabel("EUR/MWh")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
