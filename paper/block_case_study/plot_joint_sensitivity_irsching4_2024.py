"""Compact figures from saved paired whole-year experiments."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
import numpy as np
import pandas as pd

OUTPUT = Path(__file__).resolve().parent / "results" / "joint_sensitivity_irsching4_2024"
BLUE, ORANGE, GREEN = "#246b8c", "#bf532d", "#267862"


def save(fig, name):
    for ext in ("png", "pdf"):
        fig.savefig(OUTPUT / f"{name}.{ext}", dpi=185)
    plt.close(fig)


def subtitle(fig, text):
    fig.supxlabel(text, fontsize=9)


def paired_scatter(global_pairs, reference):
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 6.1), constrained_layout=True)
    lo = min(global_pairs.mae_mw_with.min(), global_pairs.mae_mw_without.min())-5
    hi = max(global_pairs.mae_mw_with.max(), global_pairs.mae_mw_without.max(), 121)+5
    norm = plt.Normalize(.1, 3)
    for ax, kind, title in zip(axes, ["per_mwh", "per_online_mw_hour"],
                               ["Zusatzkosten je MWh", "Zusatzkosten je MW Kapazität und An-Stunde"]):
        g = global_pairs.loc[global_pairs.cost_type.eq(kind)]
        ax.fill_between([lo, hi], [lo, hi], lo, color=GREEN, alpha=.06)
        ax.plot([lo, hi], [lo, hi], color="#555", lw=1, ls="--")
        sc = ax.scatter(g.mae_mw_without, g.mae_mw_with, c=g.startup_hours,
                        cmap="viridis", norm=norm, s=29, alpha=.85, edgecolor="white", linewidth=.3)
        ax.scatter(reference.mae_mw_without, reference.mae_mw_with, marker="X", color=ORANGE,
                   s=100, edgecolor="white", label="Ursprüngliche Annahmen", zorder=4)
        ax.set(xlim=(lo, hi), ylim=(lo, hi), xlabel="MAE ohne Startkosten [MW]",
               ylabel="MAE mit Startkosten [MW]", title=title)
        ax.set_aspect("equal", adjustable="box")
        ax.text(.04, .96, f"Startkosten verbessern MAE:\n{(g.delta_mae_mw < -1e-8).sum()} von {len(g)} Kombinationen",
                transform=ax.transAxes, va="top", fontsize=10,
                bbox=dict(facecolor="white", alpha=.85, edgecolor="none"))
        ax.grid(alpha=.15)
    axes[0].legend(loc="lower right", fontsize=9)
    fig.colorbar(sc, ax=axes, label="Startkosten [Volllaststunden]", shrink=.77, pad=.02)
    fig.suptitle("Irsching 4 · Wann verbessern Startkosten den Erzeugungsfehler?", fontsize=16)
    subtitle(fig, "256 gemeinsam variierte Parametersätze · Punkte unter der Diagonale: Vorteil durch Startkosten\n"
             "2024 · 5.987 identische Bewertungsstunden · inneres Vergleichspaar nur im Startkostenterm verschieden")
    save(fig, "01_paired_startup_comparison")


def conditional_grids(pairs, settings):
    fig, axes = plt.subplots(1, 2, figsize=(14, 7), constrained_layout=True)
    a = pairs.query("stage == 'refine_cost'")
    b = pairs.query("stage == 'refine_down'")
    bound = max(abs(pd.concat([a.delta_mae_mw, b.delta_mae_mw])).max(), 1)
    norm = TwoSlopeNorm(vmin=-bound, vcenter=0, vmax=bound)
    anchor = settings["refinement_anchor"]
    unit = "€/MWh" if anchor["cost_type"] == "per_mwh" else "€/(MW · An-h)"
    for ax, data, x, label, title in [
            (axes[0], a, "cost_adder", f"Zusätzliche Betriebskosten [{unit}]", "Startkosten × Betriebskosten"),
            (axes[1], b, "minimum_down_hours", "Mindeststillstandszeit [h]", "Startkosten × Mindeststillstandszeit")]:
        grid = data.pivot(index="startup_hours", columns=x, values="delta_mae_mw").sort_index()
        im = ax.imshow(grid.to_numpy(), cmap="RdBu_r", norm=norm, aspect="auto")
        ax.set_xticks(range(len(grid.columns)), [f"{v:g}" for v in grid.columns])
        ax.set_yticks(range(len(grid.index)), [f"{v:g}" for v in grid.index])
        ax.set(xlabel=label, ylabel="Startkosten [Volllaststunden]", title=title)
        for (i, j), value in np.ndenumerate(grid.to_numpy()):
            ax.text(j, i, f"{value:+.1f}" if abs(value)>1e-8 else "0", ha="center", va="center",
                    fontsize=9, color="white" if abs(value) > .58*bound else "black")
        best = data.loc[data.mae_mw_with.idxmin()]
        ax.set_title(f"{title}\nKleinster MAE im Raster: {best.mae_mw_with:.1f} MW", fontsize=12)
    fig.colorbar(im, ax=axes, label="Δ MAE: mit minus ohne Startkosten [MW]", shrink=.80, pad=.02)
    fig.suptitle("Gezielte Vertiefung · Blau: Startkosten verbessern den MAE", fontsize=16)
    footer = (f"Bedingte Raster am besten passenden globalen Parametersatz ({anchor['pair_id']}), übrige Werte jeweils fest:\n"
              f"η voll/min = {anchor['efficiency_full']*100:.1f}/{(anchor['efficiency_full']-anchor['efficiency_drop'])*100:.1f} %, "
              f"MSO = {anchor['mso']*100:.1f} %, Pmax = {anchor['pmax']*100:.1f} %, Mindestlaufzeit = {anchor['minimum_up_hours']} h.\n"
              f"Links: Mindeststillstand {anchor['minimum_down_hours']} h. Rechts: Zuschlag {anchor['cost_adder']:.2f} {unit}. "
              "Jede Zelle: direkter Jahresoptimierer; keine Mittelung wechselnder Parameter.")
    subtitle(fig, footer)
    save(fig, "02_conditional_interactions")


def tradeoff(global_pairs, reference):
    fig, ax = plt.subplots(figsize=(10.5, 6.8), constrained_layout=True)
    bound = max(abs(global_pairs.delta_mae_mw).quantile(.95), 1)
    norm = TwoSlopeNorm(vmin=-bound, vcenter=0, vmax=bound)
    ax.scatter(global_pairs.mae_mw_without, abs(global_pairs.modeled_starts_without-142),
               color="#b9bec4", s=16, alpha=.55, label="Ohne Startkosten")
    for kind, marker, label in [("per_mwh", "o", "Mit Startkosten · Zuschlag je MWh"),
                                 ("per_online_mw_hour", "^", "Mit Startkosten · Zuschlag je An-Stunde")]:
        g = global_pairs.loc[global_pairs.cost_type.eq(kind)]
        sc = ax.scatter(g.mae_mw_with, abs(g.modeled_starts_with-142), c=g.delta_mae_mw,
                        norm=norm, cmap="RdBu_r", marker=marker, s=40,
                        edgecolor="white", linewidth=.35, label=label)
    ax.scatter(reference.mae_mw_with, abs(reference.modeled_starts_with-142),
               color=ORANGE, marker="X", s=120, label="Ursprünglich mit Startkosten", zorder=5)
    best = global_pairs.loc[global_pairs.mae_mw_with.idxmin()]
    ax.scatter(best.mae_mw_with, abs(best.modeled_starts_with-142), marker="*", s=230,
               facecolor="#f5c94e", edgecolor="#333", linewidth=.7, label="Kleinster MAE im globalen Design", zorder=6)
    ax.set(xlabel="Erzeugungsfehler: MAE [MW]", ylabel="Absolute Abweichung der Startzahl von 142",
           title="Erzeugung und Startzahl · Beide Fehler sollen klein sein")
    ax.grid(alpha=.18)
    ax.legend(fontsize=9, loc="upper right")
    fig.colorbar(sc, ax=ax, label="Δ MAE: mit minus ohne Startkosten [MW]", extend="both", pad=.02)
    subtitle(fig, "256 Parametersätze · 2024 · Startzahl nur zwischen unmittelbar aufeinanderfolgenden gültigen Stunden\n"
             "Eine passende Startzahl bedeutet noch keine passenden Startzeitpunkte. Keine unabhängige Validierung.")
    save(fig, "03_generation_and_starts")


def structures(pairs):
    g = pairs.query("stage == 'structure'")
    data = g.pivot(index="pair_id", columns="structure", values="mae_mw_with")
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6.3), constrained_layout=True)
    left = [("mso_year", "direct_year", "Start/Stopp über MSO\nvs. direkte Übergänge"),
            ("warm_mso_2_24", "mso_year", "Heiß/Warm/Kalt · 2/24 h\nvs. einheitliche Startkosten"),
            ("warm_mso_6_24", "mso_year", "Heiß/Warm/Kalt · 6/24 h\nvs. einheitliche Startkosten"),
            ("warm_mso_12_48", "mso_year", "Heiß/Warm/Kalt · 12/48 h\nvs. einheitliche Startkosten")]
    right = [(f"mso_{h}h", "mso_year", f"{h} h Preisvoraussicht\nvs. gesamtes Jahr") for h in [24, 48, 72]]
    for ax, specs, title in zip(axes, [left, right], ["Übergänge und Startkostentypen", "Begrenzter Planungshorizont"]):
        for i, (variant, reference, label) in enumerate(specs):
            delta = (data[variant]-data[reference]).sort_index()
            ax.scatter(delta, i+np.linspace(-.15, .15, len(delta)), s=25, color=BLUE, alpha=.7)
            ax.scatter(delta.median(), i, marker="|", s=240, color="black", linewidth=2.2,
                       label="Median der 13 Fälle" if i==0 else None, zorder=5)
            ax.scatter(delta.loc["original"], i, marker="D", s=48, color=ORANGE,
                       label="Ursprüngliche Parameter" if i==0 else None, zorder=6)
        ax.axvline(0, color="#444", lw=1, ls="--")
        ax.set_yticks(range(len(specs)), [s[2] for s in specs], fontsize=9)
        ax.invert_yaxis()
        ax.set(xlabel="Änderung des MAE [MW] · negativ ist besser", title=title)
        ax.grid(axis="x", alpha=.18)
        ax.legend(fontsize=8, loc="best")
    fig.suptitle("Zusätzliche Modellvarianten · Gleiche Parameter innerhalb jedes Vergleichs", fontsize=15)
    subtitle(fig, "Original + 12 über die MAE-Rangfolge verteilte Parametersätze; keine repräsentative Häufigkeitsschätzung. Alle Punkte mit Startkosten.\n"
             "Heiß/Warm/Kalt: 0,5/0,75/1 × Startkosten; Schwellen beziehen sich auf modellierte Stillstandsdauer.\n"
             "Rechts: Neuplanung alle 24 h mit Zustandsübergabe; perfekte Voraussicht innerhalb des Fensters, keine simulierten Prognosefehler.")
    save(fig, "04_model_structure_comparison")


def main():
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    pairs = pd.read_csv(OUTPUT / "paired_results.csv")
    settings = json.loads((OUTPUT / "settings.json").read_text())
    global_pairs = pairs.query("stage == 'global'")
    reference = pairs.query("stage == 'reference'").iloc[0]
    paired_scatter(global_pairs, reference)
    conditional_grids(pairs, settings)
    tradeoff(global_pairs, reference)
    structures(pairs)
    print(f"Four PNG/PDF figures written to {OUTPUT}", flush=True)


if __name__ == "__main__":
    main()
