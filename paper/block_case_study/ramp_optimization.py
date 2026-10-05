"""Finite-state transition variants, not a continuous MW/hour ramp model.

Startup requires one complete MSO interval. Optionally shutdown does too.
Technical unavailability below MSO permits a forced direct shutdown.
"""
import numpy as np
import pandas as pd

from optimization import DispatchResult, optimize_dispatch


def optimize_mso_transitions(price, *, mode="startup_shutdown_mso", **kwargs):
    if mode not in ("startup_mso", "startup_shutdown_mso"):
        raise ValueError("Unknown transition mode")
    # Reuse validated inputs and accounting fields from the unrestricted solver.
    reference = optimize_dispatch(price, **kwargs)
    d = reference.dispatch.copy()
    dt = reference.summary["step_hours"]
    nominal = reference.summary["nominal_capacity_mw"]
    minimum = kwargs["minimum_load_mw"]
    cap = d.available_capacity_mw.to_numpy()
    n = len(d)
    outputs = np.column_stack([np.zeros(n), np.full(n, minimum), cap])
    online = np.array([0, 1, 1])
    returns = ((d.price_eur_per_mwh - d.marginal_cost_eur_per_mwh).to_numpy()[:, None]
               * outputs - d.no_load_cost_eur_per_hour.to_numpy()[:, None] * online) * dt
    returns[cap < minimum, 1:] = -np.inf
    # When available maximum equals minimum, use the canonical MSO state.
    returns[cap <= minimum, 2] = -np.inf
    value = np.zeros((n + 1, 3))
    end_off = kwargs.get("terminal_value_offline_eur", 0.0)
    end_on = kwargs.get("terminal_value_online_eur", 0.0)
    value[-1] = [end_off, end_on, end_on]
    policy = np.zeros((n, 3), dtype=np.int8)
    starts_cost = d.startup_cost_if_started_eur.to_numpy()
    for t in range(n - 1, -1, -1):
        for prev in range(3):
            candidates = returns[t] + value[t + 1] - starts_cost[t] * ((prev == 0) & (online == 1))
            if prev == 0:
                candidates[2] = -np.inf
            if prev == 2 and mode == "startup_shutdown_mso" and cap[t] >= minimum:
                candidates[0] = -np.inf
            preference = [prev] + [s for s in range(3) if s != prev]
            action = preference[int(np.argmax(candidates[preference]))]
            policy[t, prev] = action
            value[t, prev] = candidates[action]
    # An initially online plant is interpreted as initially at MSO.
    initial = reference.summary["initial_online"]
    states, previous = np.zeros(n, dtype=np.int8), np.zeros(n, dtype=np.int8)
    prev = initial
    for t in range(n):
        previous[t] = prev
        states[t] = policy[t, prev]
        prev = int(states[t])
    on = online[states]
    d["action"] = np.array(["OFF", "ON_MIN", "ON_MAX"])[states]
    d["online"] = on
    d["start"] = ((previous == 0) & (on == 1)).astype(int)
    d["shutdown"] = ((previous > 0) & (on == 0)).astype(int)
    d["power_mw"] = outputs[np.arange(n), states]
    d["revenue_eur"] = d.price_eur_per_mwh * d.power_mw * dt
    d["variable_cost_eur"] = d.marginal_cost_eur_per_mwh * d.power_mw * dt
    d["online_cost_eur"] = d.no_load_cost_eur_per_hour * on * dt
    d["startup_cost_eur"] = d.startup_cost_if_started_eur * d.start
    d["profit_eur"] = d.revenue_eur - d.variable_cost_eur - d.online_cost_eur - d.startup_cost_eur
    for column in ["revenue_eur", "variable_cost_eur", "online_cost_eur", "startup_cost_eur", "profit_eur"]:
        d[column + "_per_mw_capacity"] = d[column] / nominal
    terminal = float(value[-1, states[-1]])
    objective = float(d.profit_eur.sum() + terminal)
    np.testing.assert_allclose(objective, value[0, initial], rtol=1e-10, atol=1e-6)
    assert objective <= reference.summary["objective_eur"] + 1e-5
    assert (d.power_mw >= minimum * d.online - 1e-8).all()
    assert (d.power_mw <= cap * d.online + 1e-8).all()
    assert not ((previous == 0) & (states == 2)).any()
    forced = (previous == 2) & (states == 0) & (cap < minimum)
    if mode == "startup_shutdown_mso":
        assert not ((previous == 2) & (states == 0) & ~forced).any()
    summary = {**reference.summary, "solver": "exact_three_state_transition_dp", "transition_mode": mode,
               "objective_eur": objective, "operating_horizon_profit_eur": float(d.profit_eur.sum()),
               "terminal_value_eur": terminal, "objective_eur_per_mw_capacity": objective / nominal,
               "operating_horizon_profit_eur_per_mw_capacity": float(d.profit_eur.sum() / nominal),
               "terminal_value_eur_per_mw_capacity": terminal / nominal,
               "generation_mwh": float(d.power_mw.sum() * dt), "online_hours": float(on.sum() * dt),
               "starts": int(d.start.sum()), "shutdowns": int(d.shutdown.sum()),
               "final_online": int(on[-1]), "forced_direct_shutdowns": int(forced.sum())}
    values = pd.DataFrame(value[:-1], index=d.index, columns=[
        "value_if_previously_offline_eur", "value_if_previously_at_mso_eur", "value_if_previously_at_maximum_eur"])
    return DispatchResult(d, values, summary)
