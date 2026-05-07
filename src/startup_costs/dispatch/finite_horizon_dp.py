"""Ex-post finite-horizon dynamic-programming benchmark for gas classes."""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from startup_costs.dispatch.blockwise_dispatch import OFF, ON_FULL, ON_MSO
from startup_costs.dispatch.contribution_margins import compute_action_prices, compute_mc_full, compute_mc_mso
from startup_costs.fundamental.price_modes import validate_price_endogeneity_mode
from startup_costs.utils.time import infer_step_hours

LOGGER = logging.getLogger(__name__)


def validate_dispatch_rule(rule: str | None) -> str:
    """Validate the configured dispatch rule name."""
    normalized = (rule or "rolling_horizon_dp").strip().lower()
    allowed = {
        "rolling_horizon_dp",
        "rolling_startup_heuristic",
        "finite_horizon_dp",
        "blockwise_heuristic",
        "static_merit_order",
    }
    if normalized not in allowed:
        raise ValueError(f"Unsupported dispatch.rule '{rule}'. Supported options are {sorted(allowed)}.")
    return normalized


def run_finite_horizon_dp_dispatch(
    price: pd.Series,
    fuel_cost: pd.Series,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    startup_cost_per_mw: float,
    mso_frac: float = 0.30,
    initial_online_state: int = 0,
    price_endogeneity_mode: str = "baseline",
    rho: pd.Series | None = None,
    use_own_quantity_impact: bool = True,
    price_floor: float | None = None,
    price_cap: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Solve and simulate an ex-post finite-horizon DP for each gas class.

    The state is whether the class was online in the previous period. Start-up
    costs are paid only when the previous state is offline and the current
    action is `ON_MSO` or `ON_FULL`.

    This benchmark uses the realized future price path over the sample and
    therefore assumes perfect foresight. It is useful for validating the Bellman
    logic, but it is not the preferred operational rule for later coupling to a
    fundamental model. A positive current full-load margin is not sufficient for
    starting because the DP compares staying offline with becoming online after
    paying start-up costs and collecting future realized margins.
    """
    price_mode = validate_price_endogeneity_mode(price_endogeneity_mode)
    if price_mode == "fixed_point":
        raise NotImplementedError("fixed_point dispatch must be run through the future ParFUM iteration workflow.")
    _validate_common_inputs(price, fuel_cost, class_capacity, efficiency_classes, startup_cost_per_mw, mso_frac)
    if initial_online_state not in {0, 1}:
        raise ValueError("initial_online_state must be 0 or 1.")

    index = price.index.intersection(fuel_cost.index).sort_values()
    if len(index) == 0:
        raise ValueError("Dispatch sample is empty after aligning price and fuel cost.")
    price = price.reindex(index)
    fuel_cost = fuel_cost.reindex(index)
    if price.isna().any():
        raise ValueError("Price contains missing values in the dispatch sample.")
    dt_h = infer_step_hours(index)
    capacity_wide = class_capacity["class_capacity_mw"].unstack("class_id").reindex(index).fillna(0)

    dispatch_frames: list[pd.DataFrame] = []
    value_rows: list[dict[str, object]] = []

    for _, class_row in efficiency_classes.sort_values("class_order").iterrows():
        class_id = class_row["class_id"]
        eta_full = float(class_row["eta_full"])
        eta_mso = float(class_row["eta_mso"])
        capacity = capacity_wide[class_id].clip(lower=0)
        mso_mw = capacity * mso_frac
        mc_full = compute_mc_full(fuel_cost, eta_full)
        mc_mso = compute_mc_mso(fuel_cost, eta_mso)
        action_prices = compute_action_prices(
            base_price=price,
            rho=rho,
            class_capacity=capacity,
            mso_capacity=mso_mw,
            mode=price_mode,
            use_own_quantity_impact=use_own_quantity_impact,
            price_floor=price_floor,
            price_cap=price_cap,
        )

        pi_off = np.zeros(len(index), dtype=float)
        pi_mso = ((action_prices["price_mso"] - mc_mso) * mso_mw * dt_h).to_numpy(dtype=float)
        pi_full = ((action_prices["price_full"] - mc_full) * capacity * dt_h).to_numpy(dtype=float)
        startup_cost = (startup_cost_per_mw * capacity).to_numpy(dtype=float)

        solved = _solve_class_dp(pi_off, pi_mso, pi_full, startup_cost)
        path = _simulate_class_path(
            index=index,
            initial_online_state=initial_online_state,
            actions_from_off=solved["actions_from_off"],
            actions_from_on=solved["actions_from_on"],
            capacity=capacity,
            mso_mw=mso_mw,
        )

        static_action = _static_merit_order_actions(pi_off, pi_mso, pi_full, capacity.to_numpy(dtype=float))
        path["static_merit_order_action"] = static_action
        path["differs_from_static_merit_order"] = path["state"].to_numpy() != static_action
        path["value_if_prev_off"] = solved["value_if_prev_off"][:-1]
        path["value_if_prev_online"] = solved["value_if_prev_online"][:-1]
        path["optimal_action_if_prev_off"] = solved["actions_from_off"]
        path["optimal_action_if_prev_online"] = solved["actions_from_on"]
        path["pi_off_eur"] = pi_off
        path["pi_mso_eur"] = pi_mso
        path["pi_full_eur"] = pi_full
        path["startup_cost_eur"] = startup_cost
        path["startup_cost_eur_incurred"] = np.where(path["startup"].to_numpy(dtype=bool), startup_cost, 0.0)

        dispatch_frames.append(
            pd.DataFrame(
                {
                    "DateTime": index,
                    "class_id": class_id,
                    "eta_full": eta_full,
                    "eta_mso": eta_mso,
                    "state": path["state"].to_numpy(),
                    "previous_online_state": path["previous_online_state"].to_numpy(),
                    "next_online_state": path["next_online_state"].to_numpy(),
                    "startup": path["startup"].to_numpy(),
                    "startup_cost_eur_incurred": path["startup_cost_eur_incurred"].to_numpy(),
                    "power_mw": path["power_mw"].to_numpy(),
                    "simulated_power_MW": path["power_mw"].to_numpy(),
                    "capacity_mw": capacity.to_numpy(),
                    "class_capacity": capacity.to_numpy(),
                    "mso_capacity_mw": mso_mw.to_numpy(),
                    "mso_capacity": mso_mw.to_numpy(),
                    "price": price.to_numpy(),
                    "base_price": price.to_numpy(),
                    "price_full_used": action_prices["price_full"].to_numpy(),
                    "price_mso_used": action_prices["price_mso"].to_numpy(),
                    "rho_t": action_prices["rho_t"].to_numpy(),
                    "price_mode": price_mode,
                    "dispatch_rule": "finite_horizon_dp",
                    "use_own_quantity_impact": use_own_quantity_impact,
                    "fuel_cost": fuel_cost.to_numpy(),
                    "mc_full": mc_full.to_numpy(),
                    "mc_mso": mc_mso.to_numpy(),
                    "pi_off_eur": path["pi_off_eur"].to_numpy(),
                    "pi_mso_eur": path["pi_mso_eur"].to_numpy(),
                    "pi_full_eur": path["pi_full_eur"].to_numpy(),
                    "startup_cost_eur": path["startup_cost_eur"].to_numpy(),
                    "value_if_prev_off": path["value_if_prev_off"].to_numpy(),
                    "value_if_prev_online": path["value_if_prev_online"].to_numpy(),
                    "optimal_action_if_prev_off": path["optimal_action_if_prev_off"].to_numpy(),
                    "optimal_action_if_prev_online": path["optimal_action_if_prev_online"].to_numpy(),
                    "static_merit_order_action": path["static_merit_order_action"].to_numpy(),
                    "differs_from_static_merit_order": path["differs_from_static_merit_order"].to_numpy(),
                }
            )
        )
        value_rows.append(
            {
                "class_id": class_id,
                "eta_full": eta_full,
                "eta_mso": eta_mso,
                "startup_cost_per_mw": startup_cost_per_mw,
                "initial_online_state": initial_online_state,
                "price_mode": price_mode,
                "dispatch_rule": "finite_horizon_dp",
                "initial_value_if_off": float(solved["value_if_prev_off"][0]),
                "initial_value_if_online": float(solved["value_if_prev_online"][0]),
                "n_starts": int(path["startup"].sum()),
                "n_hours_differs_from_static_merit_order": int(path["differs_from_static_merit_order"].sum()),
                "n_on_mso_with_negative_current_profit": int(((path["state"] == ON_MSO) & (path["pi_mso_eur"] < 0)).sum()),
            }
        )

    dispatch = pd.concat(dispatch_frames, ignore_index=True)
    dispatch["DateTime"] = pd.to_datetime(dispatch["DateTime"])
    dispatch = dispatch.set_index(["DateTime", "class_id"]).sort_index()
    value_diagnostics = pd.DataFrame(value_rows)
    return dispatch, value_diagnostics


def run_static_merit_order_dispatch(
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
    """Run a static diagnostic benchmark with no intertemporal state value.

    This benchmark chooses the best current-hour operating profit among OFF,
    ON_MSO, and ON_FULL. It does not charge start-up costs and should not be used
    as the main empirical model.
    """
    price_mode = validate_price_endogeneity_mode(price_endogeneity_mode)
    if price_mode == "fixed_point":
        raise NotImplementedError("fixed_point dispatch must be run through the future ParFUM iteration workflow.")
    _validate_common_inputs(price, fuel_cost, class_capacity, efficiency_classes, startup_cost_per_mw, mso_frac)
    index = price.index.intersection(fuel_cost.index).sort_values()
    price = price.reindex(index)
    fuel_cost = fuel_cost.reindex(index)
    dt_h = infer_step_hours(index)
    capacity_wide = class_capacity["class_capacity_mw"].unstack("class_id").reindex(index).fillna(0)

    frames = []
    rows = []
    for _, class_row in efficiency_classes.sort_values("class_order").iterrows():
        class_id = class_row["class_id"]
        eta_full = float(class_row["eta_full"])
        eta_mso = float(class_row["eta_mso"])
        capacity = capacity_wide[class_id].clip(lower=0)
        mso_mw = capacity * mso_frac
        mc_full = compute_mc_full(fuel_cost, eta_full)
        mc_mso = compute_mc_mso(fuel_cost, eta_mso)
        action_prices = compute_action_prices(
            base_price=price,
            rho=rho,
            class_capacity=capacity,
            mso_capacity=mso_mw,
            mode=price_mode,
            use_own_quantity_impact=use_own_quantity_impact,
            price_floor=price_floor,
            price_cap=price_cap,
        )
        pi_off = np.zeros(len(index), dtype=float)
        pi_mso = ((action_prices["price_mso"] - mc_mso) * mso_mw * dt_h).to_numpy(dtype=float)
        pi_full = ((action_prices["price_full"] - mc_full) * capacity * dt_h).to_numpy(dtype=float)
        action = _static_merit_order_actions(pi_off, pi_mso, pi_full, capacity.to_numpy(dtype=float))
        power = np.where(action == ON_FULL, capacity.to_numpy(dtype=float), np.where(action == ON_MSO, mso_mw.to_numpy(dtype=float), 0.0))
        frames.append(
            pd.DataFrame(
                {
                    "DateTime": index,
                    "class_id": class_id,
                    "eta_full": eta_full,
                    "eta_mso": eta_mso,
                    "state": action,
                    "previous_online_state": np.nan,
                    "next_online_state": np.where(action == OFF, 0, 1),
                    "startup": False,
                    "startup_cost_eur_incurred": 0.0,
                    "power_mw": power,
                    "simulated_power_MW": power,
                    "capacity_mw": capacity.to_numpy(),
                    "class_capacity": capacity.to_numpy(),
                    "mso_capacity_mw": mso_mw.to_numpy(),
                    "mso_capacity": mso_mw.to_numpy(),
                    "price": price.to_numpy(),
                    "base_price": price.to_numpy(),
                    "price_full_used": action_prices["price_full"].to_numpy(),
                    "price_mso_used": action_prices["price_mso"].to_numpy(),
                    "rho_t": action_prices["rho_t"].to_numpy(),
                    "price_mode": price_mode,
                    "dispatch_rule": "static_merit_order",
                    "use_own_quantity_impact": use_own_quantity_impact,
                    "fuel_cost": fuel_cost.to_numpy(),
                    "mc_full": mc_full.to_numpy(),
                    "mc_mso": mc_mso.to_numpy(),
                    "pi_off_eur": pi_off,
                    "pi_mso_eur": pi_mso,
                    "pi_full_eur": pi_full,
                    "startup_cost_eur": startup_cost_per_mw * capacity.to_numpy(),
                    "static_merit_order_action": action,
                    "differs_from_static_merit_order": False,
                }
            )
        )
        rows.append(
            {
                "class_id": class_id,
                "eta_full": eta_full,
                "eta_mso": eta_mso,
                "startup_cost_per_mw": startup_cost_per_mw,
                "price_mode": price_mode,
                "dispatch_rule": "static_merit_order",
                "n_starts": 0,
                "n_hours_differs_from_static_merit_order": 0,
                "n_on_mso_with_negative_current_profit": 0,
            }
        )
    dispatch = pd.concat(frames, ignore_index=True)
    dispatch["DateTime"] = pd.to_datetime(dispatch["DateTime"])
    dispatch = dispatch.set_index(["DateTime", "class_id"]).sort_index()
    return dispatch, pd.DataFrame(rows)


def _solve_class_dp(
    pi_off: np.ndarray,
    pi_mso: np.ndarray,
    pi_full: np.ndarray,
    startup_cost: np.ndarray,
) -> dict[str, np.ndarray]:
    n_periods = len(pi_off)
    value_if_prev_off = np.zeros(n_periods + 1, dtype=float)
    value_if_prev_online = np.zeros(n_periods + 1, dtype=float)
    actions_from_off = np.empty(n_periods, dtype=object)
    actions_from_on = np.empty(n_periods, dtype=object)

    action_order = np.array([OFF, ON_MSO, ON_FULL], dtype=object)
    for t in range(n_periods - 1, -1, -1):
        values_from_off = np.array(
            [
                pi_off[t] + value_if_prev_off[t + 1],
                pi_mso[t] - startup_cost[t] + value_if_prev_online[t + 1],
                pi_full[t] - startup_cost[t] + value_if_prev_online[t + 1],
            ]
        )
        values_from_on = np.array(
            [
                pi_off[t] + value_if_prev_off[t + 1],
                pi_mso[t] + value_if_prev_online[t + 1],
                pi_full[t] + value_if_prev_online[t + 1],
            ]
        )
        best_off = int(np.argmax(values_from_off))
        best_on = int(np.argmax(values_from_on))
        value_if_prev_off[t] = float(values_from_off[best_off])
        value_if_prev_online[t] = float(values_from_on[best_on])
        actions_from_off[t] = action_order[best_off]
        actions_from_on[t] = action_order[best_on]

    return {
        "value_if_prev_off": value_if_prev_off,
        "value_if_prev_online": value_if_prev_online,
        "actions_from_off": actions_from_off,
        "actions_from_on": actions_from_on,
    }


def _simulate_class_path(
    index: pd.DatetimeIndex,
    initial_online_state: int,
    actions_from_off: np.ndarray,
    actions_from_on: np.ndarray,
    capacity: pd.Series,
    mso_mw: pd.Series,
) -> pd.DataFrame:
    states: list[str] = []
    previous_states: list[int] = []
    next_states: list[int] = []
    starts: list[bool] = []
    power: list[float] = []
    current_state = int(initial_online_state)
    cap_values = capacity.to_numpy(dtype=float)
    mso_values = mso_mw.to_numpy(dtype=float)

    for t in range(len(index)):
        previous_states.append(current_state)
        action = actions_from_on[t] if current_state == 1 else actions_from_off[t]
        if cap_values[t] <= 0:
            action = OFF
        started = current_state == 0 and action in {ON_MSO, ON_FULL}
        if action == ON_FULL:
            output = cap_values[t]
            current_state = 1
        elif action == ON_MSO:
            output = mso_values[t]
            current_state = 1
        else:
            output = 0.0
            current_state = 0
        states.append(action)
        next_states.append(current_state)
        starts.append(started)
        power.append(float(output))

    return pd.DataFrame(
        {
            "state": states,
            "previous_online_state": previous_states,
            "next_online_state": next_states,
            "startup": starts,
            "power_mw": power,
            "startup_cost_eur_incurred": 0.0,
        },
        index=index,
    )


def _static_merit_order_actions(
    pi_off: np.ndarray,
    pi_mso: np.ndarray,
    pi_full: np.ndarray,
    capacity: np.ndarray,
) -> np.ndarray:
    values = np.vstack([pi_off, pi_mso, pi_full]).T
    action_order = np.array([OFF, ON_MSO, ON_FULL], dtype=object)
    actions = action_order[np.argmax(values, axis=1)]
    actions = np.where(capacity > 0, actions, OFF)
    return actions


def _validate_common_inputs(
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
