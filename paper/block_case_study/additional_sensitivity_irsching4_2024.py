"""Targeted part-load, online-cost and downtime-cost experiments; figures only."""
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
from downtime_optimization import optimize_downtime_startup
from sensitivity_irsching4_2024 import score

OUTPUT=ROOT/"results"/"additional_parameters_irsching4_2024"
STARTS=[0.,.5,1.]
WARM_CASES=[(1.,1.,1.),(.5,.75,1.),(.25,.5,1.),(.1,.5,1.),(0.,.5,1.)]


def main():
    saved,unit,base,fuel=inputs()
    actual,valid=base.generation_mw,base.valid_for_evaluation.astype(bool)
    K=unit["nominal_capacity_mw"]
    cases=[]
    for mode in ["unrestricted","mso"]:
        for eta in [.35,.4,.45,.5,.55]:
            for start in STARTS:
                cases.append(dict(family="partload_efficiency",mode=mode,eta_min=eta,startup_hours=start,online_adder=0.,marginal_adder=0.))
        for online_adder in [0.,1.,2.,4.,6.,8.,10.]:
            for start in STARTS:
                cases.append(dict(family="online_cost",mode=mode,eta_min=.5,startup_hours=start,online_adder=online_adder,marginal_adder=0.))
        for hot,warm,cold in WARM_CASES:
            for adder in [0.,5.,10.]:
                cases.append(dict(family="downtime_cost",mode=mode,eta_min=.5,startup_hours=1.,online_adder=0.,
                                  marginal_adder=adder,hot=hot,warm=warm,cold=cold))
    rows,powers=[],{}
    for i,case in enumerate(cases):
        unit_case={**unit,"efficiency_minimum":case["eta_min"]}
        costs=cost_inputs(fuel,unit_case,{**saved["parameters"],"startup_full_load_hours":case["startup_hours"]})
        kwargs=dict(marginal_cost=costs.marginal_cost_eur_per_mwh+case["marginal_adder"],
                    no_load_cost=costs.no_load_cost_eur_per_hour+case["online_adder"]*K,
                    nominal_capacity_mw=K,minimum_load_mw=unit["minimum_load_mw"],
                    startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
                    available_capacity=base.available_capacity_mw,initial_online=0)
        if case["family"]=="downtime_cost":
            result=optimize_downtime_startup(base.price_eur_per_mwh,transition_mode=case["mode"],
                hot_multiplier=case["hot"],warm_multiplier=case["warm"],cold_multiplier=case["cold"],**kwargs)
        else:
            solver=optimize_dispatch if case["mode"]=="unrestricted" else optimize_mso_transitions
            result=solver(base.price_eur_per_mwh,**kwargs)
        metrics=score(actual,result.dispatch,valid,K)
        assert metrics["n_valid_hours"]==5987
        key=f"case_{i:03d}"
        rows.append(dict(scenario=key,**case,**metrics))
        powers[key]=result.dispatch.power_mw.to_numpy()
        if case["family"]=="downtime_cost" and case["hot"]==case["warm"]==case["cold"]==1.:
            solver=optimize_dispatch if case["mode"]=="unrestricted" else optimize_mso_transitions
            reference=solver(base.price_eur_per_mwh,**kwargs)
            np.testing.assert_allclose(result.dispatch.power_mw,reference.dispatch.power_mw)
            np.testing.assert_allclose(result.dispatch.profit_eur,reference.dispatch.profit_eur,rtol=1e-10,atol=1e-7)
        if (i+1)%10==0 or i==len(cases)-1:
            print(f"{i+1}/{len(cases)} {case}: MAE={metrics['mae_mw']:.2f}, ON={metrics['modeled_online_hours']}, starts={metrics['modeled_starts']}",flush=True)
    OUTPUT.mkdir(parents=True,exist_ok=True)
    table=pd.DataFrame(rows)
    table.to_csv(OUTPUT/"results.csv",index=False,encoding="utf-8-sig")
    np.savez_compressed(OUTPUT/"power_paths.npz",**powers)
    settings={"unit":"Irsching 4","year":2024,"same_primary_hours":5987,"online_threshold_mw":10,
              "installed_capacity_mw":K,"mso_mw":unit["minimum_load_mw"],"efficiency_full":.6,
              "partload_efficiency_only":"Recompute c/B through unchanged full-load costs and changed MSO costs; start-cost basis unchanged.",
              "online_adder_units":"EUR per MW installed capacity per ONLINE hour; not annual fixed costs; start-cost basis unchanged.",
              "downtime_cost_assumptions":"Hot <=6 offline hours, warm >6 and <=24, cold >24. Illustrative thresholds, not measured Irsching parameters.",
              "downtime_state":"Endogenous modeled offline duration; initial status OFF and cold; no observed states used in optimization.",
              "startup_units":"Multiples of one full-load operating hour at fuel/CO2 prices of the start hour.",
              "case_comparability":"Full 8784-hour perfect-foresight optimization, same availability and scoring mask; variants not combined with new Pmax caps.",
              "post_hoc_exploration":True,"scenarios":cases}
    (OUTPUT/"settings.json").write_text(json.dumps(settings,indent=2),encoding="utf-8")
    print("Best examples by family and mode:",flush=True)
    for (family,mode),g in table.groupby(["family","mode"]):
        print(g.sort_values("mae_mw")[["family","mode","eta_min","startup_hours","online_adder","marginal_adder","hot","warm","mae_mw","modeled_online_hours","modeled_starts"]].head(2).to_string(index=False))
    plot(table)


def plot(table):
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False})
    fig,axes=plt.subplots(1,3,figsize=(15,5.3),constrained_layout=True)
    colors=["#b74824","#286b8e","#27917e"]
    for startup,color in zip(STARTS,colors):
        part=table.loc[table.family.eq("partload_efficiency")&table["mode"].eq("mso")&table.startup_hours.eq(startup)].sort_values("eta_min")
        axes[0].plot(part.eta_min*100,part.mae_mw,marker="o",color=color,label=f"S = {startup:g} Volllast-h")
        online=table.loc[table.family.eq("online_cost")&table["mode"].eq("mso")&table.startup_hours.eq(startup)].sort_values("online_adder")
        axes[1].plot(online.online_adder,online.mae_mw,marker="o",color=color,label=f"S = {startup:g} Volllast-h")
    axes[0].set_title("1 · Wirkungsgrad bei Mindestlast")
    axes[0].set_xlabel("MSO-Wirkungsgrad [%]\nVolllastwirkungsgrad konstant 60 %")
    axes[0].set_xticks([35,40,45,50,55])
    axes[0].axvline(50,color="#888",ls=":",lw=1)
    axes[1].set_title("2 · Zusätzliche Kosten des Onlinezustands")
    axes[1].set_xlabel("Zuschlag zu B/K [€/(MW · An-Stunde)]\nUnabhängig von der erzeugten Menge")
    axes[1].set_xticks([0,2,4,6,8,10])
    for adder,color in zip([0.,5.,10.],colors):
        warm=table.loc[table.family.eq("downtime_cost")&table["mode"].eq("mso")&table.marginal_adder.eq(adder)].sort_values("hot",ascending=False)
        axes[2].plot(range(len(warm)),warm.mae_mw,marker="o",color=color,label=f"Laufender Zuschlag {adder:g} €/MWh")
    axes[2].set_title("3 · Startkosten nach Stillstandsdauer")
    axes[2].set_xticks(range(5),["1 / 1 / 1","0,5 / 0,75 / 1","0,25 / 0,5 / 1","0,1 / 0,5 / 1","0 / 0,5 / 1"],rotation=25,ha="right",fontsize=8)
    axes[2].set_xlabel("Heiß / Warm / Kalt [Volllaststunden]\nHeiß ≤6 h; warm ≤24 h; kalt >24 h Stillstand")
    for ax in axes:
        ax.set_ylabel("MAE [MW] – kleiner ist besser")
        ax.grid(alpha=.2)
        ax.legend(fontsize=8,frameon=False)
    fig.suptitle("Irsching 4 · Weitere Parameter: Durchfahren und Wiederanlaufen",fontsize=16)
    fig.supxlabel("2024 · 5.987 identische Bewertungsstunden · MSO 30 % · Start/Stopp über MSO in allen drei Panels\nLinks/Mitte: kein zusätzlicher €/MWh-Zuschlag. Rechts: Wirkungsgrade 60/50 %. Alle Werte sind Sensitivitätsannahmen, keine identifizierten Anlagenparameter.",fontsize=9)
    for ext in ["png","pdf"]:
        fig.savefig(OUTPUT/f"additional_sensitivities.{ext}",dpi=180)
    plt.close(fig)


if __name__=="__main__":
    main()
