"""Additive MAE attribution and observed/model time-series examples; no refitting."""
import hashlib
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

from analyze_irsching4_fit import inputs, ROOT
from dispatch_error_attribution import attribute_errors, runs, LABELS, GROUPS

SOURCE = ROOT / "results" / "additional_parameters_irsching4_2024"
OUTPUT = ROOT / "results" / "mae_attribution_irsching4_2024"
COLORS = {"false_online": "#bc4c3a", "false_offline": "#327dac",
          "both_online": "#bc9234", "both_offline": "#92989e"}
GROUP_LABELS = {"false_online": "Nur Modell an", "false_offline": "Nur Realität an",
                "both_online": "Beide an: Leistungsabweichung", "both_offline": "Beide aus: Restabweichung"}


def save(fig, filename):
    for ext in ("png", "pdf"):
        fig.savefig(OUTPUT / f"{filename}.{ext}", dpi=185)
    plt.close(fig)


def plot_overview(attribution, summaries):
    fig, axes = plt.subplots(2, 1, figsize=(13, 10.8), constrained_layout=True,
                             gridspec_kw={"height_ratios": [1, 2.8]})
    table = attribution.groupby(["startup_hours", "group"]).mae_contribution_mw.sum().unstack(fill_value=0)
    left = np.zeros(3)
    for group in COLORS:
        values = table[group].to_numpy()
        axes[0].barh(range(3), values, left=left, color=COLORS[group], label=GROUP_LABELS[group], height=.6)
        for i, value in enumerate(values):
            if value > 3:
                axes[0].text(left[i]+value/2, i, f"{value:.1f}", ha="center", va="center", color="white", fontsize=11)
        left += values
    for i, value in enumerate(left):
        axes[0].text(value+1, i, f"{value:.1f} MW", va="center", fontweight="bold")
    axes[0].set_yticks(range(3), ["Keine Startkosten", "0,5 Volllaststunden", "1 Volllaststunde"])
    axes[0].invert_yaxis()
    axes[0].set(xlim=(0, left.max()*1.22), xlabel="Beiträge zum gesamten MAE [MW] · Summe = MAE")
    axes[0].legend(loc="lower center", bbox_to_anchor=(.5, 1.01), ncol=2, frameon=False, fontsize=10)
    detail = attribution.loc[attribution.startup_hours.eq(1.) & attribution.mae_contribution_mw.gt(0)].sort_values("mae_contribution_mw", ascending=False)
    axes[1].barh(range(len(detail)), detail.mae_contribution_mw, color=[COLORS[x] for x in detail.group], height=.68)
    axes[1].set_yticks(range(len(detail)), detail.label, fontsize=10)
    for i, row in enumerate(detail.itertuples()):
        axes[1].text(row.mae_contribution_mw+.25, i,
                     f"{row.mae_contribution_mw:.1f} MW  |  {row.error_share_percent:.1f} %  |  {row.hours:,} h".replace(",", "."),
                     va="center", fontsize=10)
    axes[1].invert_yaxis()
    axes[1].set(xlim=(0, detail.mae_contribution_mw.max()*1.8),
                xlabel="Beitrag zum gesamten MAE [MW]", title="1 Volllaststunde · Welche Fehlerbilder verursachen wie viel MAE?")
    for ax in axes:
        ax.grid(axis="x", alpha=.15)
        ax.set_axisbelow(True)
    s = summaries.loc[summaries.startup_hours.eq(1.)].iloc[0]
    fig.suptitle("Irsching 4 · Woher kommt der Erzeugungsfehler?", fontsize=17)
    fig.supxlabel(
        f"2024 · 5.987 identische Bewertungsstunden · An ab 10 MW · Modell {s.modeled_online_hours:.0f} vs. Realität 2.008 An-Stunden\n"
        "Wirkungsgrade 60/50 %, MSO 30 %, Zusatzkosten 6 €/(MW · An-h), Start/Stopp über MSO.\n"
        "Jede Stunde genau einer Kategorie zugeordnet. Beiträge = Fehlerbetrag / 5.987; keine kausale Zerlegung.\n"
        "Läufe ohne Überschneidung können auch vollständig verschobene Einsätze sein. Keine Zuordnung über Bewertungsgrenzen hinweg.", fontsize=9)
    save(fig, "01_mae_contributions")


def select_examples(detail):
    totals = detail.groupby("category").absolute_error_mw.sum()
    # One illustration each for missing episodes, timing/duration, bridging and power.
    choices = []
    for candidates in [["missed_run", "extra_run"], ["early_start", "late_start", "early_stop", "late_stop"],
                        ["bridged_pause", "interrupted_run"], ["both_online_high", "both_online_low"]]:
        available = [x for x in candidates if totals.get(x, 0) > 0]
        if available:
            category = max(available, key=lambda x: totals[x])
            segments = runs(detail.category.eq(category))
            a, b = max(segments, key=lambda ab: detail.absolute_error_mw.iloc[ab[0]:ab[1]].sum())
            # Show context within the same valid segment, without crossing censored boundaries.
            segment_lo, segment_hi = next((lo, hi) for lo, hi in runs(detail.valid) if lo <= a < hi)
            middle = (a+b)//2
            lo = max(segment_lo, min(a-12, middle-36))
            hi = min(segment_hi, max(b+12, middle+36))
            if hi-lo > 120:
                lo, hi = max(segment_lo, middle-60), min(segment_hi, middle+60)
            choices.append(dict(category=category, run_start=a, run_end=b, plot_start=lo, plot_end=hi))
    return choices


def plot_examples(detail, choices):
    fig, axes = plt.subplots(len(choices), 1, figsize=(14, 3.1*len(choices)), constrained_layout=True, squeeze=False)
    records = []
    for ax, example in zip(axes.flat, choices):
        g = detail.iloc[example["plot_start"]:example["plot_end"]]
        a, m = g.generation_mw, g.model_mw
        ax.plot(g.index, a, color="#222", label="Beobachtet", lw=1.8, drawstyle="steps-post")
        ax.plot(g.index, m, color="#b44a2c", label="Modell · 1 Volllaststunde", lw=1.7, drawstyle="steps-post")
        group = g.category.map(GROUPS)
        # One rectangle per hourly observation, respecting the exact step interval.
        for t, row in g.iterrows():
            if row.absolute_error_mw > 1e-8:
                ax.fill_between([t, t+pd.Timedelta(hours=1)], [row.generation_mw]*2, [row.model_mw]*2,
                                color=COLORS[GROUPS[row.category]], alpha=.25, linewidth=0)
        target = g.category.eq(example["category"])
        for a0, b0 in runs(target):
            ax.axvspan(g.index[a0], g.index[b0-1]+pd.Timedelta(hours=1), color=COLORS[GROUPS[example["category"]]], alpha=.07)
        contribution = g.loc[target, "absolute_error_mw"].sum()/5987
        ax.set_title(f"{LABELS[example['category']]} · {target.sum()} h dieses Typs im Ausschnitt → {contribution:.2f} MW Jahres-MAE", fontsize=12, loc="left")
        locator = mdates.AutoDateLocator(minticks=4, maxticks=8)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
        ax.set(ylabel="Erzeugung [MW]", ylim=(-15, 625), xlim=(g.index[0], g.index[-1]+pd.Timedelta(hours=1)))
        ax.grid(alpha=.15)
        records.append(dict(category=example["category"], window_start_utc=str(g.index[0]), window_end_utc=str(g.index[-1]),
                            target_hours=int(target.sum()), target_mae_contribution_mw=float(contribution)))
    handles, labels = axes.flat[0].get_legend_handles_labels()
    handles += [Patch(facecolor=COLORS[k], alpha=.35, label=GROUP_LABELS[k]) for k in ["false_online", "false_offline", "both_online"]]
    axes.flat[0].legend(handles=handles, loc="lower left", bbox_to_anchor=(0, 1.16),
                        ncol=3, frameon=False, fontsize=10)
    fig.suptitle("Was die Fehlerkategorien bedeuten · Zeitreihenbeispiele", fontsize=17)
    fig.supxlabel("Zeitstempel in UTC · Farbig markiert ist die Abweichung zwischen Modell und Beobachtung.\n"
                  "Gezielt gewählte große Fehlerblöcke je Typ, keine repräsentativen Wochen; alle gezeigten Stunden werden bewertet.", fontsize=9)
    save(fig, "02_error_examples")
    return records


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    _, _, base, _ = inputs()
    metrics = pd.read_csv(SOURCE / "results.csv")
    selected = metrics.loc[metrics.family.eq("online_cost") & metrics["mode"].eq("mso") & metrics.online_adder.eq(6.)].sort_values("startup_hours")
    assert selected.startup_hours.tolist() == [0., .5, 1.]
    powers = np.load(SOURCE / "power_paths.npz")
    tables, paths = [], []
    for row in selected.itertuples():
        q = pd.Series(powers[row.scenario], index=base.index)
        table, hourly = attribute_errors(base.generation_mw, q, base.valid_for_evaluation.astype(bool))
        np.testing.assert_allclose(table.mae_contribution_mw.sum(), row.mae_mw, atol=1e-9)
        table["startup_hours"] = row.startup_hours
        tables.append(table)
        paths.append(hourly.assign(startup_hours=row.startup_hours))
        print(f"\nS={row.startup_hours}: MAE={row.mae_mw:.4f}")
        print(table.loc[table.hours.gt(0), ["category", "hours", "mae_contribution_mw", "error_share_percent"]].sort_values("mae_contribution_mw", ascending=False).to_string(index=False))
    all_tables = pd.concat(tables, ignore_index=True)
    all_tables.to_csv(OUTPUT / "error_contributions.csv", index=False)
    pd.concat(paths).to_csv(OUTPUT / "hourly_attribution.csv.gz", index_label="timestamp_utc", compression="gzip")
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    plot_overview(all_tables, selected)
    detail = paths[-1]
    examples = plot_examples(detail, select_examples(detail))
    settings = dict(unit="Irsching 4", year=2024, primary_evaluation_hours=5987, online_threshold_mw=10,
                    matched_configuration=dict(efficiency_full=.6, efficiency_minimum=.5, mso=.3,
                        pmax=1., additional_online_cost_eur_per_mw_hour=6., startup_hours=[0., .5, 1.],
                        transition="one hour at MSO on startup/shutdown; full-year perfect foresight"),
                    contribution_definition="sum of absolute errors in category divided by ALL 5987 evaluation hours",
                    categories=LABELS,
                    interpretation="Disjoint descriptive error patterns, not causal attribution to startup costs or other parameters",
                    temporal_matching="Contiguous ON runs within each contiguous valid segment, classified by overlap; no nearest-start matching",
                    censored_edges="Leading/trailing mismatches whose owning run touches a segment edge remain unclassified at boundary",
                    nonoverlap="Complete runs without overlap; can also represent wholly displaced episodes, not proof of an independently extra/missed physical start",
                    example_selection="Largest total absolute error block within each chosen category, clipped to at most 120h with context",
                    examples=examples,
                    source_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in [SOURCE/"results.csv", SOURCE/"power_paths.npz", ROOT/"results/fixed_parameters_2024/dispatch_2024.csv",
                                  ROOT/"dispatch_error_attribution.py", ROOT/"analyze_irsching4_mae_attribution.py"]})
    (OUTPUT / "settings.json").write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved two figures (PNG/PDF) to {OUTPUT}")


if __name__ == "__main__":
    main()
