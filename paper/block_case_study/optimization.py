"""Exact finite-horizon optimization of a binary plant with affine online costs.

No database, ParFUM imports, ramp constraints or minimum up/down times.
Prices and technical availability are known for the complete input horizon.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class DispatchResult:
    dispatch: pd.DataFrame
    values: pd.DataFrame
    summary: dict


def validate_index(index: pd.Index, step_hours: float) -> None:
    if not np.isfinite(step_hours) or step_hours <= 0:
        raise ValueError("step_hours must be positive and finite.")
    if not isinstance(index, pd.DatetimeIndex) or len(index) == 0:
        raise ValueError("A nonempty DatetimeIndex is required.")
    if index.hasnans or index.has_duplicates or not index.is_monotonic_increasing:
        raise ValueError("Timestamps must be known, unique and increasing.")
    if len(index) > 1 and not np.all(np.diff(index.asi8) == pd.Timedelta(hours=step_hours).value):
        raise ValueError("Irregular time grid: do not remove hours or join across data gaps.")


def aligned_values(value: float | pd.Series, index: pd.DatetimeIndex, name: str) -> np.ndarray:
    if isinstance(value, pd.Series):
        if not value.index.equals(index):
            raise ValueError(f"{name} must have exactly the same index as price.")
        result = value.to_numpy(dtype=float, na_value=np.nan)
    elif np.isscalar(value):
        result = np.full(len(index), float(value))
    else:
        raise TypeError(f"{name} must be a scalar or pandas Series.")
    if not np.isfinite(result).all():
        raise ValueError(f"{name} contains missing or non-finite values; no implicit filling.")
    return result


def affine_costs_from_efficiencies(
    thermal_cost: pd.Series,
    *,
    nominal_capacity_mw: float,
    minimum_load_mw: float,
    efficiency_full: float,
    efficiency_minimum: float,
    variable_om_eur_per_mwh: float = 0.0,
) -> pd.DataFrame:
    """Fit C(q)=c*q+B through the legacy minimum/full-load cost points.

    This reproduces both legacy cost points exactly, with affine interpolation
    for intermediate output. It is a modeling assumption, not a measured heat curve.
    """
    scalars = [nominal_capacity_mw, minimum_load_mw, efficiency_full,
               efficiency_minimum, variable_om_eur_per_mwh]
    if not np.isfinite(scalars).all():
        raise ValueError("All technical parameters must be finite.")
    if not 0 < minimum_load_mw < nominal_capacity_mw:
        raise ValueError("Require 0 < minimum load < nominal capacity.")
    if not 0 < efficiency_minimum <= efficiency_full <= 1:
        raise ValueError("Require 0 < minimum-load efficiency <= full-load efficiency <= 1.")
    if variable_om_eur_per_mwh < 0:
        raise ValueError("Variable O&M must be nonnegative.")
    fuel = aligned_values(thermal_cost, thermal_cost.index, "thermal_cost")
    if (fuel < 0).any():
        raise ValueError("Thermal input costs must be nonnegative.")
    full = (fuel / efficiency_full + variable_om_eur_per_mwh) * nominal_capacity_mw
    minimum = (fuel / efficiency_minimum + variable_om_eur_per_mwh) * minimum_load_mw
    c = (full - minimum) / (nominal_capacity_mw - minimum_load_mw)
    b = minimum - c * minimum_load_mw
    if (c < -1e-9).any() or (b < -1e-9).any():
        raise ValueError("Efficiency assumptions imply a negative affine cost component.")
    return pd.DataFrame({
        "marginal_cost_eur_per_mwh": np.maximum(c, 0),
        "no_load_cost_eur_per_hour": np.maximum(b, 0),
        "full_load_cost_eur_per_hour": full,
        "minimum_load_cost_eur_per_hour": minimum,
    }, index=thermal_cost.index)


def optimize_dispatch(
    price: pd.Series,
    *,
    marginal_cost: float | pd.Series,
    no_load_cost: float | pd.Series = 0.0,
    nominal_capacity_mw: float,
    minimum_load_mw: float,
    startup_cost_eur_per_mw: float | pd.Series,
    available_capacity: float | pd.Series | None = None,
    initial_online: int = 0,
    step_hours: float = 1.0,
    terminal_value_offline_eur: float = 0.0,
    terminal_value_online_eur: float = 0.0,
) -> DispatchResult:
    """Maximize sum[((p-c)*q-B*x)*dt-S*start] + terminal value.

    x is binary, minimum_load*x <= q <= available_capacity*x. The affine
    objective implies that an online optimum occurs at either output bound.
    Thus OFF / ON_MIN / ON_MAX enumeration is exact for this stated problem.
    S_t=startup_cost_eur_per_mw[t]*nominal_capacity_mw, independent of derating and dt.
    Scalar startup costs remain supported. A series uses the cost at the start hour.
    Ties favor maintaining the online state; output ties favor minimum load.
    """
    validate_index(price.index, step_hours)
    scalars = [nominal_capacity_mw, minimum_load_mw,
               terminal_value_offline_eur, terminal_value_online_eur]
    if not np.isfinite(scalars).all():
        raise ValueError("Plant parameters and terminal values must be finite.")
    if not 0 < minimum_load_mw <= nominal_capacity_mw:
        raise ValueError("Require 0 < minimum load <= nominal capacity.")
    if initial_online not in (0, 1):
        raise ValueError("initial_online must be 0 or 1.")
    index = price.index
    p = aligned_values(price, index, "price")
    c = aligned_values(marginal_cost, index, "marginal_cost")
    b = aligned_values(no_load_cost, index, "no_load_cost")
    startup_per_mw = aligned_values(startup_cost_eur_per_mw, index, "startup_cost_eur_per_mw")
    if (startup_per_mw < 0).any():
        raise ValueError("Start costs must be nonnegative.")
    cap = aligned_values(nominal_capacity_mw if available_capacity is None else available_capacity,
                         index, "available_capacity")
    if (c < 0).any() or (b < 0).any():
        raise ValueError("Marginal and no-load costs must be nonnegative.")
    if (cap < 0).any() or (cap > nominal_capacity_mw).any():
        raise ValueError("Available capacity must be between zero and nominal capacity.")

    n = len(index)
    startup_total = startup_per_mw * nominal_capacity_mw
    output = np.column_stack([np.zeros(n), np.full(n, minimum_load_mw), cap])
    online_action = np.array([0, 1, 1], dtype=np.int8)
    operating_profit = ((p - c)[:, None] * output - b[:, None] * online_action) * step_hours
    operating_profit[cap < minimum_load_mw, 1:] = -np.inf
    value = np.zeros((n + 1, 2))
    value[-1] = [terminal_value_offline_eur, terminal_value_online_eur]
    policy = np.zeros((n, 2), dtype=np.int8)

    for t in range(n - 1, -1, -1):
        for previous in (0, 1):
            candidates = (operating_profit[t] + value[t + 1, online_action]
                          - startup_total[t] * ((previous == 0) & (online_action == 1)))
            # Deterministic exact tie handling without perturbing the objective.
            preference = [0, 1, 2] if previous == 0 else [1, 2, 0]
            action = preference[int(np.argmax(candidates[preference]))]
            policy[t, previous] = action
            value[t, previous] = candidates[action]

    actions = np.zeros(n, dtype=np.int8)
    previous_states = np.zeros(n, dtype=np.int8)
    previous = int(initial_online)
    for t in range(n):
        previous_states[t] = previous
        actions[t] = policy[t, previous]
        previous = int(online_action[actions[t]])
    on = online_action[actions]
    q = output[np.arange(n), actions]
    starts = ((previous_states == 0) & (on == 1)).astype(np.int8)
    stops = ((previous_states == 1) & (on == 0)).astype(np.int8)
    dispatch = pd.DataFrame({
        "action": np.array(["OFF", "ON_MIN", "ON_MAX"])[actions],
        "online": on, "start": starts, "shutdown": stops, "power_mw": q,
        "available_capacity_mw": cap, "price_eur_per_mwh": p,
        "marginal_cost_eur_per_mwh": c, "no_load_cost_eur_per_hour": b,
        "startup_cost_eur_per_mw": startup_per_mw,
        "startup_cost_if_started_eur": startup_total,
        "revenue_eur": p * q * step_hours,
        "variable_cost_eur": c * q * step_hours,
        "online_cost_eur": b * on * step_hours,
        "startup_cost_eur": startup_total * starts,
    }, index=index)
    dispatch["profit_eur"] = (dispatch.revenue_eur - dispatch.variable_cost_eur
                              - dispatch.online_cost_eur - dispatch.startup_cost_eur)
    # Reporting denominator is installed capacity, including during derating.
    for field in ["revenue_eur", "variable_cost_eur", "online_cost_eur",
                  "startup_cost_eur", "profit_eur"]:
        dispatch[f"{field}_per_mw_capacity"] = dispatch[field] / nominal_capacity_mw
    terminal = float(value[-1, int(on[-1])])
    objective = float(dispatch.profit_eur.sum() + terminal)
    if not np.isclose(objective, value[0, int(initial_online)], rtol=1e-10, atol=1e-6):
        raise RuntimeError("Recovered dispatch profit does not equal the Bellman objective.")
    values = pd.DataFrame({
        "value_if_previously_offline_eur": value[:-1, 0],
        "value_if_previously_online_eur": value[:-1, 1],
        "online_state_value_difference_eur": value[:-1, 1] - value[:-1, 0],
    }, index=index)
    for field in list(values.columns):
        values[f"{field}_per_mw_capacity"] = values[field] / nominal_capacity_mw
    return DispatchResult(dispatch, values, {
        "solver": "exact_finite_horizon_dp",
        "information": "ex_post_known_price_and_availability_path",
        "objective_eur": objective, "operating_horizon_profit_eur": float(dispatch.profit_eur.sum()),
        "terminal_value_eur": terminal,
        "nominal_capacity_mw": float(nominal_capacity_mw),
        "objective_eur_per_mw_capacity": objective / nominal_capacity_mw,
        "operating_horizon_profit_eur_per_mw_capacity": float(dispatch.profit_eur.sum()) / nominal_capacity_mw,
        "terminal_value_eur_per_mw_capacity": terminal / nominal_capacity_mw,
        "generation_mwh": float(q.sum() * step_hours),
        "online_hours": float(on.sum() * step_hours),
        "starts": int(starts.sum()), "shutdowns": int(stops.sum()),
        "startup_cost_mode": "time_varying" if isinstance(startup_cost_eur_per_mw, pd.Series) else "constant",
        "startup_cost_eur_per_mw": None if isinstance(startup_cost_eur_per_mw, pd.Series) else float(startup_cost_eur_per_mw),
        "startup_cost_eur_per_start": None if isinstance(startup_cost_eur_per_mw, pd.Series) else float(startup_total[0]),
        "startup_cost_eur_per_mw_min": float(startup_per_mw.min()),
        "startup_cost_eur_per_mw_max": float(startup_per_mw.max()),
        "startup_cost_eur_per_mw_mean": float(startup_per_mw.mean()),
        "initial_online": int(initial_online), "final_online": int(on[-1]),
        "step_hours": float(step_hours), "n_periods": n,
    })
