"""Mismatch and sensitivity plots."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def plot_mismatch_sensitivity(sensitivity: pd.DataFrame, output_path: str | Path) -> None:
    """Plot mismatch metrics against start-up cost."""
    required = {"startup_cost_per_mw", "RMSE", "MAE", "total_abs_MWh"}
    missing = required.difference(sensitivity.columns)
    if missing:
        raise KeyError(f"sensitivity missing required columns: {sorted(missing)}")
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax1 = plt.subplots(figsize=(9, 4.5))
    ax1.plot(sensitivity["startup_cost_per_mw"], sensitivity["RMSE"], marker="o", label="RMSE")
    ax1.plot(sensitivity["startup_cost_per_mw"], sensitivity["MAE"], marker="s", label="MAE")
    ax1.set_xlabel("Start-up cost EUR/MW")
    ax1.set_ylabel("MW")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc="upper left")
    ax2 = ax1.twinx()
    ax2.plot(
        sensitivity["startup_cost_per_mw"],
        sensitivity["total_abs_MWh"],
        color="tab:red",
        marker="^",
        label="total_abs_MWh",
    )
    ax2.set_ylabel("Total absolute mismatch MWh")
    ax2.legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
