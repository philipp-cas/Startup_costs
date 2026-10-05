"""Isolate an output ceiling from installed capacity, costs and start charges."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analyze_irsching4_fit import inputs, ROOT
from fixed_parameters import cost_inputs
from optimization import optimize_dispatch
from ramp_optimization import optimize_mso_transitions
from profile_optimization import optimize_phase_profiles
from sensitivity_irsching4_2024 import score

OUTPUT = ROOT / "results" / "pmax_irsching4_2024"
CEILINGS = [1., .975, .95, .925, .9]
CASES = [
    ("original_without_startup", "Bisheriges Modell, S=0", "unrestricted", 0., 0.),
    ("original", "Bisheriges Modell, S=1", "unrestricted", 1., 0.),
    ("mso_original", "MSO-Übergänge, S=1", "mso", 1., 0.),
    ("mso_adjusted", "MSO-Übergänge, +10 €/MWh, S=0,5", "mso", .5, 10.),
    ("profile_adjusted", "2-Stufen-Profil, +10 €/MWh, S=0,25", "profile_2h", .25, 10.),
    ("profile_adjusted_s05", "2-Stufen-Profil, +10 €/MWh, S=0,5", "profile_2h", .5, 10.),
]


def main():
    saved, unit, base, fuel = inputs()
    actual = base.generation_mw
    valid = base.valid_for_evaluation.astype(bool)
    nominal = unit["nominal_capacity_mw"]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    rows, paths = [], {}
    existing = pd.concat([
        pd.read_csv(ROOT / "results/fit_diagnostics_irsching4_2024/parameter_results.csv"),
        pd.read_csv(ROOT / "results/fit_diagnostics_irsching4_2024/profile_results.csv")]).set_index("scenario")
    for key, label, mode, startup, adder in CASES:
        costs = cost_inputs(fuel, unit, {**saved["parameters"], "startup_full_load_hours": startup})
        reference = None
        for fraction in CEILINGS:
            maximum = np.minimum(base.available_capacity_mw, nominal * fraction)
            kwargs = dict(marginal_cost=costs.marginal_cost_eur_per_mwh + adder,
                          no_load_cost=costs.no_load_cost_eur_per_hour, nominal_capacity_mw=nominal,
                          minimum_load_mw=unit["minimum_load_mw"],
                          startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
                          available_capacity=maximum, initial_online=saved["parameters"]["initial_online"])
            solver = {"unrestricted": optimize_dispatch, "mso": optimize_mso_transitions,
                      "profile_2h": optimize_phase_profiles}[mode]
            result = solver(base.price_eur_per_mwh, **kwargs)
            d = result.dispatch
            if fraction == 1.:
                reference = d.copy()
                ref_key = f"{mode}_eta0.60_mso0.30_s{startup:.2f}_adder{adder:.0f}"
                expected = existing.loc[ref_key]
                original_score = score(actual, d, valid, nominal)
                np.testing.assert_allclose(original_score["mae_mw"], expected.mae_mw, rtol=1e-12)
                assert original_score["modeled_starts"] == expected.modeled_starts
                if key == "original":
                    np.testing.assert_allclose(d.power_mw, base.power_mw)
                    np.testing.assert_allclose(d.profit_eur, base.profit_eur, rtol=1e-10, atol=1e-7)
            assert (d.power_mw <= maximum + 1e-8).all()
            np.testing.assert_allclose(d.startup_cost_if_started_eur, costs.prescribed_startup_cost_eur)
            # Diagnostic only: clip original output while keeping its ON/OFF decisions.
            clipped = np.minimum(reference.power_mw, maximum)
            clipping_mae = float((clipped - actual).abs().loc[valid].mean())
            reference_mae = float((reference.power_mw - actual).abs().loc[valid].mean())
            row = dict(case=key, label=label, mode=mode, startup_hours=startup,
                       operating_markup_eur_per_mwh=adder, pmax_fraction=fraction,
                       pmax_mw=nominal*fraction, **score(actual, d, valid, nominal),
                       reference_mae_mw=reference_mae, output_clipping_only_mae_mw=clipping_mae,
                       observed_above_ceiling_hours=int((valid & actual.gt(nominal*fraction)).sum()),
                       observed_excess_above_ceiling_mae_mw=float((actual-nominal*fraction).clip(lower=0).loc[valid].mean()))
            row["mae_change_vs_100_percent_mw"] = row["mae_mw"] - reference_mae
            row["clipping_effect_mw"] = clipping_mae - reference_mae
            row["additional_reoptimization_effect_mw"] = row["mae_mw"] - clipping_mae
            rows.append(row)
            paths[f"{key}_{fraction:.3f}"] = d.power_mw.to_numpy()
        print(key, [(round(r['pmax_fraction']*100,1), round(r['mae_mw'],2), r['modeled_online_hours']) for r in rows if r['case']==key], flush=True)
    table = pd.DataFrame(rows)
    assert table.n_valid_hours.eq(5987).all()
    table.to_csv(OUTPUT / "results.csv", index=False, encoding="utf-8-sig")
    np.savez_compressed(OUTPUT / "power_paths.npz", **paths)
    obs_on = actual.loc[valid & actual.ge(10)] / nominal * 100
    stats = {"installed_capacity_mw": nominal, "minimum_load_mw": unit["minimum_load_mw"],
             "evaluated_hours": int(valid.sum()), "observed_online_hours": len(obs_on),
             "median_online_percent_capacity": float(obs_on.median()),
             "observed_above_nominal_hours": int((valid & actual.gt(nominal)).sum()),
             "observed_max_mw": float(actual.loc[valid].max()),
             "pmax_fractions": CEILINGS, "unchanged_cost_curve": True,
             "unchanged_mso_and_startup_cost_base": True,
             "effective_availability_rule": "min(saved_available_capacity_mw, pmax_fraction * installed_capacity_mw)",
             "same_primary_mask": True, "post_hoc_sensitivity_not_capacity_identification": True,
             "all_six_100_percent_reference_cases_reproduced": True,
             "thermal_efficiencies": "60% at installed full capacity; 50% at original MSO. No refit at the lower Pmax.",
             "profit_reporting_denominator": "installed capacity, 576 MW"}
    (OUTPUT / "settings.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")

    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 2, figsize=(12.8, 5.4), constrained_layout=True)
    ax = axes[0]
    ordered = np.sort(obs_on.to_numpy())[::-1]
    rank = np.arange(1, len(ordered)+1) / len(ordered) * 100
    ax.plot(rank, ordered, color="#234e70", lw=2, label="Gemessene Erzeugung, absteigend")
    for limit, color in [(90,"#cd8134"),(95,"#27917e"),(100,"#888888")]:
        ax.axhline(limit, ls="--", lw=1.2, color=color, label=f"Pmax {limit} % ({nominal*limit/100:.1f} MW)")
    ax.set_xlim(0,100)
    ax.set_ylim(0,110)
    ax.set_xlabel("Anteil der beobachteten An-Stunden [%]")
    ax.set_ylabel("Erzeugung [% von 576 MW]")
    ax.set_title("93,4 % ist die mittlere Position – keine Obergrenze")
    ax.grid(alpha=.2)
    ax.legend(fontsize=8, loc="lower left", frameon=False)
    above95=int((obs_on>95).sum())
    ax.text(.98,.16,f"Über 95 %: {above95} von {len(obs_on)} An-Stunden\nÜber 100 %: {stats['observed_above_nominal_hours']} Stunden",transform=ax.transAxes,ha="right",fontsize=9)
    ax=axes[1]
    for key, label, color in [("original","Bisheriges Modell, S=1", "#b74824"),
                              ("mso_original","MSO-Übergänge, S=1", "#cf9843"),
                              ("mso_adjusted","MSO, +10 €/MWh, S=0,5", "#286b8e"),
                              ("profile_adjusted","2-Stufen-Profil, +10 €/MWh, S=0,25", "#9460a0")]:
        sub=table.loc[table.case.eq(key)].sort_values("pmax_fraction")
        ax.plot(sub.pmax_fraction*100,sub.mae_change_vs_100_percent_mw,marker="o",color=color,label=label)
    sub=table.loc[table.case.eq("original")].sort_values("pmax_fraction")
    ax.plot(sub.pmax_fraction*100,sub.clipping_effect_mw,ls=":",color="#b74824",label="Bisheriges Modell: nur Mengen begrenzen")
    ax.axhline(0,color="#777777",lw=1)
    ax.set_xticks([90,92.5,95,97.5,100],["90","92,5","95","97,5","100"])
    ax.set_xlabel("Pmax [% der installierten Leistung]")
    ax.set_ylabel("MAE-Änderung gegenüber Pmax = 100 % [MW]")
    ax.set_title("Negative Werte: Verbesserung gegenüber gleichem Modell")
    ax.grid(alpha=.2)
    ax.legend(fontsize=8, loc="best",frameon=False)
    fig.suptitle("Irsching 4 · Sensitivität der maximalen Leistung",fontsize=16)
    fig.supxlabel("2024 · 5.987 identische Bewertungsstunden · An ab 10 MW · Kostenkurve, MSO und Startkostenbasis konstant\nS in Volllaststunden auf Basis von 576 MW. Explorative Obergrenzen; beobachtete Erzeugung wird nicht gekappt oder herausgefiltert.",fontsize=9)
    for ext in ["png","pdf"]:
        fig.savefig(OUTPUT / f"pmax_sensitivity.{ext}",dpi=180)
    plt.close(fig)
    print(table.loc[table.pmax_fraction.isin([.9,.95,1.]),["label","pmax_fraction","mae_mw","modeled_online_hours","modeled_starts","false_online_hours","false_offline_hours","clipping_effect_mw","additional_reoptimization_effect_mw"]].to_string(index=False))


if __name__=="__main__":
    main()
