"""Resolve common prescribed parameters and price-dependent start costs; no fitting."""

import numpy as np
import pandas as pd

from optimization import affine_costs_from_efficiencies


def resolve_units(config: dict) -> list[dict]:
    full, minimum = config["efficiency_full"], config["efficiency_minimum"]
    fraction = config["minimum_load_fraction"]
    if not np.isfinite([full, minimum, fraction, config["startup_full_load_hours"],
                        config["variable_om_eur_per_mwh"]]).all():
        raise ValueError("All common parameters must be finite.")
    if not 0 < minimum <= full <= 1 or not 0 < fraction < 1:
        raise ValueError("Require 0 < eta_min <= eta_full <= 1 and 0 < MSO fraction < 1.")
    if config["startup_full_load_hours"] <= 0 or config["variable_om_eur_per_mwh"] < 0:
        raise ValueError("Startup full-load hours must be positive; variable O&M nonnegative.")
    if config["initial_online"] not in (0, 1):
        raise ValueError("initial_online must be binary.")
    units = []
    for unit in config["units"]:
        nominal = unit["nominal_capacity_mw"]
        if not np.isfinite(nominal) or nominal <= 0:
            raise ValueError("Installed capacities must be positive and finite.")
        units.append({**unit, "minimum_load_mw": fraction * nominal,
                      "efficiency_full": full, "efficiency_minimum": minimum})
    if not units or len({u["unit_id"] for u in units}) != len(units):
        raise ValueError("Require a nonempty, unique unit list.")
    return units


def cost_inputs(thermal_cost: pd.Series, unit: dict, config: dict) -> pd.DataFrame:
    costs = affine_costs_from_efficiencies(thermal_cost,
        nominal_capacity_mw=unit["nominal_capacity_mw"], minimum_load_mw=unit["minimum_load_mw"],
        efficiency_full=unit["efficiency_full"], efficiency_minimum=unit["efficiency_minimum"],
        variable_om_eur_per_mwh=config["variable_om_eur_per_mwh"])
    # One full-load hour is a start charge, not an extra dispatch hour or model period.
    costs["prescribed_startup_cost_eur"] = costs.full_load_cost_eur_per_hour * config["startup_full_load_hours"]
    costs["prescribed_startup_cost_eur_per_mw"] = costs.prescribed_startup_cost_eur / unit["nominal_capacity_mw"]
    return costs
