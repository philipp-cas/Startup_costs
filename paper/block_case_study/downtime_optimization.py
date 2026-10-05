"""Start charges depend on modeled offline duration, never observed generation."""
import numpy as np
import pandas as pd

from optimization import DispatchResult, optimize_dispatch


def optimize_downtime_startup(price, *, hot_multiplier=.25, warm_multiplier=.5,
                              cold_multiplier=1., hot_hours=6, warm_hours=24,
                              transition_mode="unrestricted", initial_offline_hours=None, **kwargs):
    if transition_mode not in ("unrestricted", "mso"):
        raise ValueError("Unknown transition mode")
    factors = [hot_multiplier, warm_multiplier, cold_multiplier]
    if not np.isfinite(factors).all() or not 0 <= hot_multiplier <= warm_multiplier <= cold_multiplier:
        raise ValueError("Require finite nonnegative hot <= warm <= cold start multipliers")
    if not isinstance(hot_hours, int) or not isinstance(warm_hours, int) or not 0 <= hot_hours <= warm_hours:
        raise ValueError("Offline thresholds must be ordered nonnegative integer hours")
    reference = optimize_dispatch(price, **kwargs)
    if reference.summary["step_hours"] != 1.:
        raise ValueError("Offline-duration states currently require hourly intervals")
    d = reference.dispatch.copy()
    nominal, minimum = reference.summary["nominal_capacity_mw"], kwargs["minimum_load_mw"]
    cap = d.available_capacity_mw.to_numpy()
    n = len(d)
    limit = warm_hours + 1
    ages = np.arange(1, limit + 1)
    multipliers = np.where(ages <= hot_hours, hot_multiplier,
                           np.where(ages <= warm_hours, warm_multiplier, cold_multiplier))
    outputs = np.column_stack([np.zeros(n), np.full(n, minimum), cap])
    returns = ((d.price_eur_per_mwh-d.marginal_cost_eur_per_mwh).to_numpy()[:,None]*outputs
               - d.no_load_cost_eur_per_hour.to_numpy()[:,None]*np.array([0,1,1]))
    returns[cap < minimum,1:] = -np.inf
    returns[cap <= minimum,2] = -np.inf
    base_charge = d.startup_cost_if_started_eur.to_numpy()
    value = np.zeros((n+1,limit+2))
    value[-1,:limit] = kwargs.get("terminal_value_offline_eur",0.)
    value[-1,limit:] = kwargs.get("terminal_value_online_eur",0.)
    policy = np.zeros((n,limit+2),dtype=np.int8)
    next_age = np.minimum(np.arange(limit)+1,limit-1)
    for t in range(n-1,-1,-1):
        candidates = np.empty((limit,3))
        candidates[:,0] = value[t+1,next_age]
        candidates[:,1:] = returns[t,1:] + value[t+1,limit:] - base_charge[t]*multipliers[:,None]
        if transition_mode == "mso":
            candidates[:,2] = -np.inf
        choices = np.argmax(candidates,axis=1)
        policy[t,:limit] = choices
        value[t,:limit] = candidates[np.arange(limit),choices]
        for state in [limit,limit+1]:
            candidate = returns[t] + value[t+1,[0,limit,limit+1]]
            if transition_mode == "mso" and state == limit+1 and cap[t] >= minimum:
                candidate[0] = -np.inf
            preference = [2,1,0] if transition_mode == "mso" and state == limit+1 else [1,2,0]
            action = preference[int(np.argmax(candidate[preference]))]
            policy[t,state], value[t,state] = action,candidate[action]
    if initial_offline_hours is None:
        initial_offline_hours = limit
    if not isinstance(initial_offline_hours,int) or initial_offline_hours < 1:
        raise ValueError("Initial offline duration must be a positive integer")
    initial = limit if reference.summary["initial_online"] else min(initial_offline_hours,limit)-1
    actions = np.zeros(n,dtype=np.int8)
    age_before = np.zeros(n,dtype=int)
    previous_on = np.zeros(n,dtype=np.int8)
    prev = initial
    for t in range(n):
        previous_on[t] = prev >= limit
        age_before[t] = prev+1 if prev < limit else 0
        actions[t] = policy[t,prev]
        if actions[t] == 0:
            prev = min(prev+1,limit-1) if prev < limit else 0
        else:
            prev = limit+int(actions[t])-1
    online = (actions>0).astype(int)
    starts = (previous_on==0)&(online==1)
    effective_multiplier = np.where(previous_on==0,multipliers[np.maximum(age_before-1,0)],0.)
    d["action"] = np.array(["OFF","ON_MIN","ON_MAX"])[actions]
    d["online"], d["start"] = online, starts.astype(int)
    d["shutdown"] = ((previous_on==1)&(online==0)).astype(int)
    d["power_mw"] = outputs[np.arange(n),actions]
    d["offline_hours_before_decision_capped"] = age_before
    d["startup_multiplier"] = effective_multiplier
    d["startup_cost_if_started_eur"] = base_charge*effective_multiplier
    d["startup_cost_eur_per_mw"] = d.startup_cost_if_started_eur/nominal
    d["revenue_eur"] = d.price_eur_per_mwh*d.power_mw
    d["variable_cost_eur"] = d.marginal_cost_eur_per_mwh*d.power_mw
    d["online_cost_eur"] = d.no_load_cost_eur_per_hour*online
    d["startup_cost_eur"] = d.startup_cost_if_started_eur*starts
    d["profit_eur"] = d.revenue_eur-d.variable_cost_eur-d.online_cost_eur-d.startup_cost_eur
    for field in ["revenue_eur","variable_cost_eur","online_cost_eur","startup_cost_eur","profit_eur"]:
        d[field+"_per_mw_capacity"] = d[field]/nominal
    terminal = float(value[-1,prev])
    objective = float(d.profit_eur.sum()+terminal)
    np.testing.assert_allclose(objective,value[0,initial],rtol=1e-10,atol=1e-6)
    assert (d.power_mw >= minimum*d.online-1e-8).all()
    assert (d.power_mw <= d.available_capacity_mw*d.online+1e-8).all()
    summary = {**reference.summary,"solver":"exact_downtime_state_dp","transition_mode":transition_mode,
               "objective_eur":objective,"operating_horizon_profit_eur":float(d.profit_eur.sum()),
               "terminal_value_eur":terminal,"objective_eur_per_mw_capacity":objective/nominal,
               "operating_horizon_profit_eur_per_mw_capacity":float(d.profit_eur.sum()/nominal),
               "terminal_value_eur_per_mw_capacity":terminal/nominal,
               "generation_mwh":float(d.power_mw.sum()),"online_hours":int(online.sum()),
               "starts":int(starts.sum()),"shutdowns":int(d.shutdown.sum()),"final_online":int(online[-1]),
               "startup_cost_mode":"endogenous_offline_duration",
               "startup_cost_eur_per_mw":None,"startup_cost_eur_per_start":None,
               "startup_cost_eur_per_mw_min":float(d.startup_cost_eur_per_mw.min()),
               "startup_cost_eur_per_mw_max":float(d.startup_cost_eur_per_mw.max()),
               "startup_cost_eur_per_mw_mean":float(d.startup_cost_eur_per_mw.mean()),
               "hot_multiplier":hot_multiplier,"warm_multiplier":warm_multiplier,"cold_multiplier":cold_multiplier,
               "hot_hours":hot_hours,"warm_hours":warm_hours,"initial_offline_hours":initial_offline_hours}
    columns = [f"OFF_{a}h" for a in ages]+["ON_MIN","ON_MAX"]
    return DispatchResult(d,pd.DataFrame(value[:-1],index=d.index,columns=columns),summary)
