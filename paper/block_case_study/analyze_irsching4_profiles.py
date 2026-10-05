"""Exploratory profile variants, using the already inspected 2024 transition shapes."""
import json
import numpy as np
import pandas as pd

from analyze_irsching4_fit import inputs, OUTPUT
from fixed_parameters import cost_inputs
from profile_optimization import optimize_phase_profiles
from sensitivity_irsching4_2024 import score


def main():
    saved, unit, base, fuel = inputs()
    valid, actual = base.valid_for_evaluation.astype(bool), base.generation_mw
    h1 = valid & (base.index < pd.Timestamp("2024-07-01", tz="UTC"))
    h2 = valid & ~h1
    OUTPUT.mkdir(parents=True, exist_ok=True)
    rows, powers, monthly = [], {}, []
    profiles = {"profile_1h": ((.15,), (.15,)), "profile_2h": ((.15,.75), (.75,.15))}
    for mode, (up, down) in profiles.items():
        for markup in [0., 5., 10.]:
            for startup in [0., .25, .5, 1.]:
                costs = cost_inputs(fuel, unit, {**saved["parameters"], "startup_full_load_hours": startup})
                result = optimize_phase_profiles(base.price_eur_per_mwh, start_profile=up, stop_profile=down,
                    marginal_cost=costs.marginal_cost_eur_per_mwh + markup,
                    no_load_cost=costs.no_load_cost_eur_per_hour,
                    nominal_capacity_mw=unit["nominal_capacity_mw"], minimum_load_mw=unit["minimum_load_mw"],
                    startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
                    available_capacity=base.available_capacity_mw, initial_online=0)
                key = f"{mode}_eta0.60_mso0.30_s{startup:.2f}_adder{markup:.0f}"
                row = dict(scenario=key, mode=mode, efficiency_full=.6, efficiency_minimum=.5,
                           mso=.3, startup_hours=startup, operating_markup_eur_per_mwh=markup,
                           **score(actual, result.dispatch, valid, unit["nominal_capacity_mw"]))
                for label, mask in [("h1", h1), ("h2", h2)]:
                    metrics = score(actual, result.dispatch, mask, unit["nominal_capacity_mw"])
                    for field in ["n_valid_hours", "mae_mw", "bias_mw", "modeled_online_hours", "observed_online_hours", "modeled_starts", "observed_starts"]:
                        row[label + "_" + field] = metrics[field]
                rows.append(row)
                powers[key] = result.dispatch.power_mw.to_numpy()
                monthly.extend(dict(scenario=key, month=int(m), n=len(g), mae_mw=float(g.mean()))
                               for m,g in (result.dispatch.power_mw-actual).abs().loc[valid].groupby(base.index[valid].month))
                print(f"{key}: MAE={row['mae_mw']:.2f}, ON={row['modeled_online_hours']}, starts={row['modeled_starts']}", flush=True)
    pd.DataFrame(rows).to_csv(OUTPUT / "profile_results.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(monthly).to_csv(OUTPUT / "profile_monthly_mae.csv", index=False)
    np.savez_compressed(OUTPUT / "profile_power_paths.npz", **powers)
    (OUTPUT / "profile_settings.json").write_text(json.dumps({
        "profiles": profiles, "hourly_profile_fractions": True,
        "shape_informed_by_observed_2024_data": True, "affine_costs_extrapolated_below_mso": True,
        "no_engineering_startup_fuel_curve_available": True,
        "shutdown_from_stable_mso_skips_higher_profile_levels": True,
        "technical_unavailability_below_mso_forces_off": True,
        "startup_charge_separate_from_operating_cost_and_lost_profit": True,
        "operating_markup_excluded_from_startup_charge": True,
        "same_primary_mask_and_perfect_foresight_as_reference": True}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
