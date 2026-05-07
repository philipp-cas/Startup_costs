"""Reduced-form price feedback helpers and ParFUM perturbation placeholders.

For local price-impact experiments, rho_t is interpreted as:

    rho_t = - d p_t / d Q_t^{gas}

where a positive rho means additional gas generation lowers the market price.
The future ParFUM finite-difference estimate is:

    rho_t ~= - (P_t(Q_t + Delta Q) - P_t(Q_t)) / Delta Q

This is a local approximation. It is not the full endogenous-price equilibrium.
"""

from __future__ import annotations

from collections.abc import Callable
import logging
from pathlib import Path

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)


def reduced_form_price_feedback(p0: pd.Series, gas_generation: pd.Series, rho: float) -> pd.Series:
    """Compute a simple placeholder price response p_sim = p0 - rho * gas_generation."""
    aligned = pd.concat({"p0": p0, "gas_generation": gas_generation}, axis=1)
    return (aligned["p0"] - rho * aligned["gas_generation"]).rename("p_sim")


def numerical_price_impact(
    price_model_function: Callable[[pd.Series], pd.Series],
    gas_generation: pd.Series,
    delta: float = 1.0,
) -> pd.Series:
    """Approximate d price / d gas_generation numerically."""
    if delta <= 0:
        raise ValueError("delta must be positive.")
    baseline = price_model_function(gas_generation)
    perturbed = price_model_function(gas_generation + delta)
    return ((perturbed - baseline) / delta).rename("numerical_price_impact")


def load_rho_series(path: str | Path, target_index: pd.DatetimeIndex) -> pd.Series:
    """Load a time-varying non-negative rho_t series from CSV and align it."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"rho_file not found: {file_path}")
    df = pd.read_csv(file_path, parse_dates=["DateTime"])
    if "rho" not in df.columns:
        raise KeyError(f"rho_file must contain columns DateTime and rho: {file_path}")
    rho = pd.to_numeric(df.set_index("DateTime")["rho"], errors="coerce").sort_index()
    aligned = rho.reindex(target_index)
    if aligned.isna().any():
        raise ValueError(f"rho series has {int(aligned.isna().sum())} missing values after alignment.")
    if (aligned < 0).any():
        raise ValueError("rho_t must be non-negative.")
    return aligned.rename("rho_t")


def build_rho_series(index: pd.DatetimeIndex, config: dict) -> pd.Series:
    """Build rho_t for the selected local price-impact configuration."""
    methodology = config.get("methodology", {})
    local = methodology.get("local_price_impact", {})
    mode = str(local.get("mode", "constant")).strip().lower()

    if mode == "constant":
        rho_constant = float(local.get("rho_constant", 0.0))
        if rho_constant < 0:
            raise ValueError("methodology.local_price_impact.rho_constant must be non-negative.")
        return pd.Series(rho_constant, index=index, name="rho_t")

    if mode == "time_varying_from_file":
        rho_file = local.get("rho_file")
        if not rho_file:
            raise ValueError("rho_file must be configured for local_price_impact.mode='time_varying_from_file'.")
        return load_rho_series(rho_file, index)

    if mode == "parfum_perturbation":
        return estimate_rho_with_parfum(
            index=index,
            perturbation_mw=float(local.get("perturbation_mw", 500.0)),
            config=config,
        )

    raise ValueError(
        f"Unsupported local_price_impact.mode '{mode}'. "
        "Expected constant, time_varying_from_file, or parfum_perturbation."
    )


def apply_local_price_impact(
    base_price: pd.Series,
    rho: pd.Series,
    quantity: pd.Series,
    price_floor: float | None = None,
    price_cap: float | None = None,
) -> pd.Series:
    """Apply adjusted_price = base_price - rho * quantity with optional bounds."""
    aligned = pd.concat({"base_price": base_price, "rho": rho, "quantity": quantity}, axis=1)
    if (aligned["rho"] < 0).any():
        raise ValueError("rho_t must be non-negative.")
    adjusted = aligned["base_price"] - aligned["rho"] * aligned["quantity"]
    if price_floor is not None:
        adjusted = adjusted.clip(lower=float(price_floor))
    if price_cap is not None:
        adjusted = adjusted.clip(upper=float(price_cap))
    if not np.isfinite(adjusted.to_numpy(dtype=float)).all():
        raise ValueError("Adjusted prices contain non-finite values.")
    if adjusted.isna().any():
        raise ValueError("Adjusted prices contain missing values.")
    price_gap = (adjusted - aligned["base_price"]).abs()
    if price_gap.max() > 100:
        LOGGER.warning("Adjusted prices differ from base prices by up to %.2f EUR/MWh.", float(price_gap.max()))
    return adjusted.rename("adjusted_price")


def estimate_rho_with_parfum(*args, **kwargs) -> pd.Series:
    """Placeholder for perturbation-based rho_t estimation with ParFUM."""
    raise NotImplementedError(
        "ParFUM perturbation-based rho_t estimation is not implemented yet. "
        "Future implementation should run ParFUM once with baseline gas generation, "
        "again with gas generation increased by perturbation_mw, and compute "
        "rho_t = -(P_perturbed - P_baseline) / perturbation_mw."
    )
