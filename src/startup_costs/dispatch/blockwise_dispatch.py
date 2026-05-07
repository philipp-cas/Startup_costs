"""Blockwise Bellman-inspired exogenous-price dispatch."""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from startup_costs.dispatch.contribution_margins import compute_action_prices, compute_mc_full, compute_mc_mso
from startup_costs.fundamental.price_modes import validate_price_endogeneity_mode
from startup_costs.utils.time import infer_step_hours

LOGGER = logging.getLogger(__name__)

OFF = "OFF"
ON_MSO = "ON_MSO"
ON_FULL = "ON_FULL"


def run_blockwise_dispatch(
    price: pd.Series,
    fuel_cost: pd.Series,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    startup_cost_per_mw: float,
    mso_frac: float = 0.30,
    price_endogeneity_mode: str = "baseline",
    rho: pd.Series | None = None,
    use_own_quantity_impact: bool = True,
    price_floor: float | None = None,
    price_cap: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run the transparent blockwise dispatch approximation.

    The rule keeps a class online at MSO during a low-price block if the
    cumulative MSO loss is smaller than the avoided future start-up cost. This
    is an ex-post, Bellman-inspired approximation: remaining online preserves
    the online state when doing so is cheaper than shutting down and starting
    again after the low-price spell.
    """
    price_mode = validate_price_endogeneity_mode(price_endogeneity_mode)
    if price_mode == "fixed_point":
        raise NotImplementedError("fixed_point dispatch must be run through the future ParFUM iteration workflow.")
    _validate_dispatch_inputs(price, fuel_cost, class_capacity, efficiency_classes, startup_cost_per_mw, mso_frac)
    index = price.index.intersection(fuel_cost.index).sort_values()
    if price.reindex(index).isna().any():
        raise ValueError("Price contains missing values in the dispatch sample.")
    dt_h = infer_step_hours(index)
    capacity_wide = class_capacity["class_capacity_mw"].unstack("class_id").reindex(index).fillna(0)

    dispatch_frames = []
    block_rows = []

    for _, class_row in efficiency_classes.sort_values("class_order").iterrows():
        class_id = class_row["class_id"]
        eta_full = float(class_row["eta_full"])
        eta_mso = float(class_row["eta_mso"])
        capacity = capacity_wide[class_id].clip(lower=0)
        mc_full = compute_mc_full(fuel_cost.reindex(index), eta_full)
        mc_mso = compute_mc_mso(fuel_cost.reindex(index), eta_mso)
        mso_mw = capacity * mso_frac
        action_prices = compute_action_prices(
            base_price=price.reindex(index),
            rho=rho,
            class_capacity=capacity,
            mso_capacity=mso_mw,
            mode=price_mode,
            use_own_quantity_impact=use_own_quantity_impact,
            price_floor=price_floor,
            price_cap=price_cap,
        )

        state = pd.Series(OFF, index=index, dtype="object")
        power_mw = pd.Series(0.0, index=index)
        full_profitable = (action_prices["price_full"] >= mc_full) & (capacity > 0)
        state.loc[full_profitable] = ON_FULL
        power_mw.loc[full_profitable] = capacity.loc[full_profitable]

        low_profit = (~full_profitable) & (capacity > 0) & price.reindex(index).notna() & mc_full.notna()
        for block_id, block_index in enumerate(_contiguous_true_blocks(low_profit), start=1):
            loss_per_mwh = (mc_mso.loc[block_index] - action_prices.loc[block_index, "price_mso"]).clip(lower=0)
            loss_integral = float((loss_per_mwh * mso_mw.loc[block_index] * dt_h).sum())
            startup_total = float(startup_cost_per_mw * capacity.loc[block_index[0]])
            keep_online = loss_integral < startup_total

            if keep_online:
                state.loc[block_index] = ON_MSO
                power_mw.loc[block_index] = mso_mw.loc[block_index]

            block_rows.append(
                {
                    "class_id": class_id,
                    "eta_full": eta_full,
                    "eta_mso": eta_mso,
                    "block_id": block_id,
                    "block_start": block_index[0],
                    "block_end": block_index[-1],
                    "block_hours": len(block_index) * dt_h,
                    "startup_cost_per_mw": startup_cost_per_mw,
                    "class_capacity_at_block_start": float(capacity.loc[block_index[0]]),
                    "startup_total_eur": startup_total,
                    "loss_mso_eur": loss_integral,
                    "loss_integral_eur": loss_integral,
                    "decision": ON_MSO if keep_online else OFF,
                    "price_mode": price_mode,
                    "rho_mean": float(action_prices.loc[block_index, "rho_t"].mean()),
                    "use_own_quantity_impact": use_own_quantity_impact,
                }
            )

        dispatch_frames.append(
            pd.DataFrame(
                {
                    "DateTime": index,
                    "class_id": class_id,
                    "eta_full": eta_full,
                    "eta_mso": eta_mso,
                    "state": state.to_numpy(),
                    "power_mw": power_mw.to_numpy(),
                    "simulated_power_MW": power_mw.to_numpy(),
                    "capacity_mw": capacity.to_numpy(),
                    "class_capacity": capacity.to_numpy(),
                    "mso_capacity_mw": mso_mw.to_numpy(),
                    "mso_capacity": mso_mw.to_numpy(),
                    "price": price.reindex(index).to_numpy(),
                    "base_price": price.reindex(index).to_numpy(),
                    "price_full_used": action_prices["price_full"].to_numpy(),
                    "price_mso_used": action_prices["price_mso"].to_numpy(),
                    "rho_t": action_prices["rho_t"].to_numpy(),
                    "price_mode": price_mode,
                    "use_own_quantity_impact": use_own_quantity_impact,
                    "fuel_cost": fuel_cost.reindex(index).to_numpy(),
                    "mc_full": mc_full.to_numpy(),
                    "mc_mso": mc_mso.to_numpy(),
                }
            )
        )

    dispatch = pd.concat(dispatch_frames, ignore_index=True)
    dispatch["DateTime"] = pd.to_datetime(dispatch["DateTime"])
    dispatch = dispatch.set_index(["DateTime", "class_id"]).sort_index()
    block_economics = pd.DataFrame(block_rows)
    return dispatch, block_economics


def _contiguous_true_blocks(mask: pd.Series) -> list[pd.DatetimeIndex]:
    """Return contiguous true blocks from a boolean DatetimeIndex series."""
    blocks: list[pd.DatetimeIndex] = []
    current: list[pd.Timestamp] = []
    previous_time: pd.Timestamp | None = None
    expected_step = mask.index.to_series().diff().mode()
    step = expected_step.iloc[0] if not expected_step.empty else None

    for timestamp, value in mask.items():
        if bool(value):
            if current and step is not None and previous_time is not None and timestamp - previous_time != step:
                blocks.append(pd.DatetimeIndex(current))
                current = []
            current.append(timestamp)
        elif current:
            blocks.append(pd.DatetimeIndex(current))
            current = []
        previous_time = timestamp

    if current:
        blocks.append(pd.DatetimeIndex(current))
    return blocks


def _validate_dispatch_inputs(
    price: pd.Series,
    fuel_cost: pd.Series,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    startup_cost_per_mw: float,
    mso_frac: float,
) -> None:
    if not isinstance(price.index, pd.DatetimeIndex):
        raise TypeError("price must have a DatetimeIndex.")
    if not isinstance(fuel_cost.index, pd.DatetimeIndex):
        raise TypeError("fuel_cost must have a DatetimeIndex.")
    if not isinstance(class_capacity.index, pd.MultiIndex):
        raise TypeError("class_capacity must be indexed by DateTime and class_id.")
    if "class_capacity_mw" not in class_capacity.columns:
        raise KeyError("class_capacity must contain 'class_capacity_mw'.")
    required = {"class_id", "class_order", "eta_full", "eta_mso"}
    missing = required.difference(efficiency_classes.columns)
    if missing:
        raise KeyError(f"efficiency_classes missing required columns: {sorted(missing)}")
    if startup_cost_per_mw < 0:
        raise ValueError("startup_cost_per_mw must be non-negative.")
    if not 0 <= mso_frac <= 1:
        raise ValueError("mso_frac must be between 0 and 1.")
    if np.any(efficiency_classes["eta_mso"] <= 0):
        raise ValueError("eta_mso must be positive for all classes.")
