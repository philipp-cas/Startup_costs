"""Paired, reproducible joint sensitivity; CSV/JSON and figures, no report/Excel.

Run from repository root:
    python -B paper/block_case_study/joint_sensitivity_irsching4_2024.py

256 scrambled Sobol points are an exploratory space-filling design, NOT a
Saltelli design for variance-based Sobol indices. Refinement and structural
comparisons are explicitly selected using the same 2024 data.
"""
import hashlib
import json
import time

import numpy as np
import pandas as pd
from scipy.stats import qmc

from analyze_irsching4_fit import inputs, ROOT, SOURCE
from fixed_parameters import cost_inputs
from duration_optimization import optimize_durations, optimize_rolling
from sensitivity_irsching4_2024 import score

OUTPUT = ROOT / "results" / "joint_sensitivity_irsching4_2024"
SEED = 20240916
BOUNDS = {
    "efficiency_full": [.52, .62], "efficiency_drop": [.05, .15],
    "mso": [.20, .50], "pmax": [.90, 1.00], "cost_adder": [0., 15.],
    "cost_type": ["per_mwh", "per_online_mw_hour"],
    "minimum_up_hours": [1, 3, 6, 9], "minimum_down_hours": [1, 2, 4, 6],
    "startup_hours": [.10, 3.00],
}
DEFAULT = dict(efficiency_full=.60, efficiency_drop=.10, mso=.30, pmax=1.,
               cost_adder=0., cost_type="per_mwh", minimum_up_hours=1,
               minimum_down_hours=1, startup_hours=1.)
PARAMETERS = list(DEFAULT)
STRUCTURES = {
    "direct_year": dict(transition_mode="unrestricted"),
    "mso_year": dict(transition_mode="mso"),
    "warm_mso_6_24": dict(transition_mode="mso", hot_multiplier=.5, warm_multiplier=.75,
                          hot_hours=6, warm_hours=24),
    "warm_mso_2_24": dict(transition_mode="mso", hot_multiplier=.5, warm_multiplier=.75,
                          hot_hours=2, warm_hours=24),
    "warm_mso_12_48": dict(transition_mode="mso", hot_multiplier=.5, warm_multiplier=.75,
                           hot_hours=12, warm_hours=48),
    "mso_24h": dict(transition_mode="mso", lookahead_hours=24),
    "mso_48h": dict(transition_mode="mso", lookahead_hours=48),
    "mso_72h": dict(transition_mode="mso", lookahead_hours=72),
}


def design():
    points = qmc.Sobol(d=9, scramble=True, seed=SEED).random_base2(8)
    rows = []
    for i, point in enumerate(points):
        case = {}
        for j, (name, bounds) in enumerate(BOUNDS.items()):
            if name in ("cost_type", "minimum_up_hours", "minimum_down_hours"):
                case[name] = bounds[int(point[j]*len(bounds))]
            else:
                case[name] = float(bounds[0]+point[j]*(bounds[1]-bounds[0]))
        rows.append(dict(pair_id=f"sobol_{i:03d}", **case))
    return pd.DataFrame(rows)


class Experiment:
    def __init__(self):
        self.saved, self.unit, self.base, self.fuel = inputs()
        self.valid = self.base.valid_for_evaluation.astype(bool)
        self.K = self.unit["nominal_capacity_mw"]
        self.actual = self.base.generation_mw
        assert self.valid.sum() == 5987
        self.source_files = [SOURCE / x for x in ("run_config.json", "dispatch_2024.csv", "cost_inputs_2024.csv")]
        self.code_files = [ROOT / x for x in ("optimization.py", "duration_optimization.py", "fixed_parameters.py",
                           "sensitivity_irsching4_2024.py", "joint_sensitivity_irsching4_2024.py")]
        self.hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in self.source_files+self.code_files}
        self.cache_path = OUTPUT / "cache.json"
        self.cache = json.loads(self.cache_path.read_text()) if self.cache_path.exists() else {}
        if self.cache.get("hashes") != self.hashes:
            self.cache = dict(hashes=self.hashes, runs={})
        self.rows = []
        self.started = time.perf_counter()
        self.new_runs = 0

    def save_cache(self):
        temp = self.cache_path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.cache), encoding="utf-8")
        temp.replace(self.cache_path)

    def solve(self, case, structure, with_startup):
        unit = {**self.unit, "efficiency_full": case["efficiency_full"],
                "efficiency_minimum": case["efficiency_full"]-case["efficiency_drop"],
                "minimum_load_mw": self.K*case["mso"]}
        costs = cost_inputs(self.fuel, unit,
                           {**self.saved["parameters"], "startup_full_load_hours": case["startup_hours"] if with_startup else 0.})
        kw = dict(marginal_cost=costs.marginal_cost_eur_per_mwh,
                  no_load_cost=costs.no_load_cost_eur_per_hour,
                  nominal_capacity_mw=self.K, minimum_load_mw=unit["minimum_load_mw"],
                  startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
                  available_capacity=self.base.available_capacity_mw.clip(upper=self.K*case["pmax"]),
                  minimum_up_hours=int(case["minimum_up_hours"]),
                  minimum_down_hours=int(case["minimum_down_hours"]))
        if case["cost_type"] == "per_mwh":
            kw["marginal_cost"] = kw["marginal_cost"]+case["cost_adder"]
        else:
            kw["no_load_cost"] = kw["no_load_cost"]+case["cost_adder"]*self.K
        model = {**kw, **STRUCTURES[structure]}
        solver = optimize_rolling if "lookahead_hours" in model else optimize_durations
        return solver(self.base.price_eur_per_mwh, **model)

    def pair(self, pair_id, case, stage="global", structure="direct_year"):
        case = {k: case[k].item() if isinstance(case[k], np.generic) else case[k] for k in PARAMETERS}
        for start in (False, True):
            effective = {**case, "startup_hours": case["startup_hours"] if start else 0.}
            key = json.dumps(dict(**effective, structure=structure), sort_keys=True)
            if key not in self.cache["runs"]:
                result = self.solve(case, structure, start)
                metrics = score(self.actual, result.dispatch, self.valid, self.K)
                self.cache["runs"][key] = metrics
                self.new_runs += 1
                if self.new_runs % 20 == 0:
                    self.save_cache()
                    print(f"{self.new_runs} new yearly runs, {time.perf_counter()-self.started:.0f}s; {stage}/{pair_id}", flush=True)
            metrics = self.cache["runs"][key]
            self.rows.append(dict(pair_id=pair_id, stage=stage, structure=structure,
                                  with_startup=start, **case, **metrics))
        if structure.endswith("year") or structure.startswith("warm_"):
            # Same feasible set, nonnegative extra charges: optimized profit cannot rise.
            a, b = self.rows[-2:]
            assert b["profit_eur_per_mw_capacity_full_year"] <= a["profit_eur_per_mw_capacity_full_year"]+1e-6


def paired(rows):
    table = pd.DataFrame(rows)
    keys = ["pair_id", "stage", "structure"]
    metrics = ["mae_mw", "modeled_starts", "modeled_online_hours", "false_online_hours", "false_offline_hours",
               "bias_mw", "starts_same_hour", "profit_eur_per_mw_capacity_full_year", "f1"]
    off = table.loc[~table.with_startup, keys+metrics].rename(columns={k: k+"_without" for k in metrics})
    on = table.loc[table.with_startup, keys+PARAMETERS+metrics].rename(columns={k: k+"_with" for k in metrics})
    out = on.merge(off, on=keys, validate="one_to_one")
    out["delta_mae_mw"] = out.mae_mw_with-out.mae_mw_without
    out["delta_start_count_error"] = abs(out.modeled_starts_with-142)-abs(out.modeled_starts_without-142)
    out["start_count_error_with"] = abs(out.modeled_starts_with-142)
    return out


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    ex = Experiment()
    points = design()
    points.to_csv(OUTPUT / "parameter_design.csv", index=False)
    # Reproduce previous baseline, including full hourly paths and accounting.
    reference = ex.solve(DEFAULT, "direct_year", True)
    np.testing.assert_allclose(reference.dispatch.power_mw, ex.base.power_mw, atol=1e-8)
    np.testing.assert_allclose(reference.dispatch.profit_eur, ex.base.profit_eur, atol=1e-7)
    ex.pair("original", DEFAULT, stage="reference")
    for row in points.to_dict("records"):
        ex.pair(row["pair_id"], row)
    ex.save_cache()
    global_pairs = paired(ex.rows).query("stage == 'global'")
    anchor = global_pairs.sort_values("mae_mw_with").iloc[0]
    anchor_case = {k: anchor[k] for k in PARAMETERS}
    print("Global design complete. Best paired case:", flush=True)
    print(anchor.to_string(), flush=True)
    # Two explicitly conditional grids, not averages across changing parameters.
    for si, s in enumerate([0., .25, .5, 1., 2., 3.]):
        for ci, cost in enumerate([0., 2., 4., 6., 8., 10., 12., 15.]):
            ex.pair(f"cost_{si}_{ci}", {**anchor_case, "startup_hours": s, "cost_adder": cost}, stage="refine_cost")
        for di, down in enumerate([1, 2, 4, 6, 9, 12]):
            ex.pair(f"down_{si}_{di}", {**anchor_case, "startup_hours": s, "minimum_down_hours": down}, stage="refine_down")
    # Spread structural checks across good, middling and poor fits, plus original.
    ordered = global_pairs.sort_values("mae_mw_with")
    selected = ordered.iloc[np.linspace(0, len(ordered)-1, 12).round().astype(int)]
    selected_rows = [dict(pair_id="original", **DEFAULT)] + selected.to_dict("records")
    for row in selected_rows:
        for structure in STRUCTURES:
            ex.pair(row["pair_id"], row, stage="structure", structure=structure)
    ex.save_cache()
    table = pd.DataFrame(ex.rows)
    pairs = paired(ex.rows)
    table.to_csv(OUTPUT / "results.csv", index=False)
    pairs.to_csv(OUTPUT / "paired_results.csv", index=False)
    assert table.n_valid_hours.eq(5987).all()
    assert table.observed_starts.eq(142).all() and table.observed_online_hours.eq(2008).all()
    best = pairs.sort_values("mae_mw_with").iloc[0]
    best_case = {k: best[k] for k in PARAMETERS}
    best_dispatch = ex.solve(best_case, best.structure, True).dispatch
    best_dispatch.assign(generation_mw=ex.actual, valid_for_evaluation=ex.valid).to_csv(
        OUTPUT / "best_dispatch.csv.gz", index_label="timestamp_utc", compression="gzip")
    settings = dict(seed=SEED, design="scrambled Sobol space-filling design, not Sobol variance indices",
                    global_pairs=256, bounds=BOUNDS, structures=STRUCTURES,
                    installed_capacity_mw=ex.K, evaluation_hours=5987, optimization_hours=8784,
                    year=2024, online_threshold_mw=10, hash_sources=ex.hashes,
                    initial_state="OFF; minimum downtime satisfied, cold when duration-dependent costs apply",
                    terminal_policy="Zero continuation values, no forced shutdown; minimum duration truncated at year end",
                    rolling_policy="Reoptimize every 24h with perfect foresight within window; carry complete duration and MIN/MAX state",
                    outage_policy="Capacity below MSO forces OFF, overrides minimum run and shutdown ramp; minimum downtime still applies",
                    affine_costs="Recomputed through nominal full and new minimum load; eta_min = eta_full - efficiency_drop",
                    pmax="Only caps output; nominal K, MSO basis and startup-hour cost basis unchanged",
                    cost_adder="Alternative marginal EUR/MWh OR EUR/(installed MW * ON hour); no double addition; excluded from startup-hour basis",
                    structural_selection="Original plus 12 globally sampled cases spaced by MAE rank; selected after observing outcomes",
                    refinement_anchor=anchor.to_dict(), post_hoc_2024_not_independent_validation=True,
                    ramp_scope="One MSO hour at start/stop, not a continuous MW/h ramp limit",
                    input_observations="Original primary mask fixed; missing generation remains unknown",
                    unique_cached_model_runs=len(ex.cache["runs"]))
    (OUTPUT / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    summary = dict(global_pairs=256, total_comparison_pairs=len(pairs),
                   unique_model_runs=len(ex.cache["runs"]),
                   global_improved_pairs=int((global_pairs.delta_mae_mw < -1e-8).sum()),
                   global_tied_pairs=int((global_pairs.delta_mae_mw.abs() <= 1e-8).sum()),
                   global_median_delta_mae_mw=float(global_pairs.delta_mae_mw.median()),
                   global_best_with=anchor.to_dict(), best_explored_with=best.to_dict(),
                   best_explored_without=pairs.loc[pairs.mae_mw_without.idxmin()].to_dict())
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for p in ex.source_files:
        assert hashlib.sha256(p.read_bytes()).hexdigest() == ex.hashes[str(p.relative_to(ROOT))]
    print(json.dumps(summary, indent=2), flush=True)
    from plot_joint_sensitivity_irsching4_2024 import main as plot
    plot()


if __name__ == "__main__":
    main()
