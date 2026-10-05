"""Transfer the fixed Irsching-4 variant to six other plants, without refitting."""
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
SOURCE = ROOT / "results" / "fixed_parameters_2024"
OUTPUT = ROOT / "results" / "simple_variant_transfer_2024"
IRSCHING4 = "11WD2IRG4000061X"
VARIANTS = ["original_without_startup", "original_with_startup", "simple_without_startup", "simple_with_startup"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plot(comparison):
    table = comparison.loc[comparison.unit_id.ne(IRSCHING4)].reset_index(drop=True)
    names = table.unit_name.str.replace("Hamm-Uentrop Block", "Hamm-Uentrop", regex=False)
    y = np.arange(len(table))
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 6.2))
    fig.subplots_adjust(left=.115, right=.99, bottom=.18, top=.79, wspace=.06)
    old_color, new_color = "#bd593a", "#287e77"
    specs = [("mae_percent_capacity", "MAE [% installierter Leistung]", "Erzeugungsfehler"),
             ("modeled_online_hours", "An-Stunden in der Bewertungsstichprobe", "Betriebsstunden"),
             ("modeled_starts", "Starts zwischen gültigen Stunden", "Startzahlen")]
    for ax, (metric, xlabel, title) in zip(axes, specs):
        old, new = table[metric+"_original_with_startup"], table[metric+"_simple_with_startup"]
        ax.hlines(y, np.minimum(old, new), np.maximum(old, new), color="#bac1c5", lw=2)
        ax.scatter(old, y-.06, color=old_color, marker="o", s=52, label="Ursprünglich: S = 1 h", zorder=4)
        ax.scatter(new, y+.06, color=new_color, marker="D", s=43, label="Übertragen: S = 0,5 h; +6 €/MW/An-h; MSO-Übergänge", zorder=4)
        if metric == "modeled_online_hours":
            ax.scatter(table.observed_online_hours, y, marker="|", color="#222", s=240, lw=2.3, label="Beobachtet", zorder=5)
        if metric == "modeled_starts":
            ax.scatter(table.observed_starts, y, marker="|", color="#222", s=240, lw=2.3, zorder=5)
        if metric == "mae_percent_capacity":
            for i in y:
                ax.annotate(f"{old.iloc[i]:.1f} → {new.iloc[i]:.1f} %", xy=(max(old.iloc[i], new.iloc[i])+1, i),
                            va="center", fontsize=9)
            ax.set_xlim(0, max(old.max(), new.max())*1.38)
        else:
            ax.set_xlim(left=0)
        ax.set_yticks(y, names if ax is axes[0] else [""]*len(y))
        ax.invert_yaxis()
        ax.set(xlabel=xlabel, title=title)
        ax.grid(axis="x", alpha=.18)
    handles, labels = axes[0].get_legend_handles_labels()
    h, l = axes[1].get_legend_handles_labels()
    fig.legend(handles+[h[-1]], labels+[l[-1]], loc="upper center", bbox_to_anchor=(.54, .925),
               ncol=2, frameon=False, fontsize=10)
    fig.suptitle("Sechs weitere Anlagen · Gleiche Parameter ohne erneute Anpassung", fontsize=16)
    fig.supxlabel("2024 · Identische Bewertungsstunden je Anlage · An ab 10 MW · Effizienz 60/50 %, MSO 30 %, nominale Maximalleistung\n"
                  "Die übertragene Variante ändert Startkosten, Onlinekosten und Start-/Stopp-Regel gleichzeitig. MAE in % Kapazität ist kein MAPE.", fontsize=9)
    for ext in ("png", "pdf"):
        fig.savefig(OUTPUT/f"01_transfer_comparison.{ext}", dpi=185)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(11.5, 6.5), constrained_layout=True)
    original = table.mae_percent_capacity_original_with_startup-table.mae_percent_capacity_original_without_startup
    simple = table.mae_percent_capacity_simple_with_startup-table.mae_percent_capacity_simple_without_startup
    ax.barh(y-.17, original, height=.3, color=old_color, label="Original: 1 vs. 0 Volllaststunden")
    ax.barh(y+.17, simple, height=.3, color=new_color, label="Neue Annahmen: 0,5 vs. 0 Volllaststunden")
    for i in y:
        for v, offset in [(original.iloc[i], -.17), (simple.iloc[i], .17)]:
            ax.text(v+(.15 if v >= 0 else -.15), i+offset, f"{v:+.1f}",
                    ha="left" if v >= 0 else "right", va="center", fontsize=10)
    ax.axvline(0, color="#333", lw=1)
    ax.set_yticks(y, names)
    ax.invert_yaxis()
    ax.set(xlabel="MAE mit minus ohne Startkosten [Prozentpunkte der installierten Leistung]",
           title="Welchen zusätzlichen Nutzen haben die Startkosten selbst?")
    ax.margins(x=.18)
    ax.grid(axis="x", alpha=.18)
    ax.legend(loc="lower right", fontsize=9, frameon=False)
    fig.supxlabel("Negativ: Startkosten verbessern die Erzeugungsabbildung. Positiv: Sie verschlechtern sie.\n"
                  "Innerhalb jedes Vergleichspaars bleiben Wirkungsgrad, Betriebskosten, Verfügbarkeit und Übergangsregeln identisch.", fontsize=9)
    for ext in ("png", "pdf"):
        fig.savefig(OUTPUT/f"02_incremental_startup_effect.{ext}", dpi=185)
    plt.close(fig)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    paths = [SOURCE/name for name in ["run_config.json", "dispatch_2024.csv", "cost_inputs_2024.csv"]]
    hashes = {str(p.relative_to(ROOT)): sha(p) for p in paths}
    config = json.loads(paths[0].read_text(encoding="utf-8"))
    original = pd.read_csv(paths[1])
    original["timestamp_utc"] = pd.to_datetime(original.timestamp_utc, utc=True)
    fuel_table = pd.read_csv(paths[2])
    fuel_table["timestamp_utc"] = pd.to_datetime(fuel_table.timestamp_utc, utc=True)
    rows, dispatches, summaries = [], [], []
    old_metrics = pd.read_csv(SOURCE/"metrics.csv").query("sample == 'primary'").set_index(["unit_id", "variant"])
    for unit in config["resolved_units"]:
        uid, K = unit["unit_id"], unit["nominal_capacity_mw"]
        frames = {variant: frame.set_index("timestamp_utc").sort_index()
                  for variant, frame in original.loc[original.unit_id.eq(uid)].groupby("variant")}
        base = frames["with_startup"]
        pd.testing.assert_index_equal(base.index, INDEX_2024, check_names=False)
        assert base.valid_for_evaluation.notna().all() and base.valid_for_evaluation.isin([True, False]).all()
        valid, actual = base.valid_for_evaluation.astype(bool), base.generation_mw
        fuel = fuel_table.loc[fuel_table.unit_id.eq(uid)].set_index("timestamp_utc").sort_index().thermal_cost_eur_per_mwh
        assert fuel.index.equals(base.index)
        meta = dict(unit_id=uid, unit_name=unit["name"], nominal_capacity_mw=K)
        for variant, frame in frames.items():
            for col in ["valid_for_evaluation", "generation_mw", "available_capacity_mw", "price_eur_per_mwh"]:
                pd.testing.assert_series_equal(frame[col], base[col])
            metrics = score(actual, frame, valid, K)
            np.testing.assert_allclose(metrics["mae_mw"], old_metrics.loc[(uid, variant), "mae_mw"], atol=1e-9)
            rows.append(dict(**meta, variant="original_"+variant, **metrics))
        new_unit = {**unit, "efficiency_full": .60, "efficiency_minimum": .50, "minimum_load_mw": .30*K}
        for hours in [0., .5]:
            costs = cost_inputs(fuel, new_unit, {**config["parameters"], "startup_full_load_hours": hours})
            result = optimize_mso_transitions(base.price_eur_per_mwh,
                marginal_cost=costs.marginal_cost_eur_per_mwh,
                no_load_cost=costs.no_load_cost_eur_per_hour+6*K,
                nominal_capacity_mw=K, minimum_load_mw=.30*K,
                startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
                available_capacity=base.available_capacity_mw, initial_online=config["parameters"]["initial_online"],
                terminal_value_offline_eur=config["terminal_values"][0],
                terminal_value_online_eur=config["terminal_values"][1])
            variant = "simple_with_startup" if hours else "simple_without_startup"
            metrics = score(actual, result.dispatch, valid, K)
            rows.append(dict(**meta, variant=variant, **metrics))
            summaries.append({**meta, "variant": variant, **result.summary})
            dispatches.append(result.dispatch.assign(**meta, variant=variant, generation_mw=actual, valid_for_evaluation=valid))
            if uid == IRSCHING4:
                known = pd.read_csv(ROOT/"results/additional_parameters_irsching4_2024/results.csv")
                known = known.loc[known.family.eq("online_cost") & known["mode"].eq("mso") &
                                  known.online_adder.eq(6.) & known.startup_hours.eq(hours)].iloc[0]
                np.testing.assert_allclose(metrics["mae_mw"], known.mae_mw, atol=1e-9)
                with np.load(ROOT/"results/additional_parameters_irsching4_2024/power_paths.npz") as previous:
                    np.testing.assert_allclose(result.dispatch.power_mw, previous[known.scenario], atol=1e-9)
            print(unit["name"], variant, {k: metrics[k] for k in ["n_valid_hours", "mae_mw", "modeled_online_hours", "modeled_starts"]}, flush=True)
    metrics = pd.DataFrame(rows)
    comparisons = []
    for uid, g in metrics.groupby("unit_id", sort=False):
        d = g.set_index("variant")
        first = d.iloc[0]
        common = ["unit_name", "nominal_capacity_mw", "n_valid_hours", "n_valid_transition_pairs", "observed_online_hours", "observed_starts"]
        for key in common:
            assert g[key].nunique() == 1
        row = dict(unit_id=uid, **{k: first[k] for k in common})
        for variant in VARIANTS:
            for metric in ["mae_mw", "mae_percent_capacity", "modeled_online_hours", "modeled_starts", "starts_same_hour", "false_online_hours",
                           "false_offline_hours", "bias_mw", "f1", "profit_eur_per_mw_capacity_full_year"]:
                row[metric+"_"+variant] = d.loc[variant, metric]
        row["mae_change_mw"] = d.loc["simple_with_startup", "mae_mw"]-d.loc["original_with_startup", "mae_mw"]
        row["mae_reduction_percent"] = -100*row["mae_change_mw"]/d.loc["original_with_startup", "mae_mw"]
        row["startup_increment_simple_mw"] = d.loc["simple_with_startup", "mae_mw"]-d.loc["simple_without_startup", "mae_mw"]
        comparisons.append(row)
    comparison = pd.DataFrame(comparisons)
    metrics.to_csv(OUTPUT/"metrics.csv", index=False)
    comparison.to_csv(OUTPUT/"comparison.csv", index=False)
    pd.concat(dispatches).to_csv(OUTPUT/"dispatch_2024.csv.gz", index_label="timestamp_utc", compression="gzip")
    pd.DataFrame(summaries).to_csv(OUTPUT/"optimization_summary.csv", index=False)
    six = comparison.loc[comparison.unit_id.ne(IRSCHING4)]
    summary = dict(other_units=6, improved_vs_original_with_startup=int(six.mae_change_mw.lt(0).sum()),
                   startup_improves_within_simple=int(six.startup_increment_simple_mw.lt(0).sum()),
                   pooled_unit_hour_mae_original_mw=float(np.average(six.mae_mw_original_with_startup, weights=six.n_valid_hours)),
                   pooled_unit_hour_mae_simple_mw=float(np.average(six.mae_mw_simple_with_startup, weights=six.n_valid_hours)))
    settings = dict(year=2024, configuration=dict(efficiency_full=.6, efficiency_minimum=.5, minimum_load_fraction=.3,
                    pmax_fraction=1., startup_full_load_hours=.5, online_adder_eur_per_installed_mw_hour=6.,
                    variable_om_eur_per_mwh=config["parameters"]["variable_om_eur_per_mwh"],
                    transition="OFF -> MSO -> MAX; MAX -> MSO -> OFF; forced outages can interrupt",
                    minimum_up_down="No additional minimum run/off times", horizon="8784h perfect foresight"),
                    baseline="Saved original with startup: S=1h, no additional online cost, direct transitions; original no-start benchmark also included",
                    startup_cost_basis="Nominal full-load fuel/CO2 + original 2 EUR/MWh variable O&M; extra online surcharge is NOT added to start charge",
                    evaluation="Identical saved primary mask per unit; hard >=10MW; starts only on adjacent valid hours; missing generation never filled",
                    profit_normalization="EUR per MW installed capacity, including during outages",
                    no_refitting=True, irsching4="Included only as a reference/reproduction check, excluded from six-unit aggregate",
                    interpretation="Cross-unit transfer on already studied 2024 data, not independent temporal validation or causal startup-cost identification",
                    source_sha256=hashes, summary=summary)
    (OUTPUT/"settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    for path in paths:
        assert sha(path) == hashes[str(path.relative_to(ROOT))]
    print("\nCOMPARISON")
    print(comparison[["unit_name", "n_valid_hours", "mae_mw_original_with_startup", "mae_mw_simple_with_startup", "mae_reduction_percent",
                      "observed_online_hours", "modeled_online_hours_original_with_startup", "modeled_online_hours_simple_with_startup",
                      "observed_starts", "modeled_starts_original_with_startup", "modeled_starts_simple_with_startup", "startup_increment_simple_mw"]].to_string(index=False))
    print(json.dumps(summary, indent=2))
    plot(comparison)


if __name__ == "__main__":
    main()
