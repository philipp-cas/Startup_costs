"""Small adaptive online-cost sweep; fixed technical parameters, JPG outputs."""
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fixed_parameters import cost_inputs
from observations import INDEX_2024
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT/"results/fixed_parameters_2024"
OUTPUT = ROOT/"results/online_adder_transfer_2024"
CORE = [0., 3., 6., 9., 12.]
I4 = "11WD2IRG4000061X"


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    files = [SOURCE/n for n in ["run_config.json", "dispatch_2024.csv", "cost_inputs_2024.csv"]]
    files += [ROOT/n for n in ["optimization.py", "ramp_optimization.py", "fixed_parameters.py", "sensitivity_irsching4_2024.py"]]
    hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    config = json.loads(files[0].read_text())
    raw = pd.read_csv(files[1])
    raw = raw.loc[raw.variant.eq("with_startup")].copy()
    raw["timestamp_utc"] = pd.to_datetime(raw.timestamp_utc, utc=True)
    fuel_table = pd.read_csv(files[2])
    fuel_table["timestamp_utc"] = pd.to_datetime(fuel_table.timestamp_utc, utc=True)
    grid_dir = ROOT/"results/heatmaps_mso_startup_2024"
    previous_settings = json.loads((grid_dir/"settings.json").read_text())
    for p, h in hashes.items():
        assert previous_settings["source_sha256"][p] == h
    old = pd.read_csv(grid_dir/"metrics.csv")
    old = old.loc[old.mso_percent.eq(30) & old.startup_hours.eq(.5)]
    cache_path = OUTPUT/"cache.json"
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    if cache.get("source_sha256") != hashes:
        cache = dict(source_sha256=hashes, results={})
    def key(uid, adder):
        return f"{uid}:{adder:g}"
    for row in old.to_dict("records"):
        row["origin"] = "existing_heatmap"
        cache["results"][key(row["unit_id"], row["online_adder"])] = row
    extra = pd.read_csv(ROOT/"results/additional_parameters_irsching4_2024/results.csv")
    extra = extra.loc[extra.family.eq("online_cost") & extra["mode"].eq("mso") & extra.startup_hours.eq(.5)]
    # Confirm older Irsching results use the same baseline before reusing its extra points.
    for adder in [0., 6.]:
        np.testing.assert_allclose(extra.loc[extra.online_adder.eq(adder), "mae_mw"].item(),
                                   cache["results"][key(I4, adder)]["mae_mw"])
    u4 = next(u for u in config["resolved_units"] if u["unit_id"] == I4)
    for row in extra.to_dict("records"):
        row.update(unit_id=I4, unit_name=u4["name"], nominal_capacity_mw=u4["nominal_capacity_mw"],
                   mso_percent=30, origin="existing_irsching_sensitivity")
        cache["results"].setdefault(key(I4, row["online_adder"]), row)
    selected = set()
    new_runs = 0
    decisions = []
    for unit in config["resolved_units"]:
        uid, K = unit["unit_id"], unit["nominal_capacity_mw"]
        base = raw.loc[raw.unit_id.eq(uid)].set_index("timestamp_utc").sort_index()
        pd.testing.assert_index_equal(base.index, INDEX_2024, check_names=False)
        fuel = fuel_table.loc[fuel_table.unit_id.eq(uid)].set_index("timestamp_utc").sort_index().thermal_cost_eur_per_mwh
        assert fuel.index.equals(base.index)
        valid = base.valid_for_evaluation.astype(bool)
        costs = cost_inputs(fuel, {**unit, "efficiency_full": .6, "efficiency_minimum": .5, "minimum_load_mw": .3*K},
                            {**config["parameters"], "startup_full_load_hours": .5})
        def evaluate(adder):
            nonlocal new_runs
            k = key(uid, adder)
            selected.add(k)
            if k not in cache["results"]:
                result = optimize_mso_transitions(base.price_eur_per_mwh,
                    marginal_cost=costs.marginal_cost_eur_per_mwh,
                    no_load_cost=costs.no_load_cost_eur_per_hour+adder*K,
                    nominal_capacity_mw=K, minimum_load_mw=.3*K,
                    startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
                    available_capacity=base.available_capacity_mw, initial_online=config["parameters"]["initial_online"],
                    terminal_value_offline_eur=config["terminal_values"][0], terminal_value_online_eur=config["terminal_values"][1])
                row = score(base.generation_mw, result.dispatch, valid, K)
                row.update(unit_id=uid, unit_name=unit["name"], nominal_capacity_mw=K, online_adder=float(adder),
                           mso_percent=30, startup_hours=.5, origin="adaptive_sweep")
                cache["results"][k] = row
                new_runs += 1
            assert cache["results"][k]["n_valid_hours"] == int(valid.sum())
            return cache["results"][k]
        for adder in CORE:
            evaluate(adder)
        if uid == I4:
            for adder in extra.online_adder:
                evaluate(float(adder))
        # At most two extensions; >1% further gain and the best point at the edge.
        extensions = []
        last, previous = 12., 9.
        for candidate in [18., 24.]:
            vals = [v for k, v in cache["results"].items() if k in selected and v["unit_id"] == uid]
            best = min(vals, key=lambda v: (v["mae_mw"], v["online_adder"]))
            gain = (evaluate(previous)["mae_mw"]-evaluate(last)["mae_mw"])/evaluate(previous)["mae_mw"]
            if best["online_adder"] != last or gain <= .01:
                break
            evaluate(candidate)
            extensions.append(candidate)
            previous, last = last, candidate
        # One local, rounded midpoint only; no fine tuning to decimals.
        vals = sorted([v for k, v in cache["results"].items() if k in selected and v["unit_id"] == uid], key=lambda v: v["online_adder"])
        best_i = int(np.argmin([v["mae_mw"] for v in vals]))
        best_cost = vals[best_i]["online_adder"]
        neighbors = [vals[i] for i in [best_i-1, best_i+1] if 0 <= i < len(vals)]
        neighbors = [v for v in neighbors if abs(v["online_adder"]-best_cost) >= 2.]
        midpoint = None
        if neighbors:
            neighbor = min(neighbors, key=lambda v: v["mae_mw"])
            midpoint = float(round((best_cost+neighbor["online_adder"])/2))
            if midpoint not in [v["online_adder"] for v in vals]:
                evaluate(midpoint)
        decisions.append(dict(unit_id=uid, extensions=extensions, midpoint=midpoint))
        cache_path.write_text(json.dumps(cache), encoding="utf-8")
        print(f"{unit['name']}: extensions={extensions}, local check={midpoint}; total new runs={new_runs}", flush=True)
    table = pd.DataFrame([cache["results"][k] for k in selected]).sort_values(["unit_name", "online_adder"])
    rows = []
    for unit in config["resolved_units"]:
        g = table.loc[table.unit_id.eq(unit["unit_id"])].sort_values("online_adder")
        assert g.n_valid_hours.nunique() == 1
        assert (g.profit_eur_per_mw_capacity_full_year.diff().dropna() <= 1e-6).all()
        six = g.loc[g.online_adder.eq(6.)].iloc[0]
        best = g.sort_values(["mae_mw", "online_adder"]).iloc[0]
        rows.append(dict(unit_id=unit["unit_id"], unit_name=unit["name"], n_valid_hours=int(six.n_valid_hours),
                         best_tested_adder=float(best.online_adder), mae_at_6_mw=float(six.mae_mw), best_tested_mae_mw=float(best.mae_mw),
                         improvement_from_6_percent=float(100*(1-best.mae_mw/six.mae_mw)),
                         observed_online_hours=int(six.observed_online_hours), online_at_6=int(six.modeled_online_hours), online_at_best=int(best.modeled_online_hours),
                         observed_starts=int(six.observed_starts), starts_at_6=int(six.modeled_starts), starts_at_best=int(best.modeled_starts),
                         starts_same_hour_at_6=int(six.starts_same_hour), starts_same_hour_at_best=int(best.starts_same_hour),
                         best_at_upper_tested_edge=bool(best.online_adder == g.online_adder.max())))
    summary = pd.DataFrame(rows)
    table.to_csv(OUTPUT/"metrics.csv", index=False)
    summary.to_csv(OUTPUT/"comparison.csv", index=False)
    common = table.loc[table.online_adder.isin(CORE)].groupby("online_adder").mae_percent_capacity.mean()
    others = table.loc[table.online_adder.isin(CORE) & table.unit_id.ne(I4)].groupby("online_adder").mae_percent_capacity.mean()
    pd.DataFrame({"mean_normalized_mae_all_units_percent":common, "mean_normalized_mae_other_six_percent":others}).to_csv(OUTPUT/"common_cost_comparison.csv")
    settings = dict(source_sha256=hashes, fixed_parameters=dict(efficiency_full=.6, efficiency_minimum=.5, mso=.3,
                    startup_full_load_hours=.5, transition="startup_shutdown_mso", pmax=1.),
                    surcharge_units="EUR per MW installed capacity per ON hour; excluded from start-cost basis",
                    core=CORE, extension_rule="Try 18 then 24 only when previous upper edge is best and last step improved MAE by >1%",
                    refinement="At most one whole-EUR midpoint towards better neighboring point; no guarantee of global optimum",
                    decisions=decisions, new_optimization_runs=new_runs, total_points=len(table),
                    common_cost_comparison="Equal unit weights, MAE normalized by installed capacity; same common grid only",
                    scoring="Saved primary mask per unit, 10 MW threshold, 2024 whole year; missing generation remains unknown",
                    interpretation="Post-hoc conditional cost sensitivity; best tested point is not an identified physical cost or independent validation")
    (OUTPUT/"settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    print(summary.to_string(index=False), flush=True)
    print("Common grid, other six units (% of capacity):", others.to_dict(), flush=True)
    print(f"New runs: {new_runs}; total points: {len(table)}", flush=True)
    plot(table, summary)


def plot(table, summary):
    fig, axes = plt.subplots(2, 4, figsize=(16, 8.6))
    fig.subplots_adjust(left=.06, right=.985, bottom=.14, top=.89, wspace=.30, hspace=.45)
    for ax, unit in zip(axes.flat, summary.itertuples()):
        g = table.loc[table.unit_id.eq(unit.unit_id)].sort_values("online_adder")
        ax.plot(g.online_adder, g.mae_mw, color="#26767d", marker="o", ms=4, lw=1.6)
        ax.axvline(6, color="#b75435", ls="--", lw=1.3)
        ax.scatter(unit.best_tested_adder, unit.best_tested_mae_mw, marker="D", color="#26767d", s=55, zorder=4)
        ax.set_title(unit.unit_name.replace("Block ", ""), fontsize=12)
        ax.set_xlabel("Zuschlag [€/(MW · An-h)]", fontsize=9)
        ax.set_ylabel("MAE [MW]", fontsize=9)
        ax.set_xticks([x for x in [0,3,6,9,12,18,24] if x<=g.online_adder.max()])
        ax.grid(alpha=.18)
        ax.text(.98,.97,f"Minimum getestet: {unit.best_tested_adder:g} €\n{unit.best_tested_mae_mw:.1f} MW",
                transform=ax.transAxes,ha="right",va="top",fontsize=9,bbox=dict(facecolor="white",alpha=.8,edgecolor="none"))
    axes.flat[-1].axis("off")
    axes.flat[-1].text(.04,.85,"Gestrichelte Linie: bisherige 6 €\nRauten: getestetes Minimum\n\nZwischenwerte nicht vollständig\nuntersucht. Kurven verbinden\ndie berechneten Punkte.",va="top",fontsize=11)
    fig.suptitle("Onlinekostenzuschlag · Übertragbarkeit auf die sieben Anlagen",fontsize=17)
    fig.supxlabel("2024 · η Volllast/MSO = 60/50 % · MSO 30 % · Startkosten 0,5 Volllaststunden · Start/Stopp über MSO\n"
                  "Identische Bewertungsstunden je Anlage · An ab 10 MW · Zuschläge nach Betrachtung der Daten untersucht",fontsize=10,y=.025)
    fig.savefig(OUTPUT/"online_cost_sensitivity.jpg", dpi=190, pil_kwargs={"quality":95,"subsampling":0})
    plt.close(fig)


if __name__ == "__main__":
    main()
