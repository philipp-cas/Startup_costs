"""Exact hourly OFF/MIN/MAX DP with minimum durations and transferable state.

Durations count completed hours before a decision. Forced outages override the
minimum ON duration and the MAX-to-OFF restriction; OFF duration still applies.
The horizon has zero continuation value by default, without forced shutdown or
forced completion of minimum durations beyond its end. Rolling windows carry
the complete state, including unfulfilled duration obligations.
"""
import numpy as np
import pandas as pd

from optimization import DispatchResult, aligned_values, validate_index


def optimize_durations(price, *, marginal_cost, no_load_cost, nominal_capacity_mw,
                       minimum_load_mw, startup_cost_eur_per_mw,
                       available_capacity=None, minimum_up_hours=1,
                       minimum_down_hours=1, transition_mode="unrestricted",
                       hot_multiplier=1., warm_multiplier=1., cold_multiplier=1.,
                       hot_hours=6, warm_hours=24, initial_state=None,
                       terminal_value_offline_eur=0., terminal_value_online_eur=0.):
    validate_index(price.index, 1.)
    for name, number in [("minimum_up_hours", minimum_up_hours),
                         ("minimum_down_hours", minimum_down_hours)]:
        if not isinstance(number, (int, np.integer)) or number < 1:
            raise ValueError(f"{name} must be a positive integer")
    if transition_mode not in ("unrestricted", "mso"):
        raise ValueError("Unknown transition mode")
    if not (isinstance(hot_hours, int) and isinstance(warm_hours, int)
            and 0 <= hot_hours <= warm_hours):
        raise ValueError("Require integer 0 <= hot_hours <= warm_hours")
    factors = [hot_multiplier, warm_multiplier, cold_multiplier]
    if not np.isfinite(factors).all() or not 0 <= hot_multiplier <= warm_multiplier <= cold_multiplier:
        raise ValueError("Require finite nonnegative hot <= warm <= cold costs")
    scalars = [nominal_capacity_mw, minimum_load_mw,
               terminal_value_offline_eur, terminal_value_online_eur]
    if not np.isfinite(scalars).all() or not 0 < minimum_load_mw <= nominal_capacity_mw:
        raise ValueError("Invalid capacities or terminal values")
    ix = price.index
    p = aligned_values(price, ix, "price")
    c = aligned_values(marginal_cost, ix, "marginal_cost")
    b = aligned_values(no_load_cost, ix, "no_load_cost")
    charge = aligned_values(startup_cost_eur_per_mw, ix, "startup_cost") * nominal_capacity_mw
    cap = aligned_values(nominal_capacity_mw if available_capacity is None else available_capacity,
                         ix, "available_capacity")
    if (c < 0).any() or (b < 0).any() or (charge < 0).any():
        raise ValueError("Costs must be nonnegative")
    if (cap < 0).any() or (cap > nominal_capacity_mw).any():
        raise ValueError("Invalid available capacity")
    # Equal multipliers need no extra downtime states.
    off_limit = max(minimum_down_hours,
                    warm_hours + 1 if len(set(factors)) > 1 else 1)
    up = minimum_up_hours
    states = ([(0, age) for age in range(1, off_limit + 1)]
              + [(a, age) for a in (1, 2) for age in range(1, up + 1)])
    lookup = {state: i for i, state in enumerate(states)}
    count, n = len(states), len(ix)
    next_state = np.zeros((count, 3), dtype=int)
    allowed = np.ones((count, 3), dtype=bool)
    factor = np.zeros(count)
    for s, (prev, age) in enumerate(states):
        next_state[s, 0] = lookup[0, min(age + 1, off_limit) if prev == 0 else 1]
        for action in (1, 2):
            next_state[s, action] = lookup[action, min(age + 1, up) if prev else 1]
        if prev == 0:
            allowed[s, 1:] = age >= minimum_down_hours
            if transition_mode == "mso":
                allowed[s, 2] = False
            factor[s] = (hot_multiplier if age <= hot_hours else
                         warm_multiplier if age <= warm_hours else cold_multiplier)
        else:
            allowed[s, 0] = age >= up and not (transition_mode == "mso" and prev == 2)
    # Tie policy matches the existing solvers, including persistence at MAX.
    preferences = np.array([[0, 1, 2] if a == 0 else
                            [2, 1, 0] if a == 2 and transition_mode == "mso" else
                            [1, 2, 0] for a, age in states])
    row = np.arange(count)
    outputs = np.column_stack([np.zeros(n), np.full(n, minimum_load_mw), cap])
    revenue = (p-c)[:, None]*outputs - b[:, None]*np.array([0, 1, 1])
    revenue[cap < minimum_load_mw, 1:] = -np.inf
    revenue[cap <= minimum_load_mw, 2] = -np.inf
    values = np.zeros((n+1, count))
    values[-1] = [terminal_value_offline_eur if a == 0 else terminal_value_online_eur
                  for a, age in states]
    policy = np.zeros((n, count), dtype=np.int8)
    penalty = factor[:, None]*np.array([0., 1., 1.])
    for t in range(n-1, -1, -1):
        candidate = revenue[t] + values[t+1, next_state] - charge[t]*penalty
        candidate[~allowed] = -np.inf
        if cap[t] < minimum_load_mw:
            candidate[:, 0] = values[t+1, next_state[:, 0]]
        choice = np.argmax(np.take_along_axis(candidate, preferences, axis=1), axis=1)
        action = preferences[row, choice]
        policy[t] = action
        values[t] = candidate[row, action]
    if initial_state is None:
        initial_state = (0, off_limit)
    initial_action, initial_age = initial_state
    if initial_action not in (0, 1, 2) or not isinstance(initial_age, (int, np.integer)) or initial_age < 1:
        raise ValueError("Initial state must be (OFF/MIN/MAX, positive integer duration)")
    initial = lookup[initial_action, min(initial_age, off_limit if initial_action == 0 else up)]
    actions, prior, after_age = np.zeros(n, dtype=int), np.zeros(n, dtype=int), np.zeros(n, dtype=int)
    effective = np.zeros(n)
    s = initial
    for t in range(n):
        prior[t] = states[s][0]
        effective[t] = charge[t]*factor[s]
        actions[t] = policy[t, s]
        s = next_state[s, actions[t]]
        after_age[t] = states[s][1]
    on = (actions > 0).astype(int)
    starts = ((prior == 0) & (on == 1)).astype(int)
    q = outputs[np.arange(n), actions]
    d = pd.DataFrame(dict(action=np.array(["OFF", "ON_MIN", "ON_MAX"])[actions],
                         action_code=actions, duration_after_hour=after_age,
                         online=on, start=starts, shutdown=((prior > 0) & (on == 0)).astype(int),
                         power_mw=q, available_capacity_mw=cap, price_eur_per_mwh=p,
                         marginal_cost_eur_per_mwh=c, no_load_cost_eur_per_hour=b,
                         startup_cost_if_started_eur=effective,
                         revenue_eur=p*q, variable_cost_eur=c*q, online_cost_eur=b*on,
                         startup_cost_eur=effective*starts), index=ix)
    d["profit_eur"] = d.revenue_eur-d.variable_cost_eur-d.online_cost_eur-d.startup_cost_eur
    for field in ["revenue_eur", "variable_cost_eur", "online_cost_eur", "startup_cost_eur", "profit_eur"]:
        d[field+"_per_mw_capacity"] = d[field]/nominal_capacity_mw
    objective = float(d.profit_eur.sum()+values[-1, s])
    np.testing.assert_allclose(objective, values[0, initial], rtol=1e-10, atol=1e-6)
    assert (q >= minimum_load_mw*on-1e-8).all()
    assert (q <= cap*on+1e-8).all()
    return DispatchResult(d, pd.DataFrame(values[:-1], index=ix,
                          columns=[f"{a}_{age}" for a, age in states]),
                          dict(solver="exact_duration_dp", objective_eur=objective,
                               objective_eur_per_mw_capacity=objective/nominal_capacity_mw,
                               final_state=states[s], minimum_up_hours=up,
                               minimum_down_hours=minimum_down_hours, transition_mode=transition_mode))


def optimize_rolling(price, *, lookahead_hours, advance_hours=24, **kwargs):
    """Reoptimize every advance_hours, carrying full action and duration state.

Prices and availability are known perfectly inside each window. This tests
limited foresight, not a forecast error model. The last window ends at year end.
"""
    if not isinstance(lookahead_hours, int) or not isinstance(advance_hours, int) or not 1 <= advance_hours <= lookahead_hours:
        raise ValueError("Require integer 1 <= advance <= lookahead")
    state = kwargs.get("initial_state")
    pieces = []
    for start in range(0, len(price), advance_hours):
        stop = min(start+lookahead_hours, len(price))
        sliced = {k: v.iloc[start:stop] if isinstance(v, pd.Series) else v for k, v in kwargs.items()}
        sliced["initial_state"] = state
        result = optimize_durations(price.iloc[start:stop], **sliced)
        executed = result.dispatch.iloc[:min(advance_hours, len(price)-start)]
        state = (int(executed.action_code.iloc[-1]), int(executed.duration_after_hour.iloc[-1]))
        pieces.append(executed)
    d = pd.concat(pieces)
    return DispatchResult(d, pd.DataFrame(), dict(solver="rolling_exact_duration_dp",
                          lookahead_hours=lookahead_hours, advance_hours=advance_hours,
                          final_state=state, objective_eur=float(d.profit_eur.sum())))
