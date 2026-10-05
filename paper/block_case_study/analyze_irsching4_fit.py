"""Exploratory diagnostics; unchanged evaluation mask, never overwrites the reference.

Parameter comparisons on previously inspected 2024 data are not independent validation.
"""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from optimization import optimize_dispatch
from fixed_parameters import cost_inputs
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "results" / "fixed_parameters_2024"
OUTPUT = ROOT / "results" / "fit_diagnostics_irsching4_2024"
UID = "11WD2IRG4000061X"


def inputs():
    saved = json.loads((SOURCE / "run_config.json").read_text(encoding="utf-8"))
    unit = next(u for u in saved["resolved_units"] if u["unit_id"] == UID)
    d = pd.read_csv(SOURCE / "dispatch_2024.csv")
    d = d.loc[d.unit_id.eq(UID) & d.variant.eq("with_startup")].copy()
    d.index = pd.to_datetime(d.timestamp_utc, utc=True)
    d = d.sort_index()
    fuel = pd.read_csv(SOURCE / "cost_inputs_2024.csv")
    fuel = fuel.loc[fuel.unit_id.eq(UID)].copy()
    fuel.index = pd.to_datetime(fuel.timestamp_utc, utc=True)
    fuel = fuel.sort_index().thermal_cost_eur_per_mwh
    assert d.index.equals(fuel.index) and len(d) == 8784
    return saved, unit, d, fuel


def scenarios():
    rows = []
    def add(mode, eta=.6, mso=.3, start=1., markup=0.):
        row = dict(mode=mode, efficiency_full=eta, efficiency_minimum=round(eta-.1, 4),
                   mso=mso, startup_hours=start, operating_markup_eur_per_mwh=markup)
        row["scenario"] = f"{mode}_eta{eta:.2f}_mso{mso:.2f}_s{start:.2f}_adder{markup:.0f}"
        if row not in rows:
            rows.append(row)
    for mode in ["unrestricted", "mso"]:
        for eta in [.6, .58, .56, .54, .52]:
            for start in [0., .25, .5, .75, 1.]:
                add(mode, eta=eta, start=start)
        for markup in [5., 10., 20., 30., 40.]:
            for start in [0., .25, .5, 1.]:
                add(mode, start=start, markup=markup)
        for mso in [.2, .4, .5]:
            for start in [.25, .5, 1.]:
                add(mode, mso=mso, start=start)
    return rows


def paired_error_breakdown(base, ramp, actual, valid):
    a, b = base.power_mw, ramp.power_mw
    delta = (b-actual).abs() - (a-actual).abs()
    masks = {"additional_online": a.lt(10) & b.ge(10), "additional_offline": a.ge(10) & b.lt(10),
             "both_online_lower_output": a.ge(10) & b.ge(10) & b.lt(a-1e-6),
             "both_online_higher_output": a.ge(10) & b.ge(10) & b.gt(a+1e-6),
             "unchanged": a.sub(b).abs().lt(1e-6)}
    rows = []
    for name, mask in masks.items():
        keep = mask & valid
        rows.append(dict(category=name, hours=int(keep.sum()), observed_off_hours=int((keep & actual.lt(10)).sum()),
                         delta_mae_mw=float(delta.loc[keep].sum()/valid.sum())))
    assert sum(r["hours"] for r in rows) == valid.sum()
    np.testing.assert_allclose(sum(r["delta_mae_mw"] for r in rows), delta.loc[valid].mean())
    return pd.DataFrame(rows)


def main():
    saved, unit, base, fuel = inputs()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    valid = base.valid_for_evaluation.astype(bool)
    actual = base.generation_mw
    h1 = valid & (base.index < pd.Timestamp("2024-07-01", tz="UTC"))
    h2 = valid & ~h1
    original = saved["parameters"]
    source_files = [SOURCE / "dispatch_2024.csv", SOURCE / "cost_inputs_2024.csv", SOURCE / "run_config.json",
                    ROOT / "optimization.py", ROOT / "ramp_optimization.py", ROOT / "fixed_parameters.py"]
    fingerprint = hashlib.sha256(b"".join(p.read_bytes() for p in source_files)).hexdigest()
    cache_file = OUTPUT / "cache.json"
    cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}
    if cache.get("fingerprint") != fingerprint:
        cache = {"fingerprint": fingerprint, "rows": {}, "monthly": {}}
    powers_file = OUTPUT / "power_paths.npz"
    powers = dict(np.load(powers_file)) if powers_file.exists() and cache["rows"] else {}
    cases = scenarios()
    for number, case in enumerate(cases, 1):
        key = case["scenario"]
        if key in cache["rows"] and key in powers:
            continue
        this_unit = {**unit, "minimum_load_mw": case["mso"] * unit["nominal_capacity_mw"],
                     "efficiency_full": case["efficiency_full"], "efficiency_minimum": case["efficiency_minimum"]}
        cfg = {**original, "startup_full_load_hours": case["startup_hours"]}
        costs = cost_inputs(fuel, this_unit, cfg)
        kwargs = dict(marginal_cost=costs.marginal_cost_eur_per_mwh + case["operating_markup_eur_per_mwh"],
                      no_load_cost=costs.no_load_cost_eur_per_hour,
                      nominal_capacity_mw=unit["nominal_capacity_mw"], minimum_load_mw=this_unit["minimum_load_mw"],
                      startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
                      available_capacity=base.available_capacity_mw, initial_online=original["initial_online"])
        if case["mode"] == "unrestricted":
            result = optimize_dispatch(base.price_eur_per_mwh, **kwargs)
        else:
            result = optimize_mso_transitions(base.price_eur_per_mwh, **kwargs)
        dispatch = result.dispatch
        row = {**case, **score(actual, dispatch, valid, unit["nominal_capacity_mw"])}
        for label, mask in [("h1", h1), ("h2", h2)]:
            metrics = score(actual, dispatch, mask, unit["nominal_capacity_mw"])
            for field in ["n_valid_hours", "mae_mw", "bias_mw", "modeled_online_hours", "observed_online_hours", "modeled_starts", "observed_starts"]:
                row[label + "_" + field] = metrics[field]
        cache["rows"][key] = row
        powers[key] = dispatch.power_mw.to_numpy()
        cache["monthly"][key] = [dict(scenario=key, month=int(month), n=len(group), mae_mw=float(group.mean()))
                                    for month, group in (dispatch.power_mw-actual).abs().loc[valid].groupby(base.index[valid].month)]
        if key == "unrestricted_eta0.60_mso0.30_s1.00_adder0":
            np.testing.assert_allclose(dispatch.power_mw, base.power_mw)
            np.testing.assert_allclose(dispatch.profit_eur, base.profit_eur, rtol=1e-10, atol=1e-7)
        if number % 10 == 0 or number == len(cases):
            print(f"{number}/{len(cases)}: {key}, MAE={row['mae_mw']:.2f}, ON={row['modeled_online_hours']}, starts={row['modeled_starts']}", flush=True)
            cache_file.write_text(json.dumps(cache), encoding="utf-8")
            np.savez_compressed(powers_file, **powers)
    table = pd.DataFrame([cache["rows"][c["scenario"]] for c in cases])
    assert table.n_valid_hours.eq(5987).all()
    table.to_csv(OUTPUT / "parameter_results.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame([r for c in cases for r in cache["monthly"][c["scenario"]]]).to_csv(OUTPUT / "monthly_mae.csv", index=False)
    cache_file.write_text(json.dumps(cache), encoding="utf-8")
    np.savez_compressed(powers_file, **powers)
    (OUTPUT / "settings.json").write_text(json.dumps({
        "source_fingerprint": fingerprint, "online_threshold_mw": 10, "same_primary_mask": True,
        "marginal_markup_excluded_from_startup_charge": True,
        "efficiency_minimum_equals_full_minus_10_percentage_points": True,
        "full_year_perfect_foresight": True, "post_hoc_analysis": True,
        "h1_h2_comparison": "Temporal stability only: 2024 was already inspected. Not an untouched validation set.",
        "scenarios": cases}, indent=2), encoding="utf-8")
    ramp_power = powers["mso_eta0.60_mso0.30_s1.00_adder0"]
    paired_error_breakdown(base, pd.DataFrame({"power_mw": ramp_power}, index=base.index), actual, valid).to_csv(
        OUTPUT / "ramp_error_change.csv", index=False)
    print("Lowest annual MAE:")
    print(table.sort_values("mae_mw")[["scenario", "mae_mw", "modeled_online_hours", "modeled_starts", "h1_mae_mw", "h2_mae_mw"]].head(12).to_string(index=False))
    print("Lowest H1 MAE:")
    print(table.sort_values("h1_mae_mw")[["scenario", "mae_mw", "h1_mae_mw", "h2_mae_mw"]].head(5).to_string(index=False))


if __name__ == "__main__":
    main()
