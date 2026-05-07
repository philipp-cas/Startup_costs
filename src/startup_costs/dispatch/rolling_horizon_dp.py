"""Rolling-horizon dynamic-programming dispatch for flexible gas classes."""

from __future__ import annotations

import numpy as np
import pandas as pd

from startup_costs.dispatch.blockwise_dispatch import OFF, ON_FULL, ON_MSO
from startup_costs.dispatch.contribution_margins import compute_action_prices, compute_mc_full, compute_mc_mso
from startup_costs.fundamental.price_modes import validate_price_endogeneity_mode
from startup_costs.utils.time import infer_step_hours


def run_rolling_horizon_dp_dispatch(
    price: pd.Series,
    fuel_cost: pd.Series,
    class_capacity: pd.DataFrame,
    efficiency_classes: pd.DataFrame,
    startup_cost_per_mw: float,
    mso_frac: float = 0.30,
    forecast_horizon_hours: int = 24,
    discount_factor: float = 1.0,
    terminal_value: str = "zero",
    drop_last_incomplete_horizon: bool = True,
    initial_online_state: int = 0,
    price_endogeneity_mode: str = "baseline",
    rho: pd.Series | None = None,
    use_own_quantity_impact: bool = True,
    price_floor: float | None = None,
    price_cap: float | None = None,
    action_price_off: pd.Series | pd.DataFrame | None = None,
    action_price_mso: pd.Series | pd.DataFrame | None = None,
    action_price_full: pd.Series | pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run the preferred receding-horizon dynamic dispatch rule.

    At each actual hour and for each class, this rule solves a small finite-
    horizon DP over the next H hours, applies only the first action, updates the
    online state, and repeats at the next hour. It is a model-predictive
    approximation to the Bellman problem and can optimize paths inside the
    forecast window, such as running, shutting down through a low-price block,
    and restarting later.

    This differs from the ex-post `finite_horizon_dp` benchmark, which optimizes
    over the full realized sample and therefore assumes perfect foresight over
    the whole historical period.

    `price` is the base price series used in baseline mode, local-price-impact
    mode, or later ParFUM-generated price runs. If action-specific prices are
    already available from another module, pass `action_price_mso` and
    `action_price_full`. Those overrides are then used directly in the operating
    profit calculation, while `base_price` is still retained in the output for
    diagnostics.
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
        terminal_value,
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
        action_prices, action_price_source = _apply_action_price_overrides(
            action_prices=action_prices,
            index=index,
            class_id=class_id,
            action_price_off=action_price_off,
            action_price_mso=action_price_mso,
            action_price_full=action_price_full,
        )

        pi_mso = ((action_prices["price_mso"] - mc_mso) * mso_mw * dt_h).to_numpy(dtype=float)
        pi_full = ((action_prices["price_full"] - mc_full) * capacity * dt_h).to_numpy(dtype=float)
        startup_cost = (startup_cost_per_mw * capacity).to_numpy(dtype=float)
        static_action = _static_actions(pi_full, pi_mso, capacity.to_numpy(dtype=float))
        path = _simulate_rolling_dp_path(
            index=index,
            initial_online_state=initial_online_state,
            capacity=capacity.to_numpy(dtype=float),
            mso_mw=mso_mw.to_numpy(dtype=float),
            pi_mso=pi_mso,
            pi_full=pi_full,
            startup_cost=startup_cost,
            startup_cost_per_mw=startup_cost_per_mw,
            horizon_steps=horizon_steps,
            discount_factor=discount_factor,
            drop_last_incomplete_horizon=drop_last_incomplete_horizon,
        )
        path["differs_from_static_merit_order"] = path["state"].to_numpy() != static_action
        is_mso = path["state"].to_numpy() == ON_MSO
        is_full = path["state"].to_numpy() == ON_FULL
        is_online = is_mso | is_full
        is_offline = path["state"].to_numpy() == OFF
        starts = path["startup"].to_numpy(dtype=bool)
        shutdowns = path["shutdown"].to_numpy(dtype=bool)
        capacity_values = capacity.to_numpy(dtype=float)
        mso_values = mso_mw.to_numpy(dtype=float)
        online_headroom = np.where(is_mso, capacity_values - mso_values, 0.0)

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
                    "gas_mso_generation_MW": np.where(is_mso, mso_values, 0.0),
                    "gas_full_generation_MW": np.where(is_full, capacity_values, 0.0),
                    "gas_online_capacity_MW": np.where(is_online, capacity_values, 0.0),
                    "gas_online_headroom_MW": online_headroom,
                    "gas_newly_started_capacity_MW": np.where(starts, capacity_values, 0.0),
                    "gas_remaining_online_capacity_MW": np.where(is_online & ~starts, capacity_values, 0.0),
                    "gas_shut_down_capacity_MW": np.where(shutdowns, capacity_values, 0.0),
                    "gas_offline_capacity_MW": np.where(is_offline, capacity_values, 0.0),
                    "gas_dispatchable_capacity_MW": np.where(is_online, capacity_values, 0.0),
                    "capacity_mw": capacity.to_numpy(),
                    "class_capacity": capacity.to_numpy(),
                    "mso_capacity_mw": mso_mw.to_numpy(),
                    "mso_capacity": mso_mw.to_numpy(),
                    "price": price.to_numpy(),
                    "base_price": price.to_numpy(),
                    "price_full_used": action_prices["price_full"].to_numpy(),
                    "price_mso_used": action_prices["price_mso"].to_numpy(),
                    "price_off_used": action_prices["price_off"].to_numpy(),
                    "action_price_source": action_price_source,
                    "rho_t": action_prices["rho_t"].to_numpy(),
                    "price_mode": price_mode,
                    "dispatch_rule": "rolling_horizon_dp",
                    "forecast_horizon_hours": forecast_horizon_hours,
                    "forecast_horizon_steps": path["forecast_horizon_steps"].to_numpy(),
                    "forecast_horizon_complete": path["forecast_horizon_complete"].to_numpy(),
                    "used_for_calibration_objective": path["used_for_calibration_objective"].to_numpy(),
                    "discount_factor": discount_factor,
                    "terminal_value": terminal_value,
                    "drop_last_incomplete_horizon": drop_last_incomplete_horizon,
                    "use_own_quantity_impact": use_own_quantity_impact,
                    "fuel_cost": fuel_cost.to_numpy(),
                    "mc_full": mc_full.to_numpy(),
                    "mc_mso": mc_mso.to_numpy(),
                    "pi_mso_eur": pi_mso,
                    "pi_full_eur": pi_full,
                    "first_action_value_if_prev_off": path["first_action_value_if_prev_off"].to_numpy(),
                    "first_action_value_if_prev_online": path["first_action_value_if_prev_online"].to_numpy(),
                    "chosen_action_value": path["chosen_action_value"].to_numpy(),
                    "startup_cost_per_mw": startup_cost_per_mw,
                    "startup_cost_eur": startup_cost,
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
                "dispatch_rule": "rolling_horizon_dp",
                "startup_cost_per_mw": startup_cost_per_mw,
                "forecast_horizon_hours": forecast_horizon_hours,
                "discount_factor": discount_factor,
                "terminal_value": terminal_value,
                "n_starts": int(path["startup"].sum()),
                "n_shutdowns": int(path["shutdown"].sum()),
                "n_incomplete_horizon_hours": int((~path["forecast_horizon_complete"]).sum()),
                "n_hours_excluded_from_calibration_objective": int((~path["used_for_calibration_objective"]).sum()),
                "n_on_mso_with_negative_current_profit": int(((path["state"] == ON_MSO) & (pi_mso < 0)).sum()),
                "n_hours_differs_from_static_merit_order": int(path["differs_from_static_merit_order"].sum()),
            }
        )

    dispatch = pd.concat(frames, ignore_index=True)
    dispatch["DateTime"] = pd.to_datetime(dispatch["DateTime"])
    dispatch = dispatch.set_index(["DateTime", "class_id"]).sort_index()
    return dispatch, pd.DataFrame(diagnostics)


def _apply_action_price_overrides(
    action_prices: pd.DataFrame,
    index: pd.DatetimeIndex,
    class_id: str,
    action_price_off: pd.Series | pd.DataFrame | None,
    action_price_mso: pd.Series | pd.DataFrame | None,
    action_price_full: pd.Series | pd.DataFrame | None,
) -> tuple[pd.DataFrame, str]:
    """Replace computed action prices with externally supplied action prices.

    Overrides may be a Series with a DatetimeIndex, a wide DataFrame with one
    column per class_id, or a MultiIndex Series/DataFrame indexed by
    `(DateTime, class_id)`. This keeps the dispatch rule usable with observed
    prices, local price-impact prices, or future ParFUM-generated action prices.
    """
    updated = action_prices.copy()
    sources = []
    overrides = {
        "price_off": action_price_off,
        "price_mso": action_price_mso,
        "price_full": action_price_full,
    }
    for column, override in overrides.items():
        if override is None:
            continue
        updated[column] = _extract_action_price_override(override, index, class_id, column)
        sources.append(column)
    if not sources:
        return updated, "computed"
    if not updated[["price_off", "price_mso", "price_full"]].apply(pd.Series.notna).all().all():
        raise ValueError("Action-price overrides created missing values after alignment.")
    return updated, "external_" + "_".join(sources)


def _extract_action_price_override(
    override: pd.Series | pd.DataFrame,
    index: pd.DatetimeIndex,
    class_id: str,
    column_name: str,
) -> pd.Series:
    """Extract one aligned action-price series for one class."""
    if isinstance(override, pd.Series):
        if isinstance(override.index, pd.MultiIndex):
            series = override.xs(class_id, level="class_id")
        else:
            series = override
        return pd.to_numeric(series.reindex(index), errors="coerce")

    if not isinstance(override, pd.DataFrame):
        raise TypeError(f"{column_name} override must be a pandas Series or DataFrame.")

    if isinstance(override.index, pd.MultiIndex):
        if column_name in override.columns:
            series = override[column_name].xs(class_id, level="class_id")
        elif len(override.columns) == 1:
            series = override.iloc[:, 0].xs(class_id, level="class_id")
        else:
            raise KeyError(f"{column_name} override MultiIndex DataFrame needs column {column_name!r}.")
        return pd.to_numeric(series.reindex(index), errors="coerce")

    if class_id in override.columns:
        series = override[class_id]
    elif column_name in override.columns:
        series = override[column_name]
    elif len(override.columns) == 1:
        series = override.iloc[:, 0]
    else:
        raise KeyError(
            f"{column_name} override DataFrame must contain class_id {class_id!r}, "
            f"column {column_name!r}, or exactly one column."
        )
    return pd.to_numeric(series.reindex(index), errors="coerce")


def _simulate_rolling_dp_path(
    index: pd.DatetimeIndex,
    initial_online_state: int,
    capacity: np.ndarray,
    mso_mw: np.ndarray,
    pi_mso: np.ndarray,
    pi_full: np.ndarray,
    startup_cost: np.ndarray,
    startup_cost_per_mw: float,
    horizon_steps: int,
    discount_factor: float,
    drop_last_incomplete_horizon: bool,
) -> pd.DataFrame:
    states: list[str] = []
    previous_states: list[int] = []
    next_states: list[int] = []
    starts: list[bool] = []
    shutdowns: list[bool] = []
    power: list[float] = []
    startup_costs: list[float] = []
    value_prev_off: list[float] = []
    value_prev_online: list[float] = []
    chosen_values: list[float] = []
    horizon_lengths: list[int] = []
    horizon_complete: list[bool] = []
    online = int(initial_online_state)

    for t in range(len(index)):
        end = min(t + horizon_steps, len(index))
        complete = end - t == horizon_steps
        # The final hours cannot contain a complete H-hour look-ahead. We still
        # solve the shorter available window so every historical hour has a
        # transparent action, and we flag those rows for diagnostics.
        window = _solve_window_dp(
            pi_mso=pi_mso[t:end],
            pi_full=pi_full[t:end],
            startup_cost=startup_cost[t:end],
            discount_factor=discount_factor,
        )
        previous_states.append(online)
        action = window["action_from_on"] if online == 1 else window["action_from_off"]
        if capacity[t] <= 0:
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
        value_prev_off.append(float(window["value_from_off"]))
        value_prev_online.append(float(window["value_from_on"]))
        chosen_values.append(float(window["value_from_on"] if previous_states[-1] == 1 else window["value_from_off"]))
        horizon_lengths.append(end - t)
        horizon_complete.append(complete)
    used_for_calibration = [
        bool(complete) or not drop_last_incomplete_horizon for complete in horizon_complete
    ]

    return pd.DataFrame(
        {
            "state": states,
            "previous_online_state": previous_states,
            "next_online_state": next_states,
            "startup": starts,
            "shutdown": shutdowns,
            "power_mw": power,
            "startup_cost_eur_incurred": startup_costs,
            "first_action_value_if_prev_off": value_prev_off,
            "first_action_value_if_prev_online": value_prev_online,
            "chosen_action_value": chosen_values,
            "forecast_horizon_steps": horizon_lengths,
            "forecast_horizon_complete": horizon_complete,
            "used_for_calibration_objective": used_for_calibration,
        },
        index=index,
    )


def _solve_window_dp(
    pi_mso: np.ndarray,
    pi_full: np.ndarray,
    startup_cost: np.ndarray,
    discount_factor: float,
) -> dict[str, object]:
    n_periods = len(pi_full)
    value_if_prev_off = np.zeros(n_periods + 1, dtype=float)
    value_if_prev_online = np.zeros(n_periods + 1, dtype=float)
    actions_from_off = np.empty(n_periods, dtype=object)
    actions_from_on = np.empty(n_periods, dtype=object)
    action_order = np.array([OFF, ON_MSO, ON_FULL], dtype=object)

    for t in range(n_periods - 1, -1, -1):
        values_from_off = np.array(
            [
                discount_factor * value_if_prev_off[t + 1],
                pi_mso[t] - startup_cost[t] + discount_factor * value_if_prev_online[t + 1],
                pi_full[t] - startup_cost[t] + discount_factor * value_if_prev_online[t + 1],
            ]
        )
        values_from_on = np.array(
            [
                discount_factor * value_if_prev_off[t + 1],
                pi_mso[t] + discount_factor * value_if_prev_online[t + 1],
                pi_full[t] + discount_factor * value_if_prev_online[t + 1],
            ]
        )
        best_off = int(np.argmax(values_from_off))
        best_on = int(np.argmax(values_from_on))
        value_if_prev_off[t] = float(values_from_off[best_off])
        value_if_prev_online[t] = float(values_from_on[best_on])
        actions_from_off[t] = action_order[best_off]
        actions_from_on[t] = action_order[best_on]

    return {
        "action_from_off": actions_from_off[0],
        "action_from_on": actions_from_on[0],
        "value_from_off": value_if_prev_off[0],
        "value_from_on": value_if_prev_online[0],
    }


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
    terminal_value: str,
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
    if str(terminal_value).strip().lower() != "zero":
        raise NotImplementedError("Only terminal_value='zero' is implemented for rolling_horizon_dp.")
    if initial_online_state not in {0, 1}:
        raise ValueError("initial_online_state must be 0 or 1.")
    if np.any(efficiency_classes["eta_mso"] <= 0):
        raise ValueError("eta_mso must be positive for all classes.")
