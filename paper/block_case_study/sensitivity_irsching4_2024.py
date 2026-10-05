"""Post-hoc MSO/start-cost sensitivity on the unchanged 2024 primary sample."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill

from fixed_parameters import cost_inputs
from observations import INDEX_2024
from optimization import optimize_dispatch

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "results" / "fixed_parameters_2024"
OUTPUT = ROOT / "results" / "sensitivity_irsching4_2024"
UID = "11WD2IRG4000061X"
MSO = (0.3, 0.4, 0.5)
START_HOURS = (0, 1, 2, 3)
THRESHOLD = 10.0


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def score(actual, dispatch, valid, capacity):
    """Hard threshold on both series; transitions never bridge excluded hours."""
    assert actual.index.equals(dispatch.index) and actual.index.equals(valid.index)
    assert np.isfinite(actual.loc[valid]).all()
    assert np.isfinite(dispatch.power_mw).all()
    a, m = actual.ge(THRESHOLD), dispatch.power_mw.ge(THRESHOLD)
    pairs = valid & valid.shift(fill_value=False)
    a_start = a & ~a.shift(fill_value=False) & pairs
    m_start = m & ~m.shift(fill_value=False) & pairs
    errors = dispatch.power_mw - actual
    ae = errors.abs()
    total = ae.loc[valid].sum()
    tp = int((a & m & valid).sum())
    fp = int((~a & m & valid).sum())
    fn = int((a & ~m & valid).sum())
    n = int(valid.sum())
    row = {
        "n_valid_hours": n, "n_valid_transition_pairs": int(pairs.sum()),
        "observed_online_hours": int((a & valid).sum()),
        "observed_offline_hours": int((~a & valid).sum()),
        "modeled_online_hours": int((m & valid).sum()),
        "modeled_offline_hours": int((~m & valid).sum()),
        "observed_starts": int(a_start.sum()), "modeled_starts": int(m_start.sum()),
        "starts_same_hour": int((a_start & m_start).sum()),
        "mae_mw": float(ae.loc[valid].mean()),
        "mae_percent_capacity": float(ae.loc[valid].mean() / capacity * 100),
        "rmse_mw": float(np.sqrt(errors.loc[valid].pow(2).mean())),
        "bias_mw": float(errors.loc[valid].mean()),
        "status_accuracy_percent": float((a.loc[valid] == m.loc[valid]).mean() * 100),
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else np.nan,
        "profit_eur_per_mw_capacity_full_year": float(dispatch.profit_eur.sum() / capacity),
        "profit_eur_per_mw_capacity_evaluated_hours": float(dispatch.loc[valid, "profit_eur"].sum() / capacity),
    }
    for label, mask in {"false_online": ~a & m, "false_offline": a & ~m,
                        "both_online": a & m, "both_offline": ~a & ~m}.items():
        row[f"{label}_hours"] = int((mask & valid).sum())
        row[f"{label}_error_share_percent"] = float(ae.loc[mask & valid].sum() / total * 100)
    assert row["modeled_online_hours"] + row["modeled_offline_hours"] == n
    return row


def markdown_table(frame):
    def fmt(value):
        return f"{value:.1f}".replace(".", ",") if isinstance(value, float) else str(value)
    return "\n".join(["| " + " | ".join(frame.columns) + " |",
                       "| " + " | ".join(["---"] * len(frame.columns)) + " |"] +
                      ["| " + " | ".join(fmt(v) for v in row) + " |"
                       for row in frame.itertuples(index=False, name=None)])


def plot_results(metrics, observed_hours, observed_starts):
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 7.5), constrained_layout=True)
    specs = [("mae_mw", "MAE [MW] – kleiner ist besser", "Blues", ".1f"),
             ("modeled_online_hours", f"An-Stunden – beobachtet: {observed_hours}", "Blues", ".0f"),
             ("modeled_starts", f"Starts – beobachtet: {observed_starts}", "Blues", ".0f"),
             ("false_online_hours", "Fälschlich an [h] – kleiner ist besser", "Blues", ".0f")]
    for ax, (column, title, cmap, fmt) in zip(axes.flat, specs):
        grid = metrics.pivot(index="mso_percent", columns="startup_full_load_hours", values=column)
        values = grid.to_numpy()
        ax.imshow(values, cmap=cmap, aspect="auto")
        ax.set_xticks(range(len(START_HOURS)), ["0\nVergleich", "1", "2", "3"])
        ax.set_yticks(range(len(MSO)), ["30 %", "40 %", "50 %"])
        ax.set_xlabel("Startkosten in Volllaststunden")
        ax.set_ylabel("Mindestlast / installierte Leistung")
        ax.set_title(title, fontsize=11)
        midpoint = (values.min() + values.max()) / 2
        for (i, j), value in np.ndenumerate(values):
            ax.text(j, i, format(value, fmt).replace(".", ","), ha="center", va="center",
                    color="white" if value > midpoint else "black", fontsize=12)
    fig.suptitle("Irsching 4 · Sensitivität 2024 · 5.987 Bewertungsstunden · An ab 10 MW", fontsize=14)
    for ext in ["png", "pdf"]:
        fig.savefig(OUTPUT / f"sensitivity_grid.{ext}", dpi=180)
    plt.close(fig)


def main():
    paths = [SOURCE / name for name in ["run_config.json", "dispatch_2024.csv", "cost_inputs_2024.csv"]]
    paths += [ROOT / name for name in ["optimization.py", "fixed_parameters.py", Path(__file__).name]]
    hashes = {str(p.relative_to(ROOT)): digest(p) for p in paths}
    saved = json.loads((SOURCE / "run_config.json").read_text(encoding="utf-8"))
    config = saved["parameters"]
    unit = next(u for u in saved["resolved_units"] if u["unit_id"] == UID)
    capacity = unit["nominal_capacity_mw"]
    raw = pd.read_csv(SOURCE / "dispatch_2024.csv")
    raw = raw.loc[raw.unit_id.eq(UID)].copy()
    raw["timestamp_utc"] = pd.to_datetime(raw.timestamp_utc, utc=True)
    references = {v: f.set_index("timestamp_utc").sort_index() for v, f in raw.groupby("variant")}
    reference = references["with_startup"]
    pd.testing.assert_index_equal(reference.index, INDEX_2024, check_names=False)
    actual = reference.generation_mw
    assert reference.valid_for_evaluation.notna().all()
    assert reference.valid_for_evaluation.isin([True, False]).all()
    valid = reference.valid_for_evaluation.astype(bool)
    for frame in references.values():
        pd.testing.assert_index_equal(frame.index, reference.index)
        for column in ["generation_mw", "valid_for_evaluation", "price_eur_per_mwh", "available_capacity_mw"]:
            pd.testing.assert_series_equal(frame[column], reference[column])
    thermal = pd.read_csv(SOURCE / "cost_inputs_2024.csv")
    thermal = thermal.loc[thermal.unit_id.eq(UID)].copy()
    thermal.index = pd.to_datetime(thermal.timestamp_utc, utc=True)
    thermal = thermal.sort_index().thermal_cost_eur_per_mwh
    pd.testing.assert_index_equal(thermal.index, reference.index)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    metrics, dispatches, cost_frames = [], [], []
    for fraction in MSO:
        current_unit = {**unit, "minimum_load_mw": capacity * fraction}
        # The efficiency at the new minimum remains 50%; rebuild BOTH affine coefficients.
        costs = cost_inputs(thermal, current_unit, {**config, "startup_full_load_hours": 1.0})
        np.testing.assert_allclose(costs.marginal_cost_eur_per_mwh * capacity + costs.no_load_cost_eur_per_hour,
                                   costs.full_load_cost_eur_per_hour)
        np.testing.assert_allclose(costs.marginal_cost_eur_per_mwh * capacity * fraction + costs.no_load_cost_eur_per_hour,
                                   costs.minimum_load_cost_eur_per_hour)
        cost_frames.append(costs.assign(mso_percent=round(fraction * 100)))
        for hours in START_HOURS:
            result = optimize_dispatch(reference.price_eur_per_mwh,
                marginal_cost=costs.marginal_cost_eur_per_mwh,
                no_load_cost=costs.no_load_cost_eur_per_hour,
                nominal_capacity_mw=capacity, minimum_load_mw=capacity * fraction,
                startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw * hours,
                available_capacity=reference.available_capacity_mw,
                initial_online=config["initial_online"],
                terminal_value_offline_eur=saved["terminal_values"][0],
                terminal_value_online_eur=saved["terminal_values"][1])
            d = result.dispatch
            assert (d.power_mw >= capacity * fraction * d.online - 1e-8).all()
            assert (d.power_mw <= d.available_capacity_mw * d.online + 1e-8).all()
            if fraction == 0.3 and hours in (0, 1):
                prior = references["with_startup" if hours else "without_startup"]
                for column in ["power_mw", "online", "start", "shutdown", "profit_eur"]:
                    np.testing.assert_allclose(d[column], prior[column], rtol=1e-10, atol=1e-7)
            row = {"unit_name": unit["name"], "mso_percent": round(fraction * 100),
                   "minimum_load_mw": capacity * fraction, "startup_full_load_hours": hours,
                   **score(actual, d, valid, capacity)}
            metrics.append(row)
            dispatches.append(d.assign(mso_percent=round(fraction * 100), startup_full_load_hours=hours,
                                       generation_mw=actual, valid_for_evaluation=valid))
            print(f"MSO={fraction:.0%}, startup={hours}h: MAE={row['mae_mw']:.2f}, online={row['modeled_online_hours']}, starts={row['modeled_starts']}", flush=True)
    table = pd.DataFrame(metrics)
    base = table.loc[table.mso_percent.eq(30) & table.startup_full_load_hours.eq(1)].iloc[0]
    table["mae_change_vs_original_mw"] = table.mae_mw - base.mae_mw
    table["mae_change_vs_original_percent"] = (table.mae_mw / base.mae_mw - 1) * 100
    no_start = table.loc[table.startup_full_load_hours.eq(0)].set_index("mso_percent").mae_mw
    table["mae_change_vs_same_mso_without_startup_mw"] = table.mae_mw - table.mso_percent.map(no_start)
    for _, group in table.groupby("mso_percent"):
        assert (group.sort_values("startup_full_load_hours").profit_eur_per_mw_capacity_full_year.diff().dropna() <= 1e-7).all()
    assert table.n_valid_hours.nunique() == 1 and table.n_valid_hours.iloc[0] == 5987
    assert table.observed_online_hours.nunique() == 1 and table.observed_starts.nunique() == 1
    table.to_csv(OUTPUT / "metrics.csv", index=False, encoding="utf-8-sig")
    pd.concat(dispatches).to_csv(OUTPUT / "dispatch_2024.csv.gz", index_label="timestamp_utc", compression="gzip")
    pd.concat(cost_frames).to_csv(OUTPUT / "cost_inputs.csv.gz", index_label="timestamp_utc", compression="gzip")
    run_config = {"unit": unit, "original_parameters": config, "mso_fractions": MSO,
                  "startup_full_load_hours": START_HOURS, "online_threshold_mw": THRESHOLD,
                  "sample": "unchanged saved primary mask", "optimization_hours": len(INDEX_2024),
                  "efficiency_at_each_new_mso": 0.5, "efficiency_full": 0.6,
                  "cost_curve_recomputed_per_mso": True, "perfect_foresight": True,
                  "post_hoc_sensitivity_not_independent_validation": True, "source_sha256": hashes}
    (OUTPUT / "run_config.json").write_text(json.dumps(run_config, indent=2), encoding="utf-8")

    columns = {"mso_percent": "MSO [%]", "startup_full_load_hours": "Startkosten [Volllast-h]",
               "modeled_online_hours": "An [h]", "modeled_offline_hours": "Aus [h]",
               "modeled_starts": "Starts", "mae_mw": "MAE [MW]", "bias_mw": "Bias [MW]",
               "false_online_hours": "Fälschlich an [h]", "status_accuracy_percent": "Status korrekt [%]"}
    compact = table[list(columns)].rename(columns=columns)
    notes = [
        "Irsching 4, 576 MW, vollständiger Optimierungshorizont 2024 (8.784 UTC-Stunden); dieselben 5.987 primären Bewertungsstunden in allen Szenarien.",
        "Realität in der Stichprobe: 2.008 An-Stunden, 3.979 Aus-Stunden, 142 Starts. An ab 10 MW; keine Hysterese. Start nur bei zwei benachbarten bewertbaren Stunden.",
        "MSO 30/40/50 % entspricht 172,8/230,4/288,0 MW. Alle neun Kombinationen mit 1/2/3 Volllaststunden Startkosten; zusätzlich drei Vergleiche ohne Startkosten.",
        "Wirkungsgrad bei Volllast 60 %, bei der jeweiligen Mindestlast 50 %. Die affine Kostenkurve (c und B) wird für jede MSO neu aus diesen Punkten berechnet. Dies ist eine Sensitivität des MSO-Parameters bei konstanten Wirkungsgradvorgaben, keine isolierte Änderung nur der Leistungsuntergrenze bei unveränderter Kostenkurve.",
        "Startkosten sind 0/1/2/3 mal die Kosten einer Volllaststunde zu Gas-/CO2-Preisen der jeweiligen Startstunde, einschließlich 2 EUR/MWh variabler Betriebskosten. Die Volllastkosten sind für alle MSO gleich.",
        "Day-Ahead-Preise, thermische Preise, verfügbare Kapazität und Bewertungsmaske stammen unverändert aus dem gespeicherten Referenzlauf. Ausfall- und Redispatchfilter einschließlich betroffener Betriebsphasen bleiben identisch.",
        "Bei verfügbarer Leistung unter der jeweiligen Mindestlast ist ON unzulässig. Alle Stunden einschließlich nicht bewerteter Ausfälle bleiben Teil der durchgehenden Optimierung.",
        "Anfangsstatus OFF, Endwerte null, vollständige Voraussicht. Der MAE verwendet unveränderte MW-Werte; keine Nullsetzung unterhalb der 10-MW-Schwelle.",
        "MAE/Bias/Status/Startzahlen beziehen sich auf die Bewertungsstichprobe. Finanzielle Ergebnisse in EUR je MW installierter Leistung; volle Jahresgewinne und Gewinne in bewerteten Stunden sind getrennt beschriftet. Sie sind modellierte Betriebsgewinne, keine beobachteten Unternehmensgewinne.",
        "Nachträgliche Sensitivitätsanalyse auf bereits betrachteten Daten. Ein geringerer Fehler in diesem Raster ist keine unabhängige Validierung oder Schätzung der tatsächlichen Anlagenparameter.",
        "Prüfungen: Referenzläufe 30 % / 0 und 1 h reproduziert (Fahrweise, Starts, Gewinn); Kapazitäts- und Mindestlastgrenzen, Kostenstützpunkte, konstante Stichprobe und fallender optimaler Gewinn bei höheren Startkostensätzen geprüft.",
    ]
    with pd.ExcelWriter(OUTPUT / "sensitivitaet_irsching4_2024.xlsx", engine="openpyxl") as writer:
        for name, data in [("Uebersicht", compact), ("Alle Kennzahlen", table), ("Annahmen", pd.DataFrame({"Hinweise": notes}))]:
            data.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            sheet.freeze_panes = "C2" if name != "Annahmen" else "A2"
            sheet.auto_filter.ref = sheet.dimensions
            sheet.row_dimensions[1].height = 45
            for cell in sheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="234E70")
                cell.alignment = Alignment(wrap_text=True)
            for cells in sheet.columns:
                sheet.column_dimensions[cells[0].column_letter].width = 110 if name == "Annahmen" else 22
                for cell in cells[1:]:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                    if isinstance(cell.value, float):
                        cell.number_format = "0.0"
            if name == "Annahmen":
                for i in range(2, sheet.max_row + 1):
                    sheet.row_dimensions[i].height = 70
    plot_results(table, int(base.observed_online_hours), int(base.observed_starts))
    best = table.loc[table.startup_full_load_hours.gt(0)].sort_values("mae_mw").iloc[0]
    report = ("# Irsching 4: MSO- und Startkostensensitivität 2024\n\n"
              "**Realität auf denselben 5.987 Bewertungsstunden: 2.008 h an, 3.979 h aus, 142 Starts (10-MW-Schwelle).**\n\n"
              + markdown_table(compact) + "\n\n"
              + f"Unter den neun Szenarien mit Startkosten hat MSO {best.mso_percent:.0f} % / {best.startup_full_load_hours:.0f} Volllaststunden den kleinsten MAE ({best.mae_mw:.1f} MW). "
              + f"Der bisherige Referenzfall 30 % / 1 h erreicht {base.mae_mw:.1f} MW. "
              + "Dies ist eine Beschreibung dieses Rasters, keine Empfehlung, die tatsächlichen Parameter anhand desselben Jahres zu schätzen.\n\n"
              + "## Interpretation dieses Rasters\n\n"
              + "- Eine höhere MSO reduziert bei jeweils gleichen Startkosten die modellierten An-Stunden und die fälschlichen An-Stunden. Trotzdem steigt der Erzeugungs-MAE: Weniger falsche Betriebsstunden bedeuten bei höherer Mindestleistung nicht automatisch weniger Erzeugungsfehler. Auch die affine Kostenkurve ändert sich gemäß den konstanten Wirkungsgradvorgaben.\n\n"
              + "- Höhere Startkosten senken bei jeder MSO die Startzahl, erhöhen aber den MAE. Bei 30 und 40 % MSO steigen die An-Stunden; bei 50 % bleiben sie etwa konstant bzw. sinken leicht. Die fälschlichen An-Stunden steigen bei allen drei MSO.\n\n"
              + "- Der Vergleich ohne Startkosten ergibt auf der unveränderten Hauptstichprobe für alle drei MSO dieselben Kennzahlen. Das bedeutet nicht, dass die gesamte Fahrweise einschließlich nicht bewerteter Stunden identisch sein muss.\n\n"
              + "- Die getesteten Erhöhungen lösen die Überproduktion daher nicht. Bei 1 h Startkosten nähert eine höhere MSO die Startzahl zwar den beobachteten 142 an; Startanzahl, Startzeitpunkte, Betriebsdauer und Erzeugungsfehler müssen gemeinsam beurteilt werden.\n\n"
              + "![Sensitivitätsübersicht](sensitivity_grid.png)\n\n## Annahmen und Prüfung\n\n"
              + "\n\n".join("- " + note for note in notes)
              + "\n\n[Excel](sensitivitaet_irsching4_2024.xlsx) · [Kennzahlen CSV](metrics.csv) · [Abbildung PDF](sensitivity_grid.pdf)\n\n"
              + "Erneut ausführen: `python -B paper/block_case_study/sensitivity_irsching4_2024.py`.\n")
    (OUTPUT / "report.md").write_text(report, encoding="utf-8")
    assert hashes == {str(p.relative_to(ROOT)): digest(p) for p in paths}
    verification = {"status": "passed", "scenarios": len(table), "reference_scenarios_reproduced": 2,
                    "input_hashes_unchanged": True, "same_evaluation_sample": True,
                    "feasibility_checked": True, "cost_endpoints_checked": True,
                    "profit_monotonicity_in_startup_multiplier_checked": True}
    (OUTPUT / "verification.json").write_text(json.dumps(verification, indent=2), encoding="utf-8")
    print(markdown_table(compact))
    print("Verification passed.", flush=True)


if __name__ == "__main__":
    main()
