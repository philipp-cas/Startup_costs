"""Rolling-horizon start-up heuristic for flexible gas classes."""

from __future__ import annotations

import numpy as np
import pandas as pd

from startup_costs.dispatch.blockwise_dispatch import OFF, ON_FULL, ON_MSO
from startup_costs.dispatch.contribution_margins import compute_action_prices, compute_mc_full, compute_mc_mso
from startup_costs.fundamental.price_modes import validate_price_endogeneity_mode
from startup_costs.utils.time import infer_step_hours


def run_rolling_startup_heuristic_dispatch(
    price: pd.Series,
    fuel_cost: pd.Series,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    startup_cost_per_mw: float,
    mso_frac: float = 0.30,
    forecast_horizon_hours: int = 24,
    discount_factor: float = 1.0,
    drop_last_incomplete_horizon: bool = True,
    initial_online_state: int = 0,
    price_endogeneity_mode: str = "baseline",
    rho: pd.Series | None = None,
    use_own_quantity_impact: bool = True,
    price_floor: float | None = None,
    price_cap: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run the preferred empirical rolling start-up heuristic.

    A previously offline class is activated only if its expected positive
    full-load contribution margin per MW over the next H hours covers the
    start-up cost per MW. Once online, a class may remain at minimum stable
    output if expected MSO losses over the same horizon are smaller than the
    avoided cost of shutting down and restarting later.

    The rule is designed for later fundamental-model integration because it uses
    a configurable short forecast horizon rather than the full realized future
    sample path.
    """
    price_mode = validate_price_endogeneity_mode(price_endogeneity_mode)
    if price_mode == "fixed_point":
        raise NotImplementedError("fixed_point dispatch must be run through the future ParFUM iteration workflow.")
    _validate_inputs(
        price,
        fuel_cost,
        class_capacity,
        efficiency_classes,
        startup_cost_per_mw,
        mso_frac,
        forecast_horizon_hours,
        discount_factor,
        initial_online_state,
    )

    index = price.index.intersection(fuel_cost.index).sort_values()
    if len(index) == 0:
        raise ValueError("Dispatch sample is empty after aligning price and fuel cost.")
    price = price.reindex(index)
    fuel_cost = fuel_cost.reindex(index)
    if price.isna().any():
        raise ValueError("Price contains missing values in the dispatch sample.")

    dt_h = infer_step_hours(index)
    horizon_steps = max(1, int(round(float(forecast_horizon_hours) / dt_h)))
    capacity_wide = class_capacity["class_capacity_mw"].unstack("class_id").reindex(index).fillna(0)

    frames: list[pd.DataFrame] = []
    diagnostics: list[dict[str, object]] = []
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

        margin_full_per_mw = (action_prices["price_full"] - mc_full).to_numpy(dtype=float)
        mso_loss_per_mwh = (mc_mso - action_prices["price_mso"]).clip(lower=0).to_numpy(dtype=float)
        ecm_rate = _rolling_discounted_sum(
            np.maximum(margin_full_per_mw, 0.0) * dt_h,
            horizon_steps=horizon_steps,
            discount_factor=discount_factor,
            drop_last_incomplete_horizon=drop_last_incomplete_horizon,
        )
        mso_loss_rate = _rolling_discounted_sum(
            mso_loss_per_mwh * mso_frac * dt_h,
            horizon_steps=horizon_steps,
            discount_factor=discount_factor,
            drop_last_incomplete_horizon=drop_last_incomplete_horizon,
        )
        pi_full = margin_full_per_mw * capacity.to_numpy(dtype=float) * dt_h
        pi_mso = ((action_prices["price_mso"] - mc_mso) * mso_mw * dt_h).to_numpy(dtype=float)
        static_action = _static_actions(pi_full, pi_mso, capacity.to_numpy(dtype=float))
        path = _simulate_heuristic_path(
            index=index,
            initial_online_state=initial_online_state,
            capacity=capacity.to_numpy(dtype=float),
            mso_mw=mso_mw.to_numpy(dtype=float),
            pi_full=pi_full,
            pi_mso=pi_mso,
            ecm_rate=ecm_rate,
            mso_loss_rate=mso_loss_rate,
            startup_cost_per_mw=startup_cost_per_mw,
        )
        path["differs_from_static_merit_order"] = path["state"].to_numpy() != static_action

        frames.append(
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
                    "shutdown": path["shutdown"].to_numpy(),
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
                    "dispatch_rule": "rolling_startup_heuristic",
                    "forecast_horizon_hours": forecast_horizon_hours,
                    "discount_factor": discount_factor,
                    "drop_last_incomplete_horizon": drop_last_incomplete_horizon,
                    "use_own_quantity_impact": use_own_quantity_impact,
                    "fuel_cost": fuel_cost.to_numpy(),
                    "mc_full": mc_full.to_numpy(),
                    "mc_mso": mc_mso.to_numpy(),
                    "pi_full_eur": pi_full,
                    "pi_mso_eur": pi_mso,
                    "ECMRate_H": ecm_rate,
                    "MSOLossRate_H": mso_loss_rate,
                    "startup_cost_per_mw": startup_cost_per_mw,
                    "static_merit_order_action": static_action,
                    "differs_from_static_merit_order": path["differs_from_static_merit_order"].to_numpy(),
                }
            )
        )
        diagnostics.append(
            {
                "class_id": class_id,
                "eta_full": eta_full,
                "eta_mso": eta_mso,
                "dispatch_rule": "rolling_startup_heuristic",
                "startup_cost_per_mw": startup_cost_per_mw,
                "forecast_horizon_hours": forecast_horizon_hours,
                "discount_factor": discount_factor,
                "n_starts": int(path["startup"].sum()),
                "n_shutdowns": int(path["shutdown"].sum()),
                "n_on_mso_with_negative_current_profit": int(((path["state"] == ON_MSO) & (pi_mso < 0)).sum()),
                "n_hours_differs_from_static_merit_order": int(path["differs_from_static_merit_order"].sum()),
                "mean_ECMRate_H": float(np.nanmean(ecm_rate)),
                "mean_MSOLossRate_H": float(np.nanmean(mso_loss_rate)),
            }
        )

    dispatch = pd.concat(frames, ignore_index=True)
    dispatch["DateTime"] = pd.to_datetime(dispatch["DateTime"])
    dispatch = dispatch.set_index(["DateTime", "class_id"]).sort_index()
    return dispatch, pd.DataFrame(diagnostics)


def _simulate_heuristic_path(
    index: pd.DatetimeIndex,
    initial_online_state: int,
    capacity: np.ndarray,
    mso_mw: np.ndarray,
    pi_full: np.ndarray,
    pi_mso: np.ndarray,
    ecm_rate: np.ndarray,
    mso_loss_rate: np.ndarray,
    startup_cost_per_mw: float,
) -> pd.DataFrame:
    states: list[str] = []
    previous_states: list[int] = []
    next_states: list[int] = []
    starts: list[bool] = []
    shutdowns: list[bool] = []
    power: list[float] = []
    startup_costs: list[float] = []
    online = int(initial_online_state)

    for t in range(len(index)):
        previous_states.append(online)
        if capacity[t] <= 0:
            action = OFF
        elif online == 0:
            if np.isfinite(ecm_rate[t]) and ecm_rate[t] >= startup_cost_per_mw:
                action = ON_FULL if pi_full[t] > 0 and pi_full[t] >= pi_mso[t] else ON_MSO
            else:
                action = OFF
        else:
            if pi_full[t] > 0 and pi_full[t] >= pi_mso[t]:
                action = ON_FULL
            elif np.isfinite(mso_loss_rate[t]) and mso_loss_rate[t] < startup_cost_per_mw:
                action = ON_MSO
            else:
                action = OFF

        started = online == 0 and action in {ON_MSO, ON_FULL}
        shut_down = online == 1 and action == OFF
        if action == ON_FULL:
            output = capacity[t]
            online = 1
        elif action == ON_MSO:
            output = mso_mw[t]
            online = 1
        else:
            output = 0.0
            online = 0

        states.append(action)
        next_states.append(online)
        starts.append(started)
        shutdowns.append(shut_down)
        power.append(float(output))
        startup_costs.append(float(startup_cost_per_mw * capacity[t]) if started else 0.0)

    return pd.DataFrame(
        {
            "state": states,
            "previous_online_state": previous_states,
            "next_online_state": next_states,
            "startup": starts,
            "shutdown": shutdowns,
            "power_mw": power,
            "startup_cost_eur_incurred": startup_costs,
        },
        index=index,
    )


def _rolling_discounted_sum(
    values: np.ndarray,
    horizon_steps: int,
    discount_factor: float,
    drop_last_incomplete_horizon: bool,
) -> np.ndarray:
    result = np.full(len(values), np.nan, dtype=float)
    weights = discount_factor ** np.arange(horizon_steps, dtype=float)
    for start in range(len(values)):
        end = min(start + horizon_steps, len(values))
        window = values[start:end]
        if len(window) < horizon_steps and drop_last_incomplete_horizon:
            continue
        result[start] = float(np.dot(window, weights[: len(window)]))
    return result


def _static_actions(pi_full: np.ndarray, pi_mso: np.ndarray, capacity: np.ndarray) -> np.ndarray:
    actions = np.full(len(pi_full), OFF, dtype=object)
    choose_mso = (pi_mso > 0) & (pi_mso > pi_full) & (capacity > 0)
    choose_full = (pi_full > 0) & (pi_full >= pi_mso) & (capacity > 0)
    actions[choose_mso] = ON_MSO
    actions[choose_full] = ON_FULL
    return actions


def _validate_inputs(
    price: pd.Series,
    fuel_cost: pd.Series,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    startup_cost_per_mw: float,
    mso_frac: float,
    forecast_horizon_hours: int,
    discount_factor: float,
    initial_online_state: int,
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
    if forecast_horizon_hours <= 0:
        raise ValueError("forecast_horizon_hours must be positive.")
    if not 0 < discount_factor <= 1:
        raise ValueError("discount_factor must be in (0, 1].")
    if initial_online_state not in {0, 1}:
        raise ValueError("initial_online_state must be 0 or 1.")
    if np.any(efficiency_classes["eta_mso"] <= 0):
        raise ValueError("eta_mso must be positive for all classes.")
