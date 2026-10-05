"""Full-year 2024 comparison with user-prescribed common parameters; no calibration.

The two models differ only in start costs: zero versus one full-load hour at
the start-hour fuel/CO2 prices, including variable O&M. Dispatch remains an
ex-post perfect-foresight benchmark. Event/missing-data exclusions affect scoring.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from availability import availability_from_events
from evaluation import evaluate_dispatch, observed_online_state
from fixed_parameters import cost_inputs, resolve_units
from observations import INDEX_2024, load_observations, window_mask
from optimization import optimize_dispatch


ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]


def score(actual, dispatch, mask):
    if not mask.any():
        return {"status": "no_valid_observations", "n_valid_hours": 0,
                "n_excluded_hours": len(mask), "mae_mw": np.nan, "f1": np.nan}
    return {"status": "scored", **evaluate_dispatch(actual, dispatch, mask)}


def make_comparison(metrics: pd.DataFrame) -> pd.DataFrame:
    primary = metrics.loc[metrics["sample"].eq("primary")]
    rows = []
    for uid, group in primary.groupby("unit_id", sort=False):
        variants = group.set_index("variant")
        base, dynamic = variants.loc["without_startup"], variants.loc["with_startup"]
        if base.n_valid_hours != dynamic.n_valid_hours:
            raise ValueError("Variants must use the same evaluation sample.")
        row = {"unit_id": uid, "unit_name": base.unit_name, "n_valid_hours": base.n_valid_hours,
               "observed_starts": base.get("observed_starts", np.nan)}
        for field in ["mae_mw", "rmse_mw", "bias_mw", "f1", "modeled_starts",
                      "modeled_mean_online_duration_h", "observed_mean_online_duration_h"]:
            row[f"{field}_without_startup"] = base.get(field, np.nan)
            row[f"{field}_with_startup"] = dynamic.get(field, np.nan)
        row["mae_improvement_percent"] = (100 * (base.mae_mw - dynamic.mae_mw) / base.mae_mw
                                           if base.mae_mw > 0 else np.nan)
        rows.append(row)
    return pd.DataFrame(rows)


def render_report(output, config, units, audit, comparison, startup_stats, availability_mode):
    def fmt(value, digits=2):
        return "—" if pd.isna(value) else f"{value:.{digits}f}"

    lines = [
        "# Jahresvergleich 2024 mit fest vorgegebenen Parametern", "",
        "Alle sieben Anlagen werden für den vollständigen Zeitraum 01.01.2024 00:00 bis "
        "31.12.2024 23:00 UTC optimiert: 8.784 zusammenhängende Stunden je Anlage. "
        "Es gibt keine Kalibrierung, kein Suchraster und keine Aufteilung in Training und Test.", "",
        "**Zwei Modelle:** dieselben Preise, Kostenkurven, technischen Leistungsgrenzen und "
        "Bewertungsstunden; nur die Startkosten unterscheiden sich. Modell 1 hat keine Startkosten. "
        "Modell 2 zahlt bei jedem OFF→ON-Wechsel die Kosten einer fest vorgegebenen Zahl von Volllaststunden.", "",
        "## Vorgaben und Kostenabbildung", "",
        f"Einheitlicher Volllastwirkungsgrad: **{100 * config['efficiency_full']:g} %**. "
        f"Mindestleistung: **{100 * config['minimum_load_fraction']:g} %** der installierten Leistung. "
        f"Wirkungsgrad bei Mindestleistung: **{100 * config['efficiency_minimum']:g} %**. "
        f"Variable Betriebs- und Wartungskosten bleiben bei **{config['variable_om_eur_per_mwh']:g} EUR/MWh**. "
        f"Startkosten entsprechen **{config['startup_full_load_hours']:g} Volllaststunde(n)**.", "",
        "| Anlage | Installierte Leistung K (MW) | Mindestleistung (MW) |",
        "|---|---:|---:|",
    ]
    for u in units:
        lines.append(f"| {u['name']} | {u['nominal_capacity_mw']:.0f} | {u['minimum_load_mw']:.2f} |")
    lines += [
        "", "Die installierten Leistungen stammen aus den vorhandenen Kapazitätsangaben für 2024. "
        "Die früheren individuellen Wirkungsgrad- und Mindestlastschätzungen gehen in diesen Lauf nicht ein.", "",
        "Mit f_t als thermischen Gas-/CO₂-Kosten (EUR/MWh_th), v als variablen Betriebskosten "
        "(EUR/MWh_el), eta_full und eta_min als Wirkungsgraden gilt:", "",
        "```text",
        "C_full,t = K * (f_t / eta_full + v)                 [EUR/h]",
        "C_min,t  = P_min * (f_t / eta_min + v)              [EUR/h]",
        "c_t      = (C_full,t - C_min,t) / (K - P_min)       [EUR/MWh]",
        "B_t      = C_min,t - c_t * P_min                    [EUR/h]",
        "S_t      = C_full,t * startup_full_load_hours       [EUR/Start]",
        "```", "",
        "Die affine Betriebskostenkurve c_t q_t + B_t x_t trifft die beiden vorgegebenen "
        "Kostenpunkte exakt. Startkosten sind ein **zusätzlicher einmaliger Betrag** beim Start; "
        "sie ersetzen nicht die Betriebskosten der ersten Produktionsstunde. Die Startkostenregel "
        "ist vorgegeben, ihr Eurobetrag hängt von den Gas-/CO₂-Kosten der jeweiligen Startstunde ab. "
        "Es wird weder ein Jahresmittelpreis noch ein an Erzeugung angepasster Startkostenwert verwendet. "
        "Eine vorübergehende Leistungsreduktion oder ein kürzerer Modellzeitschritt reduziert den "
        "Betrag dieser vorgegebenen Volllaststunde nicht.", "",
        "Stündliche Kosteninputreihe: `" + config["thermal_cost_column"] + "` aus dem lokalen Marktpreisexport. "
        "CO₂ ist darin bereits enthalten und wird nicht nochmals aufgeschlagen. Die Kostenkurven und "
        "Startbeträge jeder Stunde stehen in `cost_inputs_2024.csv`.", "",
        "Alle finanziellen Vergleiche beziehen sich auf **ein MW installierte Leistung**: "
        "Gewinn/K bzw. S_t/K. Der Nenner bleibt auch bei Teilverfügbarkeit K. "
        "EUR/MW über ein Zeitfenster ist nicht EUR/MWh erzeugter Energie. "
        "Absolute Eurobeträge bleiben zur Nachrechnung in den CSV-Dateien erhalten.", "",
        "| Anlage | Startkosten min. EUR/MW/Start | Jahresmittel EUR/MW/Start | Max. EUR/MW/Start |",
        "|---|---:|---:|---:|",
    ]
    for r in startup_stats.to_dict("records"):
        lines.append(f"| {r['unit_name']} | {r['startup_eur_per_mw_min']:.2f} | {r['startup_eur_per_mw_mean']:.2f} | {r['startup_eur_per_mw_max']:.2f} |")
    lines += [
        "", "Das Jahresmittel dient nur der Beschreibung der stündlichen Startkostenreihe und "
        "wird nicht als Modellparameter verwendet. Es ist auch kein Durchschnitt nur über tatsächliche Starts.", "",
        "## Ergebnisse auf identischen Bewertungsstunden", "",
        "Ein niedrigerer MAE bedeutet einen kleineren mittleren absoluten Erzeugungsfehler. "
        "Positive MAE-Verbesserung spricht hier für das Modell mit Startkosten. "
        "F1 bewertet die Übereinstimmung der Onlinezustände (höher ist besser).", "",
        "| Anlage | Bewertete Stunden | MAE ohne S (MW) | MAE mit S (MW) | Verbesserung (%) | F1 ohne S | F1 mit S |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in comparison.to_dict("records"):
        lines.append(f"| {r['unit_name']} | {int(r['n_valid_hours'])} | {fmt(r['mae_mw_without_startup'])} | "
                     f"{fmt(r['mae_mw_with_startup'])} | {fmt(r['mae_improvement_percent'], 1)} | "
                     f"{fmt(r['f1_without_startup'], 3)} | {fmt(r['f1_with_startup'], 3)} |")
    delta = (comparison.mae_mw_without_startup - comparison.mae_mw_with_startup).dropna()
    lines += ["", f"**Primärer Erzeugungsfehler:** Mit Startkosten verbessert sich der MAE bei "
              f"{int(delta.gt(1e-9).sum())} von {len(delta)} bewertbaren Anlagen, bleibt bei "
              f"{int(delta.abs().le(1e-9).sum())} gleich und verschlechtert sich bei "
              f"{int(delta.lt(-1e-9).sum())}.", "",
              "| Anlage | Beobachtete Starts | Modell ohne S | Modell mit S |",
              "|---|---:|---:|---:|"]
    for r in comparison.to_dict("records"):
        lines.append(f"| {r['unit_name']} | {fmt(r['observed_starts'], 0)} | "
                     f"{fmt(r['modeled_starts_without_startup'], 0)} | {fmt(r['modeled_starts_with_startup'], 0)} |")
    lines += [
        "", "Diese Startzahlen beziehen sich auf direkt benachbarte gültige Beobachtungsstunden, "
        "nicht auf sämtliche Starts des Jahres. Es werden keine Übergänge über Auswertungslücken "
        "konstruiert. Laufzeiten werden nur für Episoden mit beobachteten Grenzen ausgewiesen. "
        "Alle Kennzahlen einschließlich RMSE, Bias und Laufzeiten stehen in `metrics.csv`; "
        "vollständige Modelljahressummen separat in `optimization_summary.csv`.", "",
        "Modellgewinne stehen dort als `operating_horizon_profit_eur_per_mw_capacity`, "
        "stündliche Beiträge in `dispatch_2024.csv` als `profit_eur_per_mw_capacity`. "
        "Das sind modellierte operative Deckungsbeiträge nach den Kosten des jeweiligen Modells, "
        "keine tatsächlichen Anlagengewinne. Ein Vergleich der Zielfunktionswerte zwischen "
        "S=0 und S>0 ist kein wirtschaftlicher Nutzenvergleich unter denselben realen Kosten.", "",
        "[Diagramm des Jahresvergleichs](annual_comparison.png) (zusätzlich als PDF verfügbar). "
        "Es wird mit `plot_case_study_2024.py` aus den gespeicherten Ergebnissen erzeugt.", "",
        "## Daten, Ausschlüsse und Randbedingungen", "",
        f"Verfügbarkeitsmodus: **{availability_mode}**. Bei Verwendung von Ausfallintervallen gilt "
        "die restriktivste verfügbare MW-Leistung je überlappender Stunde; Teilstunden betreffen "
        "konservativ die ganze Stunde. Ohne registriertes Ereignis wird Nennleistung angenommen. "
        "Ein CSV-Ausfallflag wird nicht in einen Vollausfall übersetzt. Redispatch wird nicht als "
        "zusätzlicher Fahrbefehl modelliert.", "",
        "Die Hauptmaske schließt fehlende Erzeugung, unbekannte Zustände oder Ereignisflags, "
        "Redispatch und Unverfügbarkeit aus. Als Unverfügbarkeit zählt das CSV-Flag oder eine "
        "MW-Reduktion aus den Ausfallmeldungen. Ganze zusammenhängende beobachtete Onlineepisoden "
        "mit solchen Eingriffen werden ausgeschlossen. Die Maske wird **einmal über das gesamte Jahr** "
        "gebildet; Betriebsphasen werden an der Jahresmitte nicht künstlich getrennt.", "",
        f"Zusätzlich bleiben die ersten und letzten **{config['boundary_hours_excluded_each_side']} Stunden "
        "des Jahres** außerhalb der Hauptbewertung. An der Jahresmitte gibt es keinen Randausschluss. "
        "Alle Stunden bleiben Teil des Optimierungshorizonts. Beide Modelle starten mit "
        f"dem konfigurierten Zustand **{'ON' if config['initial_online'] else 'OFF'}**, ohne Übernahme "
        "eines später beobachteten Zustands. Der Restwert beider Endzustände ist null. "
        "Es gibt keinen künstlichen Abschaltzwang nach der letzten Stunde.", "",
        "| Anlage | Fehlende Erzeugung h | Erzeugung über Nennleistung h | Redispatch h | Ausfallflag h |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in audit.to_dict("records"):
        lines.append(f"| {r['unit_name']} | {r['missing_generation_hours']} | {r['generation_above_capacity_hours']} | "
                     f"{r['redispatch_hours']} | {r['unavailability_hours']} |")
    lines += [
        "", "Die Erzeugung bleibt unverändert, auch oberhalb der Nennleistung; fehlende Werte "
        "werden nicht zu null. `metrics.csv` enthält als ergänzende Diagnostiken nur stundenweise "
        "Ereignisausschlüsse und einen zusätzlichen Ausschluss von Erzeugung oberhalb der Nennleistung. "
        "Sie verändern die Parameter und das primäre Ergebnis nicht. `sample_masks_2024.csv` "
        "dokumentiert jede bewertete und ausgeschlossene Stunde. Überlappende Ausschlussgründe "
        "dürfen nicht einfach addiert werden.", "",
        "Hamm-Uentrop 10 wird nun mit beiden Modellen bewertet, auch wenn das erste Halbjahr "
        "durchgehend Ausfallkennzeichen enthält: Für diesen Vergleich sind keine Trainingsstunden nötig.", "",
        "## Aussage und Grenzen", "",
        "Die gemeinsamen technischen Parameter und die Startkostenregel sind vor diesem Vergleich "
        "festgelegt und werden nicht an die Erzeugung angepasst. Die Einsatzoptimierung kennt "
        "weiterhin sämtliche realisierten Preise und Ausfälle des Modelljahres: **Ex ante "
        "festgelegte Annahmen bedeuten hier keinen Ex-ante-Prognosetest des Kraftwerkseinsatzes.** "
        "Das ist ein bedingter Ex-post-Vergleich zweier Modelle.", "",
        "Die Preisnehmerannahme und die Ausschlüsse lösen die gemeinsame Bestimmung von Preis und "
        "Erzeugung nicht auf. Die Auswahl von Stunden ohne bekannte Eingriffe ist ebenfalls selektiv. "
        "Rampen, Mindestlauf-/Stillstandszeiten, Prognosefehler und unterschiedliche Warm-/Kaltstarts "
        "sind nicht enthalten. Deshalb ist die beobachtete Modellgüte kein kausaler Nachweis realer "
        "Startkosten. Kapazitätsabweichungen, mögliche Brutto-/Netto-Unterschiede und Melderevisionen "
        "bleiben Datenfragen.", "",
        "Reproduzierbarkeit: `run_config.json`, `parameters_used.csv`, `cost_inputs_2024.csv`, "
        "`input_manifest.csv`. Der vorherige kalibrierte Vergleich liegt weiterhin separat "
        "unter `../empirical_2024/` und verwendet andere Parameter und Bewertungsfenster.", "",
    ]
    (output / "report.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observations", type=Path, default=ROOT.parent /
                        "german_blocks_generation_capacity_redispatch_unavailability_2023_2024.csv")
    parser.add_argument("--parameters", type=Path, default=ROOT / "parameters_2024.json")
    parser.add_argument("--outage-events", type=Path, default=PROJECT / "data/external/entsoe_gas_outages_normalized.csv")
    parser.add_argument("--nominal-availability", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "results/fixed_parameters_2024")
    args = parser.parse_args()
    config = json.loads(args.parameters.read_text(encoding="utf-8"))
    units = resolve_units(config)
    obs, audit = load_observations(args.observations, units)
    market_path = ROOT / "data/market_2024.csv"
    market = pd.read_csv(market_path)
    market.index = pd.to_datetime(market.pop("DateTime"), utc=True)
    if market.index.has_duplicates:
        raise ValueError("Duplicate market timestamps.")
    market = market.reindex(INDEX_2024)
    events = None if args.nominal_availability else pd.read_csv(args.outage_events)
    availability_mode = "Nennleistung durchgehend angenommen" if events is None else "Normalisierte Ausfallintervalle"
    metrics, dispatches, masks, all_costs, summaries, startup_stats = [], [], [], [], [], []
    for unit in units:
        uid, nominal = unit["unit_id"], unit["nominal_capacity_mw"]
        frame = obs.loc[obs.block_id.eq(uid)].copy()
        if events is None:
            av = pd.DataFrame({"available_capacity_mw": nominal, "unavailability_flag": 0,
                "registered_event_present": False, "reported_installed_differs_from_nominal": False}, index=INDEX_2024)
        else:
            av = availability_from_events(events, uid, INDEX_2024, nominal)
        boundary = config["boundary_hours_excluded_each_side"]
        primary = window_mask(frame, av.unavailability_flag, boundary_hours=boundary)
        hourly = window_mask(frame, av.unavailability_flag, boundary_hours=boundary, exclude_cycles=False)
        capacity = primary & frame.generation_mw.le(frame.capacity_mw + .01)
        samples = {"primary": primary, "hourly_only": hourly, "without_capacity_exceedances": capacity}
        masks.append(frame.join(av.add_prefix("events_")).assign(
            valid_primary=primary, valid_hourly_only=hourly, valid_without_capacity_exceedances=capacity,
            observed_online=observed_online_state(frame.generation_mw)))
        ix = audit.unit_id.eq(uid)
        for key, value in {
            "event_reduced_capacity_hours": int(av.unavailability_flag.sum()),
            "csv_event_flag_disagreement_hours": int(frame.unavailability.ne(av.unavailability_flag).sum()),
            "outage_installed_nominal_disagreement_hours": int(av.reported_installed_differs_from_nominal.sum()),
            "generation_above_available_hours": int(frame.generation_mw.gt(av.available_capacity_mw + .01).sum()),
            "primary_valid_hours": int(primary.sum()), "hourly_only_valid_hours": int(hourly.sum()),
            "additional_cycle_exclusion_hours": int((hourly & ~primary).sum()),
        }.items():
            audit.loc[ix, key] = value
        costs = cost_inputs(market[config["thermal_cost_column"]], unit, config)
        all_costs.append(costs.assign(unit_id=uid, thermal_cost_eur_per_mwh=market[config["thermal_cost_column"]]))
        startup_stats.append({"unit_id": uid, "unit_name": unit["name"],
            "startup_eur_min": costs.prescribed_startup_cost_eur.min(),
            "startup_eur_mean": costs.prescribed_startup_cost_eur.mean(),
            "startup_eur_max": costs.prescribed_startup_cost_eur.max(),
            "startup_eur_per_mw_min": costs.prescribed_startup_cost_eur_per_mw.min(),
            "startup_eur_per_mw_mean": costs.prescribed_startup_cost_eur_per_mw.mean(),
            "startup_eur_per_mw_max": costs.prescribed_startup_cost_eur_per_mw.max()})
        for variant, startup in [("without_startup", 0.), ("with_startup", costs.prescribed_startup_cost_eur_per_mw)]:
            result = optimize_dispatch(market.da_price_eur_per_mwh,
                marginal_cost=costs.marginal_cost_eur_per_mwh, no_load_cost=costs.no_load_cost_eur_per_hour,
                nominal_capacity_mw=nominal, minimum_load_mw=unit["minimum_load_mw"],
                startup_cost_eur_per_mw=startup, available_capacity=av.available_capacity_mw,
                initial_online=config["initial_online"])
            for sample, mask in samples.items():
                metrics.append({"unit_id": uid, "unit_name": unit["name"], "variant": variant,
                    "sample": sample, "period": "full_year_2024", **score(frame.generation_mw, result.dispatch, mask)})
            summaries.append({"unit_id": uid, "unit_name": unit["name"], "variant": variant, **result.summary})
            dispatches.append(result.dispatch.assign(unit_id=uid, unit_name=unit["name"], variant=variant,
                                                     generation_mw=frame.generation_mw, valid_for_evaluation=primary))
        print(f"{unit['name']}: MSO={unit['minimum_load_mw']:.2f} MW; evaluated={int(primary.sum())}/8784 h", flush=True)
    metric_frame = pd.DataFrame(metrics)
    comparison = make_comparison(metric_frame)
    stats = pd.DataFrame(startup_stats)
    args.output.mkdir(parents=True, exist_ok=True)
    # A previous validation belongs to the previous output contents, not this new run.
    (args.output / "verification.json").unlink(missing_ok=True)
    for filename, data in [("data_audit.csv", audit), ("metrics.csv", metric_frame),
                           ("comparison.csv", comparison), ("parameters_used.csv", pd.DataFrame(units)),
                           ("startup_cost_statistics.csv", stats), ("optimization_summary.csv", pd.DataFrame(summaries))]:
        data.to_csv(args.output / filename, index=False)
    for filename, frames in [("sample_masks_2024.csv", masks), ("cost_inputs_2024.csv", all_costs),
                             ("dispatch_2024.csv", dispatches)]:
        pd.concat(frames).to_csv(args.output / filename, index_label="timestamp_utc")
    (args.output / "run_config.json").write_text(json.dumps({
        "parameters": config, "resolved_units": units, "calibration_performed": False,
        "start_inclusive_utc": str(INDEX_2024[0]), "end_exclusive_utc": "2025-01-01 00:00:00+00:00",
        "optimization_horizons_per_unit": 1, "variants": ["without_startup", "with_startup"],
        "parameter_source": "common assumptions prescribed by user; capacity metadata",
        "availability_mode": availability_mode, "terminal_values": [0, 0],
        "perfect_foresight_within_year": True, "observed_generation_used_for_parameter_fitting": False,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    inputs = [args.observations, args.parameters, market_path]
    if events is not None:
        inputs.append(args.outage_events)
    inputs += [ROOT / name for name in ["run_case_study_2024.py", "optimization.py", "evaluation.py",
        "observations.py", "availability.py", "fixed_parameters.py", "plot_case_study_2024.py"]]
    manifest = []
    for path in inputs:
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        manifest.append({"source_file": str(path.resolve()), "sha256": digest})
    pd.DataFrame(manifest).to_csv(args.output / "input_manifest.csv", index=False)
    render_report(args.output, config, units, audit, comparison, stats, availability_mode)
    print(comparison[["unit_name", "mae_mw_without_startup", "mae_mw_with_startup", "mae_improvement_percent"]].to_string(index=False))
    print(f"Report: {args.output / 'report.md'}", flush=True)


if __name__ == "__main__":
    main()
