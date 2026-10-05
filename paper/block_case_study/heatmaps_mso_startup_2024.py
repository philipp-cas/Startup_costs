"""Requested 3 x 5 grids, with 0 or 6 EUR/MW/ON-h surcharge, exported as JPG.

No calibration, no changes to saved primary masks or baseline outputs.
Run with --plot-only to regenerate figures from the saved numerical results.
--from-cache verifies and exports cached results without any optimization calls.
--all-units includes all seven plants; otherwise only Irsching 4 is processed.
"""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd

from fixed_parameters import cost_inputs
from observations import INDEX_2024
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "results" / "fixed_parameters_2024"
OUTPUT = ROOT / "results" / "heatmaps_mso_startup_2024"
MSO = [.3, .4, .5]
STARTUP = [0., .5, 1., 2., 3.]
ADDERS = [0., 6.]
SLUGS = {"11WD2IRG4000061X": "irsching_4", "11WD2IRG5000062N": "irsching_5",
         "11WD7HERD2G-H6-X": "herdecke_6", "11WD7KWHU1GBL10E": "hamm_uentrop_10",
         "11WD7KWHU1GBL20B": "hamm_uentrop_20", "11WD7KWKN-KW-EEN": "knapsack_1",
         "11WD7KWKN-20-EEW": "knapsack_2"}


def compute(cache_only=False, all_units=False):
    paths = [SOURCE / name for name in ["run_config.json", "dispatch_2024.csv", "cost_inputs_2024.csv"]]
    paths += [ROOT / name for name in ["optimization.py", "ramp_optimization.py", "fixed_parameters.py", "sensitivity_irsching4_2024.py"]]
    hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    config = json.loads((SOURCE/"run_config.json").read_text(encoding="utf-8"))
    raw = pd.read_csv(SOURCE/"dispatch_2024.csv")
    raw["timestamp_utc"] = pd.to_datetime(raw.timestamp_utc, utc=True)
    raw = raw.loc[raw.variant.eq("with_startup")]
    thermal = pd.read_csv(SOURCE/"cost_inputs_2024.csv")
    thermal["timestamp_utc"] = pd.to_datetime(thermal.timestamp_utc, utc=True)
    prior = pd.read_csv(ROOT/"results/simple_variant_transfer_2024/metrics.csv").set_index(["unit_id", "variant"])
    design = dict(mso=MSO, startup_hours=STARTUP, online_adders=ADDERS, efficiency_full=.6, efficiency_minimum=.5,
                  transition="startup_shutdown_mso", version=1)
    cache_file = OUTPUT/"cache.json"
    cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}
    if cache.get("source_sha256") != hashes or cache.get("design") != design:
        cache = dict(source_sha256=hashes, design=design, rows={})
    rows = []
    units = [u for u in config["resolved_units"] if all_units or u["unit_id"] == "11WD2IRG4000061X"]
    expected = len(units)*len(MSO)*len(ADDERS)*len(STARTUP)
    new_runs = 0
    for unit in units:
        uid, capacity = unit["unit_id"], unit["nominal_capacity_mw"]
        base = raw.loc[raw.unit_id.eq(uid)].set_index("timestamp_utc").sort_index()
        pd.testing.assert_index_equal(base.index, INDEX_2024, check_names=False)
        assert base.valid_for_evaluation.notna().all() and base.valid_for_evaluation.isin([True, False]).all()
        valid = base.valid_for_evaluation.astype(bool)
        fuel = thermal.loc[thermal.unit_id.eq(uid)].set_index("timestamp_utc").sort_index().thermal_cost_eur_per_mwh
        assert fuel.index.equals(base.index)
        for mso in MSO:
            current = {**unit, "minimum_load_mw": mso*capacity, "efficiency_full": .6, "efficiency_minimum": .5}
            costs = cost_inputs(fuel, current, {**config["parameters"], "startup_full_load_hours": 1.})
            np.testing.assert_allclose(costs.marginal_cost_eur_per_mwh*capacity+costs.no_load_cost_eur_per_hour,
                                       costs.full_load_cost_eur_per_hour)
            np.testing.assert_allclose(costs.marginal_cost_eur_per_mwh*mso*capacity+costs.no_load_cost_eur_per_hour,
                                       costs.minimum_load_cost_eur_per_hour)
            for adder in ADDERS:
                for startup in STARTUP:
                    key = f"{uid}_mso{mso}_adder{adder}_s{startup}"
                    if key not in cache["rows"]:
                        if cache_only:
                            raise RuntimeError(f"Missing valid cached result: {key}; no optimization permitted in --from-cache mode")
                        result = optimize_mso_transitions(base.price_eur_per_mwh,
                            marginal_cost=costs.marginal_cost_eur_per_mwh,
                            no_load_cost=costs.no_load_cost_eur_per_hour+adder*capacity,
                            nominal_capacity_mw=capacity, minimum_load_mw=mso*capacity,
                            startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw*startup,
                            available_capacity=base.available_capacity_mw,
                            initial_online=config["parameters"]["initial_online"],
                            terminal_value_offline_eur=config["terminal_values"][0],
                            terminal_value_online_eur=config["terminal_values"][1])
                        new_runs += 1
                        metrics = score(base.generation_mw, result.dispatch, valid, capacity)
                        cache["rows"][key] = dict(unit_id=uid, unit_name=unit["name"], nominal_capacity_mw=capacity,
                            mso_percent=int(mso*100), startup_hours=startup, online_adder=adder, **metrics)
                    row = cache["rows"][key]
                    assert row["n_valid_hours"] == int(valid.sum())
                    if mso == .3 and adder == 6. and startup in [0., .5]:
                        known = prior.loc[(uid, "simple_with_startup" if startup else "simple_without_startup")]
                        for metric in ["mae_mw", "modeled_online_hours", "modeled_starts", "profit_eur_per_mw_capacity_full_year"]:
                            np.testing.assert_allclose(row[metric], known[metric], rtol=1e-10, atol=1e-7)
                    rows.append(row)
            print(f"{unit['name']}, MSO {mso:.0%}: {len(rows)}/{expected} scenarios checked", flush=True)
            temp = cache_file.with_suffix(".tmp")
            temp.write_text(json.dumps(cache), encoding="utf-8")
            temp.replace(cache_file)
    table = pd.DataFrame(rows)
    assert len(table) == expected
    assert not table.duplicated(["unit_id", "mso_percent", "startup_hours", "online_adder"]).any()
    for _, group in table.groupby(["unit_id", "mso_percent", "online_adder"]):
        # Optimized annual profit cannot increase when only a nonnegative start charge rises.
        assert (group.sort_values("startup_hours").profit_eur_per_mw_capacity_full_year.diff().dropna() <= 1e-6).all()
    for unit, group in table.groupby("unit_id"):
        assert group.n_valid_hours.nunique() == 1 and group.observed_starts.nunique() == 1
    table.to_csv(OUTPUT/"metrics.csv", index=False)
    minima = table.loc[table.groupby(["unit_id", "online_adder"]).mae_mw.idxmin()]
    minima.to_csv(OUTPUT/"grid_minima.csv", index=False)
    settings = dict(units=[u["name"] for u in units], year=2024, **design, scenarios=expected, source_sha256=hashes,
                    metric="MAE in MW on unchanged primary evaluation mask per unit",
                    axes="x = MSO 30/40/50%; y = startup 0/0.5/1/2/3 nominal full-load operating hours",
                    plot_scaling="Identical color scale for 0 and 6 surcharge within each unit; separate scale between units",
                    cost_curve="eta_full=60% at installed K; eta_min=50% at EACH new MSO. Recompute c and B when MSO changes.",
                    surcharge="B_extra=0 or 6 * installed MW EUR per ONLINE hour; original affine B retained in both cases",
                    startup_basis="Nominal full-load fuel+CO2+2 EUR/MWh O&M; surcharge excluded from startup-hour basis; not scaled by available MW",
                    dispatch="Full 8784h perfect foresight, nominal maximum subject to saved availability, one MSO hour for start/stop, no extra min run/off times",
                    evaluation="Unchanged masks including unavailability/redispatch exclusions; missing generation not filled; hard 10 MW threshold",
                    interpretation="Exploratory comparison on 2024, not independent validation; pure cost-surcharge comparison holds all other assumptions fixed",
                    checks=f"{2*len(units)} existing transfer reference scenarios reproduced, affine endpoints and fixed masks verified, profit monotonic in startup charge",
                    new_optimization_runs=new_runs, reused_cached_scenarios=expected-new_runs,
                    output_from_existing_cache=cache_only)
    (OUTPUT/"settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    for p in paths:
        assert hashlib.sha256(p.read_bytes()).hexdigest() == hashes[str(p.relative_to(ROOT))]
    print("\nBest grid points (post-hoc):", flush=True)
    print(minima[["unit_name", "online_adder", "mso_percent", "startup_hours", "mae_mw"]].to_string(index=False), flush=True)
    return table


def draw_pair(fig, axes, group, compact=False):
    low, high = group.mae_mw.min(), group.mae_mw.max()
    if high-low < 1e-9:
        high = low+1
    norm = plt.Normalize(low, high)
    for ax, adder in zip(axes, ADDERS):
        cells = group.loc[group.online_adder.eq(adder)].pivot(index="startup_hours", columns="mso_percent", values="mae_mw")
        cells = cells.reindex(index=STARTUP, columns=[30, 40, 50])
        values = cells.to_numpy()
        assert np.isfinite(values).all()
        im = ax.imshow(values, origin="lower", aspect="auto", cmap="YlOrRd", norm=norm)
        ax.set_xticks(range(3), ["30 %", "40 %", "50 %"])
        ax.set_yticks(range(5), ["0", "0,5", "1", "2", "3"])
        ax.set_xlabel("MSO [% installierter Leistung]", fontsize=9 if compact else 11)
        ax.set_ylabel("Startkosten [Volllaststunden]", fontsize=9 if compact else 11)
        ax.set_title("Ohne Onlinekostenzuschlag" if adder == 0 else "+6 €/(MW Kapazität · An-Stunde)", fontsize=10 if compact else 13)
        for (y, x), value in np.ndenumerate(values):
            ax.text(x, y, f"{value:.1f}".replace(".", ","), ha="center", va="center",
                    fontsize=10 if compact else 16, color="white" if norm(value) > .6 else "#222")
            if np.isclose(value, values.min(), rtol=0., atol=1e-8):
                ax.add_patch(Rectangle((x-.46, y-.46), .92, .92, fill=False, edgecolor="#087d61", linewidth=2.3))
        ax.set_xticks(np.arange(-.5, 3, 1), minor=True)
        ax.set_yticks(np.arange(-.5, 5, 1), minor=True)
        ax.grid(which="minor", color="white", linewidth=1.2)
        ax.tick_params(which="minor", bottom=False, left=False)
    cbar = fig.colorbar(im, cax=fig.add_axes([.905, .235, .023, .60]))
    cbar.set_label("MAE [MW]", fontsize=9 if compact else 11)


def plot(table):
    plt.rcParams.update({"font.size": 11})
    groups = list(table.groupby("unit_id", sort=False))
    for uid, g in groups:
        slug = SLUGS[uid]
        name = g.unit_name.iloc[0]
        n = int(g.n_valid_hours.iloc[0])
        fig, axes = plt.subplots(1, 2, figsize=(12.5, 6.8))
        fig.subplots_adjust(left=.09, right=.87, bottom=.21, top=.87, wspace=.27)
        draw_pair(fig, axes, g)
        fig.suptitle(f"{name} · MSO und Startkosten · 2024", fontsize=17)
        fig.supxlabel(f"{n:,} identische Bewertungsstunden je Zelle · Wirkungsgrade 60/50 % · Start/Stopp über MSO\n".replace(",", ".")+
            "Grüne Markierung: Minimum je Kostenvariante. Einheitliche Farbskala innerhalb der Anlage.\n"
            "Grundkosten B bleiben erhalten; bei jeder MSO-Stufe gilt 50 % Wirkungsgrad und die affine Kostenkurve wird neu bestimmt.", fontsize=9)
        fig.savefig(OUTPUT/f"{slug}_heatmap.jpg", dpi=200,
                    pil_kwargs={"quality": 95, "subsampling": 0})
        plt.close(fig)
    print(f"Figures saved to {OUTPUT}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot-only", action="store_true")
    parser.add_argument("--from-cache", action="store_true")
    parser.add_argument("--all-units", action="store_true")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    table = pd.read_csv(OUTPUT/"metrics.csv") if args.plot_only else compute(cache_only=args.from_cache, all_units=args.all_units)
    if not args.all_units:
        table = table.loc[table.unit_id.eq("11WD2IRG4000061X")]
    plot(table)


if __name__ == "__main__":
    main()
