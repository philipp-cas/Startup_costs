"""Plot the annual comparison with prescribed technical parameters, without calibration."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path(__file__).resolve().parent / "results/fixed_parameters_2024")
    args = parser.parse_args()
    comparison = pd.read_csv(args.results / "comparison.csv")
    names = comparison.unit_name.str.replace("Hamm-Uentrop Block", "Hamm-Uentrop", regex=False)
    y = np.arange(len(comparison))
    fig, axes = plt.subplots(1, 2, figsize=(12, 6), sharey=True)
    for ax, field, title, label in zip(axes, ["mae_mw", "f1"],
        ["Erzeugungsfehler: kleiner ist besser", "Onlinezustand: höher ist besser"],
        ["Mittlerer absoluter Fehler (MW)", "F1-Wert"]):
        ax.barh(y - .19, comparison[f"{field}_without_startup"], .36, label="Ohne Startkosten", color="#4477AA")
        ax.barh(y + .19, comparison[f"{field}_with_startup"], .36, label="Startkosten = eine Volllaststunde", color="#EE7733")
        ax.set_yticks(y, names)
        ax.set_title(title, loc="left", fontsize=11)
        ax.set_xlabel(label)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="x", alpha=.15)
        ax.set_axisbelow(True)
    axes[0].invert_yaxis()
    axes[1].set_xlim(0, 1)
    fig.suptitle("Jahresvergleich 2024 · feste Parameter für alle sieben Anlagen", x=.03, ha="left", weight="bold")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(.55, .09), ncol=2, frameon=False)
    fig.text(.03, .015, "Volllastwirkungsgrad 60 % · Mindestleistung 30 % · Wirkungsgrad bei Mindestleistung 50 %.\n"
             "Identische Bewertungsstunden je Anlage; keine Kalibrierung. Einsatz mit vollständiger Kenntnis der realisierten Preise und Ausfälle.", fontsize=9)
    fig.tight_layout(rect=(0, .15, 1, .95))
    fig.savefig(args.results / "annual_comparison.png", dpi=180)
    fig.savefig(args.results / "annual_comparison.pdf")
    plt.close(fig)
    print(f"Figure: {args.results / 'annual_comparison.png'}")


if __name__ == "__main__":
    main()
