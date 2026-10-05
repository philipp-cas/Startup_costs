"""Reproducible diagnostic figures from the completed empirical 2024 run."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path(__file__).resolve().parent / "results/empirical_2024")
    args = parser.parse_args()
    metrics = pd.read_csv(args.results / "metrics.csv")
    selected = pd.read_csv(args.results / "selected_parameters.csv")
    grid = pd.read_csv(args.results / "calibration_grid.csv")
    test = metrics.loc[(metrics.window == "test") & (metrics["sample"] == "primary")]
    ids = selected.unit_id.tolist()
    names = selected.unit_name.str.replace("Hamm-Uentrop Block", "Hamm-Uentrop", regex=False).tolist()
    base = test.loc[test.variant.eq("without_startup")].set_index("unit_id").reindex(ids)
    fixed = test.loc[test.variant.eq("fixed_startup")].set_index("unit_id").reindex(ids)
    fitted = test.loc[test.variant.eq("selected_startup")].set_index("unit_id").reindex(ids)
    y = np.arange(len(ids))
    fig, ax = plt.subplots(figsize=(10, 7))
    ax.barh(y - .25, base.mae_mw, .23, label="S = 0", color="#4477AA")
    ax.barh(y, fixed.mae_mw, .23, label="S = 80 EUR/MW (feste Referenz)", color="#228833")
    ax.barh(y + .25, fitted.mae_mw, .23, label="S im ersten Halbjahr gewählt", color="#EE7733")
    ax.set_yticks(y, names)
    ax.invert_yaxis()
    ax.set_xlabel("Mittlerer absoluter Erzeugungsfehler (MW); kleiner ist besser")
    ax.set_title("Sieben Anlagen: Vergleich Juli–Dezember 2024", loc="left", weight="bold")
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.1), ncol=1, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", alpha=.15)
    ax.set_axisbelow(True)
    fig.text(.02, .015, "Identische Bewertungsstunden je Anlage. Hamm 10: keine Kalibrierung mangels Trainingsstunden.\n"
             "Vorläufige technische Parameter; Ex-post-Optimierung; keine vollständig unabhängige oder kausale Validierung.", fontsize=9)
    fig.tight_layout(rect=(0, .1, 1, 1))
    fig.savefig(args.results / "test_comparison.png", dpi=180)
    fig.savefig(args.results / "test_comparison.pdf")
    plt.close(fig)

    fig, axes = plt.subplots(4, 2, figsize=(10, 10.5))
    for ax, uid, name in zip(axes.flat, ids, names):
        g = grid.loc[grid.unit_id.eq(uid)]
        chosen = selected.loc[selected.unit_id.eq(uid)].iloc[0]
        if g.mae_mw.notna().any():
            ax.plot(g.startup_cost_eur_per_mw, g.mae_mw, color="#4477AA", marker=".")
            ax.axvline(chosen.selected_startup_eur_per_mw, color="#EE7733", linestyle="--")
        else:
            ax.text(.1, .5, "Keine gültigen Trainingsstunden", transform=ax.transAxes)
        ax.set_title(name, loc="left")
        ax.set_xlabel("S (EUR/MW pro Start)")
        ax.set_ylabel("Trainings-MAE (MW)")
        ax.grid(alpha=.15)
        ax.spines[["top", "right"]].set_visible(False)
    axes.flat[-1].axis("off")
    axes.flat[-1].text(.02, .8, "Januar–Juni 2024\nGestrichelt: gewählter Gridwert\n\n"
                      "Die Kurven zeigen die Empfindlichkeit\nder Anpassung, keine Konfidenzintervalle.\n"
                      "Technische Parameter sind vorläufig.", va="top", fontsize=10)
    fig.suptitle("Wie eindeutig bestimmt das Training den Startkostenparameter?", x=.07, ha="left", weight="bold")
    fig.tight_layout(rect=(0, 0, 1, .97))
    fig.savefig(args.results / "calibration_profiles.png", dpi=180)
    fig.savefig(args.results / "calibration_profiles.pdf")
    plt.close(fig)
    print(f"Figures: {args.results}")


if __name__ == "__main__":
    main()
