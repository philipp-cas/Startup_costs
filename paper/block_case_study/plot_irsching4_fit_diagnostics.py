"""Three explanatory figures for the exploratory full-year sensitivity analysis."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd

from analyze_irsching4_fit import inputs, OUTPUT

COLORS = ["#b74824", "#286b8e", "#27917e", "#9460a0"]


def number(x, digits=1):
    return f"{x:.{digits}f}".replace(".", ",")


def save(fig, name):
    for ext in ["png", "pdf"]:
        fig.savefig(OUTPUT / f"{name}.{ext}", dpi=180)
    plt.close(fig)


def main():
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    table = pd.read_csv(OUTPUT / "parameter_results.csv")
    profiles = pd.read_csv(OUTPUT / "profile_results.csv")
    all_results = pd.concat([table, profiles], ignore_index=True).set_index("scenario")
    keys = ["unrestricted_eta0.60_mso0.30_s1.00_adder0", "mso_eta0.60_mso0.30_s1.00_adder0",
            "unrestricted_eta0.60_mso0.30_s1.00_adder5", "mso_eta0.60_mso0.30_s0.50_adder10",
            "profile_2h_eta0.60_mso0.30_s0.25_adder10", "profile_2h_eta0.60_mso0.30_s0.50_adder10"]
    chosen = all_results.loc[keys].copy()
    chosen[[c for c in chosen.columns if not c.startswith(("h1_", "h2_"))]].to_csv(OUTPUT / "selected_results.csv", encoding="utf-8-sig")

    # 1. Paired error attribution: quantitative mechanism, not just better-looking shapes.
    fig, axes = plt.subplots(1, 2, figsize=(12.8, 5.3), constrained_layout=True)
    ax = axes[0]
    reference = all_results.loc[keys[:2]]
    bottom = np.zeros(2)
    fields = [("false_online", "Modell an, real aus", COLORS[0]),
              ("false_offline", "Modell aus, real an", "#e3a046"),
              ("both_online", "Beide an: Mengenfehler", COLORS[1]),
              ("both_offline", "Beide aus: Restfehler", "#aaaaaa")]
    for field, label, color in fields:
        values = reference.mae_mw.to_numpy() * reference[field + "_error_share_percent"].to_numpy() / 100
        ax.bar([0, 1], values, bottom=bottom, color=color, label=label, width=.58)
        for i, value in enumerate(values):
            if value > 3:
                ax.text(i, bottom[i]+value/2, number(value), ha="center", va="center", color="white" if field != "false_offline" else "black", fontweight="bold")
        bottom += values
    for i, value in enumerate(bottom):
        ax.text(i, value+2, number(value), ha="center", fontweight="bold", fontsize=13)
    ax.set_xticks([0, 1], ["Bisheriges\nModell", "Start/Stopp\nüber MSO"])
    ax.set_ylim(0, 150)
    ax.set_ylabel("Beitrag zum MAE [MW]")
    ax.set_title("Der Fehler bleibt überwiegend bei falschem Betrieb")
    ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(0, -.14), ncol=2, frameon=False)
    changes = pd.read_csv(OUTPUT / "ramp_error_change.csv")
    changes = changes.set_index("category").loc[["additional_online", "additional_offline", "both_online_lower_output"]]
    ax = axes[1]
    values = changes.delta_mae_mw.to_numpy()
    labels = [f"Zusätzlich an\n({changes.iloc[0].hours:.0f} h)",
              f"Zusätzlich aus\n({changes.iloc[1].hours:.0f} h)",
              f"Beide an, weniger Erzeugung\n({changes.iloc[2].hours:.0f} h)"]
    ax.barh(range(3), values, color=[COLORS[0], COLORS[2], COLORS[2]], height=.55)
    for i, value in enumerate(values):
        ax.text(value + (.12 if value > 0 else -.12), i, ("+" if value>0 else "")+number(value,2),
                va="center", ha="left" if value>0 else "right", fontweight="bold")
    ax.set_yticks(range(3), labels)
    ax.invert_yaxis()
    ax.axvline(0, color="#444444", lw=1)
    ax.set_xlim(-2.8, 5.2)
    ax.set_xlabel("Änderung des gesamten MAE [MW]")
    ax.set_title("Zusätzliche An-Stunden überwiegen die Entlastung")
    ax.text(.5, -.2, f"Netto: +{number(values.sum(),2)} MW; 95,2 % der Stunden unverändert", transform=ax.transAxes, ha="center", fontsize=10)
    fig.suptitle("1 · Warum die MSO-Zwischenstufe den MAE erhöht", fontsize=16)
    fig.supxlabel("Irsching 4 · 2024 · 5.987 identische Bewertungsstunden · MSO 30 % · Startkosten 1 Volllaststunde", fontsize=9)
    save(fig, "01_ramp_error_mechanism")

    # 2. A controlled factorial comparison: every cell uses the same sample and prices.
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 6.2), sharey=True, constrained_layout=True)
    for ax, mode, title in zip(axes, ["unrestricted", "mso"], ["Bisherige direkte Übergänge", "Start/Stopp über MSO"]):
        keep = table["mode"].eq(mode) & table.efficiency_full.eq(.6) & table.mso.eq(.3) & table.startup_hours.isin([0., .25, .5, 1.])
        grid = table.loc[keep].pivot(index="operating_markup_eur_per_mwh", columns="startup_hours", values="mae_mw")
        im = ax.imshow(grid, cmap="YlOrRd", vmin=60, vmax=140, aspect="auto")
        for (i,j), val in np.ndenumerate(grid.to_numpy()):
            ax.text(j,i,number(val),ha="center",va="center",color="white" if val>112 else "#202020",fontsize=12)
        ax.set_xticks(range(4), ["0", "0,25", "0,5", "1"])
        ax.set_yticks(range(len(grid)), [number(v,0) for v in grid.index])
        ax.set_xlabel("Startkosten [Volllaststunden]")
        ax.set_title(title)
        ax.add_patch(Rectangle((2.5,-.5),1,1,fill=False,edgecolor="#236ca4",linewidth=2.5))
    axes[0].set_ylabel("Zusätzliche laufende Kosten [€/MWh]")
    fig.colorbar(im, ax=axes, shrink=.85, label="MAE [MW] – kleiner ist besser")
    fig.suptitle("2 · Der Nutzen von Startkosten hängt von den laufenden Kosten ab", fontsize=15)
    fig.supxlabel("η Volllast 60 % · η MSO 50 % · MSO 30 % · Blau umrandet: bisherige Annahmen\nDer Zuschlag erhöht nur die laufenden Kosten; die Startkostenbasis bleibt unverändert. Nachträgliche Sensitivität auf 2024.",fontsize=9)
    save(fig, "02_cost_startup_sensitivity")

    # 3. Two different mechanisms: profitability versus transition shape.
    fig, axes = plt.subplots(1, 2, figsize=(12.8, 5.4), constrained_layout=True)
    ax=axes[0]
    for start,color in zip([0.,.5,1.],COLORS):
        subset=table.loc[table["mode"].eq("mso") & table.mso.eq(.3) & table.startup_hours.eq(start) & table.operating_markup_eur_per_mwh.eq(0)].sort_values("efficiency_full")
        ax.plot(subset.efficiency_full*100,subset.mae_mw,marker="o",color=color,label=f"Startkosten {number(start)} Volllast-h")
    ax.set_xticks([52,54,56,58,60])
    ax.set_xlabel("Angenommener Volllastwirkungsgrad [%]")
    ax.set_ylabel("MAE [MW]")
    ax.set_title("Auch höhere Brennstoffkosten verändern den Fit stark")
    ax.legend(fontsize=9,frameon=False)
    ax.grid(alpha=.2)
    ax.text(.5,-.21,"MSO-Zwischenstufe; η bei MSO jeweils 10 Prozentpunkte niedriger.\nKein laufender Zuschlag. Keine Schätzung des tatsächlichen Wirkungsgrads.",transform=ax.transAxes,ha="center",fontsize=8)
    ax=axes[1]
    for mode,label,color in zip(["unrestricted","mso","profile_1h","profile_2h"],
            ["Direkte Übergänge", "MSO-Zwischenstufe", "1 Übergangsstunde bei 15 %", "2 Übergangsstufen: 15 / 75 %"],COLORS):
        sub=all_results.loc[all_results["mode"].eq(mode) & all_results.efficiency_full.eq(.6) & all_results.mso.eq(.3)
                           & all_results.operating_markup_eur_per_mwh.eq(10) & all_results.startup_hours.isin([0.,.25,.5,1.])].sort_values("startup_hours")
        ax.plot(sub.startup_hours,sub.mae_mw,marker="o",color=color,label=label)
    ax.set_xticks([0,.25,.5,1.],["0","0,25","0,5","1"])
    ax.set_xlabel("Startkosten [Volllaststunden]")
    ax.set_ylabel("MAE [MW]")
    ax.set_title("Anfahrprofile helfen bei angepasster Wirtschaftlichkeit")
    ax.legend(fontsize=8,frameon=False,loc="upper right")
    ax.grid(alpha=.2)
    ax.text(.5,-.21,"η Volllast 60 % / MSO 50 %; laufender Zuschlag +10 €/MWh.\nProfile aus 2024 motiviert; Übergangskosten unter MSO nur modelliert.",transform=ax.transAxes,ha="center",fontsize=8)
    fig.suptitle("3 · Wirtschaftlichkeit und Anfahrform getrennt betrachten",fontsize=16)
    fig.supxlabel("Irsching 4 · gleichbleibende 5.987 Bewertungsstunden · explorative Ergebnisse, keine unabhängige Validierung",fontsize=9)
    save(fig,"03_efficiency_and_profile_sensitivity")

    # Machine-readable key findings, without an additional prose report.
    saved,unit,base,fuel=inputs()
    valid=base.valid_for_evaluation.astype(bool)
    false_full=valid & base.generation_mw.lt(10) & base.action.eq("ON_MAX")
    abs_error=(base.power_mw-base.generation_mw).abs()
    best=all_results.sort_values("mae_mw").iloc[0]
    findings={"tested_scenarios":len(all_results),"evaluated_hours":int(valid.sum()),
              "unchanged_hours_after_mso_rule":5699,"false_online_full_load_hours":int(false_full.sum()),
              "false_online_full_load_share_of_total_error_percent":float(abs_error.loc[false_full].sum()/abs_error.loc[valid].sum()*100),
              "best_annual_mae_scenario":best.name,"best_mae_mw":float(best.mae_mw),
              "best_bias_mw":float(best.bias_mw),"best_starts":int(best.modeled_starts),
              "best_online_hours":int(best.modeled_online_hours),"observed_starts":142,"observed_online_hours":2008,
              "interpretation":"Exploratory grid on already inspected data. Cost markup and efficiency are not identified physical parameters."}
    (OUTPUT/"key_findings.json").write_text(json.dumps(findings,indent=2),encoding="utf-8")
    print(json.dumps(findings,indent=2))


if __name__=="__main__":
    main()
