"""Small ramp sensitivity: one figure and CSV results, no additional report."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from optimization import optimize_dispatch
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "results" / "fixed_parameters_2024"
OUTPUT = ROOT / "results" / "ramp_irsching4_2024"
UID = "11WD2IRG4000061X"
LABELS = {"unrestricted": "Bisheriges Modell", "startup_mso": "Start über MSO",
          "startup_shutdown_mso": "Start und Stopp über MSO"}


def profiles(q, valid, kind):
    on = q.ge(10)
    if kind == "start":
        events = on & ~on.shift(fill_value=False)
        offsets = [-1, 0, 1, 2, 3]
    else:
        events = ~on & on.shift(fill_value=False)
        offsets = [-3, -2, -1, 0, 1]
    for offset in offsets:
        events &= valid.shift(-offset, fill_value=False)
    windows = pd.DataFrame({k: q.shift(-k).loc[events].to_numpy() / 576 * 100 for k in offsets})
    return windows


def main():
    d = pd.read_csv(SOURCE / "dispatch_2024.csv")
    d = d.loc[d.unit_id.eq(UID)].copy()
    d.index = pd.to_datetime(d.timestamp_utc, utc=True)
    base = d.loc[d.variant.eq("with_startup")].sort_index()
    config = json.loads((SOURCE / "run_config.json").read_text(encoding="utf-8"))
    unit = next(u for u in config["resolved_units"] if u["unit_id"] == UID)
    valid = base.valid_for_evaluation.astype(bool)
    actual = base.generation_mw
    common = dict(marginal_cost=base.marginal_cost_eur_per_mwh,
                  no_load_cost=base.no_load_cost_eur_per_hour,
                  nominal_capacity_mw=unit["nominal_capacity_mw"],
                  minimum_load_mw=unit["minimum_load_mw"],
                  available_capacity=base.available_capacity_mw,
                  initial_online=config["parameters"]["initial_online"])
    results, metrics, hourly = {}, [], []
    for startup in [0, 1]:
        for mode, label in LABELS.items():
            kwargs = {**common, "startup_cost_eur_per_mw": base.startup_cost_eur_per_mw * startup}
            if mode == "unrestricted":
                result = optimize_dispatch(base.price_eur_per_mwh, **kwargs)
                prior = d.loc[d.variant.eq("with_startup" if startup else "without_startup")].sort_index()
                for column in ["power_mw", "start", "profit_eur"]:
                    np.testing.assert_allclose(result.dispatch[column], prior[column], rtol=1e-10, atol=1e-7)
            else:
                result = optimize_mso_transitions(base.price_eur_per_mwh, mode=mode, **kwargs)
            metrics.append({"mode": mode, "Modell": label, "startup_full_load_hours": startup,
                            **score(actual, result.dispatch, valid, unit["nominal_capacity_mw"])})
            results[(startup, mode)] = result.dispatch
            hourly.append(result.dispatch.assign(mode=mode, startup_full_load_hours=startup,
                          generation_mw=actual, valid_for_evaluation=valid))
    table = pd.DataFrame(metrics)
    assert table.n_valid_hours.eq(5987).all()
    assert table.observed_online_hours.eq(2008).all()
    assert table.observed_starts.eq(142).all()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUTPUT / "results.csv", index=False, encoding="utf-8-sig")
    pd.concat(hourly).to_csv(OUTPUT / "dispatch.csv.gz", index_label="time_utc", compression="gzip")
    observed_on = actual.ge(10)
    pairs = valid & valid.shift(fill_value=False)
    start_events = observed_on & ~observed_on.shift(fill_value=False) & pairs
    last_online = observed_on & ~observed_on.shift(-1, fill_value=False) & valid & valid.shift(-1, fill_value=False)
    empirical = []
    for event, mask in [("first_online_hour", start_events), ("last_online_hour", last_online)]:
        values = actual.loc[mask]
        empirical.append({"event": event, "count": len(values), "below_30_percent": int(values.lt(.3*576).sum()),
                          "median_percent_capacity": float(values.median()/576*100),
                          "p10_percent_capacity": float(values.quantile(.1)/576*100),
                          "p90_percent_capacity": float(values.quantile(.9)/576*100)})
    pd.DataFrame(empirical).to_csv(OUTPUT / "observed_transitions.csv", index=False)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.7), sharey=True, constrained_layout=True)
    profile_rows = []
    for axis, kind, title in zip(axes, ["start", "stop"], ["Anfahren", "Abfahren"]):
        for label, q, color in [
                ("Beobachtet", actual, "#202020"),
                ("Bisheriges Modell", results[(1, "unrestricted")].power_mw, "#84949d"),
                ("Start/Stopp über MSO", results[(1, "startup_shutdown_mso")].power_mw, "#d76a20")]:
            window = profiles(q, valid, kind)
            median, lo, hi = window.median(), window.quantile(.25), window.quantile(.75)
            axis.plot(median.index, median.values, marker="o", color=color, label=f"{label} (n={len(window)})")
            if label == "Beobachtet":
                axis.fill_between(lo.index, lo.values, hi.values, color=color, alpha=.12, label="Beobachtet: mittlere 50 %")
            profile_rows.extend({"kind": kind, "series": label, "relative_hour": k, "n": len(window),
                                 "median_percent_capacity": median[k], "q25": lo[k], "q75": hi[k]} for k in median.index)
        axis.axhline(30, ls=":", color="#707070", lw=1)
        axis.set_xticks([-1, 0, 1, 2, 3] if kind == "start" else [-3, -2, -1, 0, 1])
        axis.set_ylim(-3, 110)
        axis.set_title(title)
        axis.set_xlabel("Stunden relativ zur ersten An-Stunde" if kind == "start" else "Stunden relativ zur ersten Aus-Stunde")
        axis.grid(alpha=.18)
        axis.legend(fontsize=8, loc="best")
    axes[0].set_ylabel("Erzeugung [% installierter Leistung]")
    fig.suptitle("Irsching 4 · 2024 · MSO 30 % · Startkosten 1 Volllaststunde", fontsize=13)
    fig.supxlabel("Median vollständiger Ereignisfenster; An ab 10 MW. Ereignisse je Reihe separat ausgerichtet: kein Test der Startzeitpunkte.", fontsize=8)
    for ext in ["png", "pdf"]:
        fig.savefig(OUTPUT / f"ramp_comparison.{ext}", dpi=170)
    plt.close(fig)
    pd.DataFrame(profile_rows).to_csv(OUTPUT / "profiles.csv", index=False)
    print(table[["Modell", "startup_full_load_hours", "modeled_online_hours", "modeled_starts", "mae_mw", "false_online_hours", "status_accuracy_percent", "starts_same_hour"]].to_string(index=False))
    print(pd.DataFrame(empirical).to_string(index=False))


if __name__ == "__main__":
    main()
