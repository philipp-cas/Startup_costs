"""Summarize saved annual dispatch using a common hard 10 MW online threshold.

Retains the saved primary evaluation mask and never reruns the optimization.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "results" / "fixed_parameters_2024"
OUTPUT = ROOT / "results" / "overview_2024"
THRESHOLD_MW = 10.0
VARIANTS = {"without_startup": "Ohne Startkosten", "with_startup": "Mit Startkosten"}


def main():
    columns = ["timestamp_utc", "unit_id", "unit_name", "variant", "power_mw",
               "online", "generation_mw", "valid_for_evaluation"]
    dispatch = pd.read_csv(SOURCE / "dispatch_2024.csv", usecols=columns)
    dispatch["timestamp_utc"] = pd.to_datetime(dispatch.timestamp_utc, utc=True)
    reference = pd.read_csv(SOURCE / "metrics.csv")
    reference = reference.loc[reference["sample"].eq("primary")].set_index(["unit_id", "variant"])
    parameters = pd.read_csv(SOURCE / "parameters_used.csv")
    expected_index = pd.date_range("2024-01-01", "2025-01-01", inclusive="left", freq="h", tz="UTC")
    summaries, details = [], []
    for unit in parameters.itertuples(index=False):
        frames = {}
        for variant in VARIANTS:
            frame = dispatch.loc[dispatch.unit_id.eq(unit.unit_id) & dispatch.variant.eq(variant)]
            frame = frame.set_index("timestamp_utc").sort_index()
            pd.testing.assert_index_equal(frame.index, expected_index, check_names=False)
            assert frame.valid_for_evaluation.notna().all()
            assert frame.valid_for_evaluation.isin([True, False]).all()
            frames[variant] = frame
        baseline = frames["without_startup"]
        actual = baseline.generation_mw
        valid = baseline.valid_for_evaluation.astype(bool)
        for frame in frames.values():
            pd.testing.assert_series_equal(frame.generation_mw, actual)
            pd.testing.assert_series_equal(frame.valid_for_evaluation, valid)
            assert np.isfinite(frame.loc[valid, "power_mw"]).all()
        assert np.isfinite(actual.loc[valid]).all()
        n = int(valid.sum())
        pairs = valid & valid.shift(fill_value=False)
        observed_on = actual.ge(THRESHOLD_MW)
        observed_start = observed_on & ~observed_on.shift(fill_value=False) & pairs
        obs_hours = int((observed_on & valid).sum())
        obs_starts = int(observed_start.sum())
        row = {"Anlage": unit.name, "Bewertete Stunden": n,
               "An real [h]": obs_hours, "Aus real [h]": n - obs_hours,
               "Starts real": obs_starts}
        details.append({"Anlage": unit.name, "Variante": "Realität", "Schwelle [MW]": THRESHOLD_MW,
                        "Kapazität [MW]": unit.nominal_capacity_mw, "Bewertete Stunden": n,
                        "An [h]": obs_hours, "Aus [h]": n - obs_hours, "Starts": obs_starts,
                        "Bewertbare Stundenpaare": int(pairs.sum())})
        for variant, label in VARIANTS.items():
            frame = frames[variant]
            modeled_on = frame.power_mw.ge(THRESHOLD_MW)
            modeled_start = modeled_on & ~modeled_on.shift(fill_value=False) & pairs
            hours = int((modeled_on & valid).sum())
            starts = int(modeled_start.sum())
            errors = frame.loc[valid, "power_mw"] - actual.loc[valid]
            mae = float(errors.abs().mean())
            accuracy = float(modeled_on.loc[valid].eq(observed_on.loc[valid]).mean() * 100)
            ref = reference.loc[(unit.unit_id, variant)]
            # Independent consistency checks against the saved annual evaluation.
            assert n == ref.n_valid_hours
            np.testing.assert_allclose(mae, ref.mae_mw, rtol=1e-12)
            assert modeled_on.loc[valid].astype(int).eq(frame.loc[valid, "online"]).all()
            assert hours == ref.modeled_online_hours and starts == ref.modeled_starts
            assert hours + (n - hours) == n
            short = "ohne" if variant == "without_startup" else "mit"
            row.update({f"An {short} [h]": hours, f"Aus {short} [h]": n - hours,
                        f"Starts {short}": starts, f"MAE {short} [MW]": mae,
                        f"MAE {short} [% Kapazität]": mae / unit.nominal_capacity_mw * 100,
                        f"Status korrekt {short} [%]": accuracy})
            details.append({"Anlage": unit.name, "Variante": label, "Schwelle [MW]": THRESHOLD_MW,
                            "Kapazität [MW]": unit.nominal_capacity_mw, "Bewertete Stunden": n,
                            "An [h]": hours, "Aus [h]": n - hours, "Starts": starts,
                            "Bewertbare Stundenpaare": int(pairs.sum()), "MAE [MW]": mae,
                            "MAE [% Kapazität]": mae / unit.nominal_capacity_mw * 100,
                            "Bias [MW]": float(errors.mean()), "Status korrekt [%]": accuracy,
                            "Fälschlich an [h]": int((modeled_on & ~observed_on & valid).sum()),
                            "Fälschlich aus [h]": int((~modeled_on & observed_on & valid).sum()),
                            "Starts in gleicher Stunde": int((observed_start & modeled_start).sum())})
        summaries.append(row)

    summary = pd.DataFrame(summaries)
    summary = summary[["Anlage", "Bewertete Stunden", "An real [h]", "Aus real [h]",
                       "An ohne [h]", "Aus ohne [h]", "An mit [h]", "Aus mit [h]",
                       "Starts real", "Starts ohne", "Starts mit", "MAE ohne [MW]", "MAE mit [MW]",
                       "MAE ohne [% Kapazität]", "MAE mit [% Kapazität]",
                       "Status korrekt ohne [%]", "Status korrekt mit [%]"]]
    detail = pd.DataFrame(details)
    compact = pd.DataFrame({"Anlage": summary.Anlage, "Stunden": summary["Bewertete Stunden"]})
    for short, label in [("real", "Realität"), ("ohne", "Ohne Startkosten"), ("mit", "Mit Startkosten")]:
        compact[f"An / Aus: {label} [h]"] = summary[f"An {short} [h]"].astype(str) + " / " + summary[f"Aus {short} [h]"].astype(str)
    for short, label in [("real", "Realität"), ("ohne", "Ohne"), ("mit", "Mit")]:
        compact[f"Starts: {label}"] = summary[f"Starts {short}"]
    for short, label in [("ohne", "Ohne"), ("mit", "Mit")]:
        compact[f"MAE: {label} [MW]"] = summary[f"MAE {short} [MW]"]

    notes = [
        "Vergleich der gespeicherten Jahresergebnisse 2024 mit einheitlicher Schwelle: an bei Erzeugung >= 10 MW, aus bei < 10 MW. Keine Hysterese.",
        "Dieselbe gespeicherte Hauptmaske gilt für Realität und beide Modelle. Die Maske wird für die neue Schwelle nicht neu berechnet; ihre bisherigen Ausschlüsse betroffener Betriebsphasen bleiben bestehen.",
        "Ausgeschlossen bleiben Unavailability, Redispatch, betroffene beobachtete Onlinephasen, unbekannte Ereignisflags/Zustände, fehlende Erzeugung und die ersten/letzten 24 Jahresstunden gemäß Hauptmaske.",
        "An- und Aus-Stunden sowie Starts beziehen sich ausschließlich auf die Bewertungsstichprobe, nicht auf das ungefilterte Jahr. An + Aus = bewertete Stunden.",
        "Ein Start ist hier der Übergang von < 10 MW auf >= 10 MW zwischen zwei direkt benachbarten, bewertbaren Stunden. Lücken werden nicht überbrückt. Lastwechsel um 10 MW können als Start zählen; dies ist eine aus Erzeugung abgeleitete Startdefinition.",
        "Die Modellzustände stimmen in der Stichprobe mit der 10-MW-Klassifikation überein. Die bisherigen Ergebnisse nutzten für beobachtete Zustände eine 2-MW-Einschaltschwelle mit Hysterese; reale An-Stunden und Starts können sich daher ändern.",
        "MAE = mittlerer absoluter Fehler der unveränderten Erzeugung in MW. Werte unter 10 MW werden für den MAE nicht auf null gesetzt. Die neue Schwelle ändert den MAE nicht.",
        "MAE in Prozent der installierten Kapazität = MAE / Kapazität * 100 (kein MAPE). Bias > 0 bedeutet zu hohe modellierte Erzeugung.",
        "Status korrekt misst den Anteil übereinstimmender An-/Aus-Zustände. Starts in gleicher Stunde zählt zeitlich exakt übereinstimmende Starts, nicht nur ähnliche Startzahlen.",
        "Quellen: results/fixed_parameters_2024/dispatch_2024.csv, metrics.csv und parameters_used.csv. Es wurde keine Optimierung neu gerechnet und kein Parameter angepasst.",
    ]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    summary.to_csv(OUTPUT / "overview_10mw.csv", index=False, encoding="utf-8-sig")
    detail.to_csv(OUTPUT / "details_10mw.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUTPUT / "ergebnisuebersicht_2024_10mw.xlsx", engine="openpyxl") as writer:
        for sheet, table in [("Kompakt", compact), ("Kennzahlen", summary), ("Details", detail),
                             ("Definitionen", pd.DataFrame({"Hinweise": notes}))]:
            table.to_excel(writer, sheet_name=sheet, index=False)
            ws = writer.sheets[sheet]
            ws.freeze_panes = "C2" if sheet != "Definitionen" else "A2"
            ws.auto_filter.ref = ws.dimensions
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="234E70")
                cell.alignment = Alignment(wrap_text=True, vertical="center")
            ws.row_dimensions[1].height = 44
            for cells in ws.columns:
                header = str(cells[0].value)
                ws.column_dimensions[cells[0].column_letter].width = 110 if sheet == "Definitionen" else (27 if cells[0].column == 1 else 20)
                for cell in cells[1:]:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                    if isinstance(cell.value, (float, int)):
                        cell.number_format = '0.0' if any(key in header for key in ["MAE", "Bias", "[%]"]) else '0'
            if sheet == "Definitionen":
                for i in range(2, ws.max_row + 1):
                    ws.row_dimensions[i].height = 58

    def text_value(value):
        return f"{value:.1f}".replace(".", ",") if isinstance(value, float) else str(value)

    def markdown_table(table):
        lines = ["| " + " | ".join(table.columns) + " |", "| " + " | ".join(["---"] * len(table.columns)) + " |"]
        lines.extend("| " + " | ".join(text_value(v) for v in row) + " |" for row in table.itertuples(index=False, name=None))
        return "\n".join(lines)

    extra = summary[["Anlage", "MAE ohne [% Kapazität]", "MAE mit [% Kapazität]",
                     "Status korrekt ohne [%]", "Status korrekt mit [%]"]]
    report = ("# Ergebnisübersicht 2024 – Schwelle 10 MW\n\n"
              "**Ohne / Mit = ohne / mit Startkosten. Alle Angaben verwenden dieselbe bereinigte Hauptstichprobe.**\n\n"
              + markdown_table(compact) + "\n\n## Ergänzende Vergleichskennzahlen\n\n" + markdown_table(extra)
              + "\n\n## Definitionen\n\n" + "\n\n".join("- " + note for note in notes)
              + "\n\n[Excel mit Übersicht und Details](results/overview_2024/ergebnisuebersicht_2024_10mw.xlsx)"
              + " · [CSV](results/overview_2024/overview_10mw.csv)\n\n"
              + "Erneut erstellen: `python -B paper/block_case_study/create_results_overview_2024.py`.\n")
    (ROOT / "ergebnisuebersicht_2024.md").write_text(report, encoding="utf-8")
    print(markdown_table(compact))
    print("Validated: full hourly grids, equal masks/observations, saved MAE and model starts/hours.")


if __name__ == "__main__":
    main()
