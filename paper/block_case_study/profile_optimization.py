"""Exploratory hourly startup/shutdown phase profiles with sub-MSO averages.

Affine costs are extrapolated to transitional output below MSO; these are
explicit modeling assumptions, not measured startup heat-consumption curves.
"""
import numpy as np
import pandas as pd

from optimization import DispatchResult, optimize_dispatch


def profile_definition(start_profile, stop_profile, mso_fraction):
    if (not start_profile or not stop_profile or
            any(not 0 < f <= 1 for f in (*start_profile, *stop_profile))):
        raise ValueError("Profiles require positive fractions no greater than one")
    if any(a > b for a, b in zip(start_profile, start_profile[1:])) or any(a < b for a, b in zip(stop_profile, stop_profile[1:])):
        raise ValueError("Startup must increase and shutdown must decrease")
    names = ["OFF", "ON_MIN", "ON_MAX"] + [f"START_{i+1}" for i in range(len(start_profile))] + [f"STOP_{i+1}" for i in range(len(stop_profile))]
    frac = [0., mso_fraction, 1., *start_profile, *stop_profile]
    allowed = np.zeros((len(names), len(names)), dtype=bool)
    first_start, first_stop = 3, 3 + len(start_profile)
    allowed[0, [0, first_start]] = True
    allowed[1, [1, 2]] = True
    allowed[2, [1, 2, first_stop]] = True
    # Shutdown from minimum load skips higher shutdown-profile levels.
    eligible = [i for i, f in enumerate(stop_profile) if f <= mso_fraction]
    if not eligible:
        raise ValueError("Shutdown profile must include a level at or below MSO")
    allowed[1, first_stop + eligible[0]] = True
    for state in range(first_start, first_stop - 1):
        allowed[state, state + 1] = True
    allowed[first_stop - 1, [1, 2]] = True
    for state in range(first_stop, len(names) - 1):
        allowed[state, state + 1] = True
    allowed[-1, 0] = True
    return names, np.array(frac), allowed


def optimize_phase_profiles(price, *, start_profile=(.15, .75), stop_profile=(.75, .15), **kwargs):
    reference = optimize_dispatch(price, **kwargs)
    d = reference.dispatch.copy()
    nominal = reference.summary["nominal_capacity_mw"]
    minimum = kwargs["minimum_load_mw"]
    dt = reference.summary["step_hours"]
    names, fractions, allowed = profile_definition(start_profile, stop_profile, minimum / nominal)
    cap = d.available_capacity_mw.to_numpy()
    n, k = len(d), len(names)
    output = np.minimum(nominal * fractions[None, :], cap[:, None])
    on = np.arange(k) > 0
    returns = ((d.price_eur_per_mwh - d.marginal_cost_eur_per_mwh).to_numpy()[:, None] * output
               - d.no_load_cost_eur_per_hour.to_numpy()[:, None] * on) * dt
    returns[cap < minimum, 1:] = -np.inf
    returns[cap <= minimum, 2] = -np.inf
    value = np.zeros((n + 1, k))
    value[-1] = np.where(on, kwargs.get("terminal_value_online_eur", 0.), kwargs.get("terminal_value_offline_eur", 0.))
    policy = np.zeros((n, k), dtype=np.int8)
    starts_cost = d.startup_cost_if_started_eur.to_numpy()
    for t in range(n - 1, -1, -1):
        links = allowed.copy()
        if cap[t] < minimum:
            links[:, 0] = True  # forced unavailability aborts every operating phase
        for prev in range(k):
            candidate = returns[t] + value[t + 1] - starts_cost[t] * ((prev == 0) & on)
            candidate[~links[prev]] = -np.inf
            preference = [prev] + [s for s in range(k) if s != prev]
            state = preference[int(np.argmax(candidate[preference]))]
            policy[t, prev], value[t, prev] = state, candidate[state]
    initial = reference.summary["initial_online"]  # initial ON interpreted as stable MSO
    state, previous = np.zeros(n, dtype=np.int8), np.zeros(n, dtype=np.int8)
    prev = initial
    for t in range(n):
        previous[t] = prev
        state[t] = policy[t, prev]
        prev = int(state[t])
    online = on[state].astype(int)
    d["action"] = np.array(names)[state]
    d["online"] = online
    d["start"] = ((previous == 0) & (online == 1)).astype(int)
    d["shutdown"] = ((previous > 0) & (online == 0)).astype(int)
    d["power_mw"] = output[np.arange(n), state]
    d["revenue_eur"] = d.price_eur_per_mwh * d.power_mw * dt
    d["variable_cost_eur"] = d.marginal_cost_eur_per_mwh * d.power_mw * dt
    d["online_cost_eur"] = d.no_load_cost_eur_per_hour * online * dt
    d["startup_cost_eur"] = d.startup_cost_if_started_eur * d.start
    d["profit_eur"] = d.revenue_eur - d.variable_cost_eur - d.online_cost_eur - d.startup_cost_eur
    for field in ["revenue_eur", "variable_cost_eur", "online_cost_eur", "startup_cost_eur", "profit_eur"]:
        d[field + "_per_mw_capacity"] = d[field] / nominal
    terminal = float(value[-1, state[-1]])
    objective = float(d.profit_eur.sum() + terminal)
    np.testing.assert_allclose(objective, value[0, initial], rtol=1e-10, atol=1e-6)
    assert (d.power_mw <= d.available_capacity_mw + 1e-8).all()
    assert (allowed[previous, state] | (cap < minimum)).all()
    stable = np.isin(state, [1, 2])
    assert (d.power_mw.to_numpy()[stable] >= minimum - 1e-8).all()
    summary = {**reference.summary, "solver": "exact_finite_state_profile_dp", "start_profile": start_profile,
               "stop_profile": stop_profile, "objective_eur": objective,
               "operating_horizon_profit_eur": float(d.profit_eur.sum()), "terminal_value_eur": terminal,
               "objective_eur_per_mw_capacity": objective/nominal,
               "operating_horizon_profit_eur_per_mw_capacity": float(d.profit_eur.sum()/nominal),
               "terminal_value_eur_per_mw_capacity": terminal/nominal,
               "generation_mwh": float(d.power_mw.sum()*dt), "online_hours": float(online.sum()*dt),
               "starts": int(d.start.sum()), "shutdowns": int(d.shutdown.sum()), "final_online": int(online[-1])}
    return DispatchResult(d, pd.DataFrame(value[:-1], index=d.index, columns=names), summary)
