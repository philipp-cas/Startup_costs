"""Marginal costs and contribution margins."""

from __future__ import annotations

import pandas as pd

from startup_costs.fundamental.price_feedback import apply_local_price_impact
from startup_costs.fundamental.price_modes import validate_price_endogeneity_mode


def compute_mc_full(fuel_cost: pd.Series, eta_full: float) -> pd.Series:
    """Compute full-load marginal cost in EUR/MWh."""
    if eta_full <= 0:
        raise ValueError("eta_full must be positive.")
    fuel = _validate_fuel_cost(fuel_cost)
    return (fuel / eta_full).rename("mc_full")


def compute_mc_mso(fuel_cost: pd.Series, eta_mso: float) -> pd.Series:
    """Compute minimum-stable-operation marginal cost in EUR/MWh."""
    if eta_mso <= 0:
        raise ValueError("eta_mso must be positive.")
    fuel = _validate_fuel_cost(fuel_cost)
    return (fuel / eta_mso).rename("mc_mso")


def compute_threshold_prices(fuel_cost: pd.Series, eta_full: float, eta_mso: float) -> pd.DataFrame:
    """Compute full-load and MSO price thresholds."""
    return pd.DataFrame(
        {
            "threshold_full": compute_mc_full(fuel_cost, eta_full),
            "threshold_mso": compute_mc_mso(fuel_cost, eta_mso),
        }
    )


def compute_cm_full(price: pd.Series, mc_full: pd.Series, capacity: pd.Series) -> pd.Series:
    """Compute full-load contribution margin in EUR per hour for a 1h step."""
    return ((price - mc_full) * capacity).rename("cm_full")


def compute_cm_mso(price: pd.Series, mc_mso: pd.Series, mso_capacity: pd.Series) -> pd.Series:
    """Compute MSO contribution margin in EUR per hour for a 1h step."""
    return ((price - mc_mso) * mso_capacity).rename("cm_mso")


def compute_action_prices(
    base_price: pd.Series,
    rho: pd.Series | None,
    class_capacity: pd.Series,
    mso_capacity: pd.Series,
    mode: str = "baseline",
    use_own_quantity_impact: bool = True,
    price_floor: float | None = None,
    price_cap: float | None = None,
) -> pd.DataFrame:
    """Compute action-specific prices for OFF, MSO, and full-load decisions.

    In baseline mode all actions use the observed/base price. In local
    price-impact mode, each class internalizes that its own output lowers the
    market price: p_i,t(a) = p_base_t - rho_t * q_i,t(a).
    """
    normalized = validate_price_endogeneity_mode(mode)
    if normalized == "fixed_point":
        raise NotImplementedError("fixed_point prices must be supplied by the future ParFUM iteration.")

    base = pd.to_numeric(base_price, errors="coerce")
    if base.isna().any():
        raise ValueError("base_price contains missing values.")

    if normalized == "baseline" or not use_own_quantity_impact:
        return pd.DataFrame(
            {
                "price_off": base,
                "price_mso": base,
                "price_full": base,
                "rho_t": 0.0 if rho is None else rho.reindex(base.index).fillna(0),
            },
            index=base.index,
        )

    if rho is None:
        raise ValueError("rho must be provided for local_price_impact mode.")
    rho_aligned = pd.to_numeric(rho.reindex(base.index), errors="coerce")
    if rho_aligned.isna().any():
        raise ValueError("rho contains missing values after alignment.")
    if (rho_aligned < 0).any():
        raise ValueError("rho_t must be non-negative.")

    price_mso = apply_local_price_impact(base, rho_aligned, mso_capacity.reindex(base.index), price_floor, price_cap)
    price_full = apply_local_price_impact(base, rho_aligned, class_capacity.reindex(base.index), price_floor, price_cap)
    return pd.DataFrame(
        {
            "price_off": base,
            "price_mso": price_mso,
            "price_full": price_full,
            "rho_t": rho_aligned,
        },
        index=base.index,
    )


def _validate_fuel_cost(fuel_cost: pd.Series) -> pd.Series:
    """Validate that fuel-cost inputs are present and strictly positive."""
    fuel = pd.to_numeric(fuel_cost, errors="coerce")
    if fuel.isna().any():
        raise ValueError(f"Fuel cost contains {int(fuel.isna().sum())} missing values.")
    if (fuel <= 0).any():
        raise ValueError(f"Fuel cost contains {int((fuel <= 0).sum())} non-positive values.")
    return fuel
