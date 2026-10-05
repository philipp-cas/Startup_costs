"""Seven-block empirical 2024 comparison, conditional on provisional technical parameters.

Startup costs are selected on January-June only. July-December has a separate
optimization horizon, with its initial state taken from the final training hour.
Both windows use ex-post price/availability foresight. This is not causal estimation.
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
from observations import INDEX_2024, SPLIT, load_observations, test_initial_state, window_mask
from optimization import affine_costs_from_efficiencies, optimize_dispatch


ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]
GRID = [float(s) for s in range(0, 401, 20)]


def select_start_cost(grid_scores: pd.DataFrame) -> float:
    """Training scores only; exact ties choose the smaller grid parameter."""
    eligible = grid_scores.loc[np.isfinite(grid_scores.mae_mw)]
    if eligible.empty:
        raise ValueError("No valid training sample for startup-cost selection.")
    return float(eligible.sort_values(["mae_mw", "startup_cost_eur_per_mw"]).iloc[0].startup_cost_eur_per_mw)


def score(actual, dispatch, mask):
    if not mask.any():
        return {"status": "no_valid_observations", "n_valid_hours": 0,
                "n_excluded_hours": len(mask), "mae_mw": np.nan, "f1": np.nan}
    return {"status": "scored", **evaluate_dispatch(actual, dispatch, mask)}


def render_report(output, audit, selected, metrics):
    def fmt(value, digits=2):
        return "—" if pd.isna(value) else f"{value:.{digits}f}"

    lines = [
        "# Empirische Blockfallstudie 2024 – erster bedingter Vergleich", "",
        "Alle sieben Anlagen der gelieferten CSV werden einbezogen. Ausschließlich Beobachtungen "
        "vom 01.01. bis 31.12.2024 werden importiert und bewertet (UTC, 8.784 Stunden je Anlage).", "",
        "**Status:** Die Datenanbindung und der Modellvergleich sind ausführbar. Die Startkostenkalibrierung "
        "ist vorläufig und bedingt auf die bisherigen technischen Parameter. Sie identifiziert noch keine "
        "kausalen oder unabhängig validierten technischen Startkosten.", "",
        "## Datenprüfung", "",
        "| Anlage | Fehlende Erzeugung h | Nennleistung MW | Maximum MW | Über Nennleistung h | Redispatch h | Unverfügbarkeit h |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in audit.to_dict("records"):
        lines.append(f"| {r['unit_name']} | {r['missing_generation_hours']} | {r['capacity_min_mw']:.0f} | "
                     f"{r['generation_max_mw']:.2f} | {r['generation_above_capacity_hours']} | "
                     f"{r['redispatch_hours']} | {r['unavailability_hours']} |")
    lines += [
        "", "Die vollständigen Prüfzahlen stehen in `data_audit.csv`. Die Erzeugung wird weder auf "
        "Nennleistung begrenzt noch bei fehlenden Werten mit null aufgefüllt. Überhöhte Erzeugung bleibt "
        "im primären Fehlermaß enthalten und wird separat ausgewiesen. Eine automatische Kapazitätsanpassung "
        "an das Maximum des ganzen Jahres findet nicht statt.", "",
        "`capacity_mw` enthält in dieser Datei konstante Nennleistungen je Anlage. Ein binäres "
        "`unavailability` gibt keine verfügbare MW-Zahl an und erzwingt deshalb kein OFF. Der Hauptlauf "
        "verwendet die separat vorhandenen normalisierten Ausfallintervalle als vorläufige MW-Grenzen. "
        "Bei Überlappung gilt die kleinste gemeldete verfügbare Leistung; ohne Meldung wird Nennleistung "
        "angenommen. Teilstundenereignisse begrenzen konservativ die ganze Stunde. Quellenabdeckung, "
        "Melderevisionen und Brutto-/Netto-Abgrenzung bleiben zu klären. Der gewählte Modus steht in `run_config.json`.", "",
        "Die neue CSV liefert die Redispatchkennzeichen. Unverfügbarkeit aus der CSV **oder** eine "
        "Leistungsreduktion in den Ausfallintervallen führt zum Ausschluss aus der Bewertung. Ganze "
        "beobachtete Onlineepisoden mit solchen Eingriffen, Redispatch oder unbekannten Ereignisflags "
        "werden ebenfalls ausgeschlossen. Fehlende Erzeugung unterbricht beobachtete Episoden. "
        "`sample_masks_2024.csv` macht die Auswahl stundenweise nachvollziehbar. Die Stichprobe beschreibt "
        "damit ausgewählte Stunden ohne bekannte Eingriffe, nicht den gesamten Jahresbetrieb.", "",
        "## Kalibrierung und zeitlich getrennter Vergleich", "",
        "Januar–Juni dient allein zur Auswahl von S aus 0, 20, …, 400 EUR/MW Nennleistung pro Start "
        "nach kleinstem MAE der Erzeugung. Bei gleichen Fehlern wird das kleinere S gewählt. "
        "Juli–Dezember wird anschließend mit diesem S bewertet. Preise, Einsatzfolgen und Masken des "
        "Testhalbjahres gehen nicht in diese Auswahl ein. Die beiden Optimierungshorizonte werden "
        "getrennt gelöst. Der Test startet mit dem beobachteten Zustand am Ende Juni, bei unbekanntem "
        "Zustand mit dem konfigurierten Ersatzwert. Restwerte sind null. Die ersten und letzten 24 Stunden "
        "jedes Halbjahres bleiben im Optimierungshorizont, aber außerhalb der Bewertung. Dies begrenzt "
        "Randprobleme, beseitigt sie nicht nachweislich vollständig.", "",
        "Verglichen werden S=0, der vorab konfigurierte Referenzwert S=80 und das ausschließlich im "
        "ersten Halbjahr ausgewählte S. Alle sonstigen Annahmen und die Bewertungsstunden bleiben gleich. "
        "Die folgende Tabelle vergleicht S=0 mit dem ausgewählten S im zweiten Halbjahr. "
        "Positive MAE-Verbesserung bedeutet geringeren Erzeugungsfehler.", "",
        "| Anlage | Training h | Test h | Gewähltes S EUR/MW | MAE S=0 MW | MAE S=80 MW | MAE gewähltes S MW | MAE-Verbesserung % | F1 S=0 / gewählt |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    test = metrics.loc[(metrics.window == "test") & (metrics["sample"] == "primary")]
    for r in selected.to_dict("records"):
        rows = test.loc[test.unit_id.eq(r["unit_id"])].set_index("variant")
        base, fitted = rows.loc["without_startup"], rows.loc["selected_startup"]
        fixed = rows.loc["fixed_startup"]
        improvement = 100 * (base.mae_mw - fitted.mae_mw) / base.mae_mw if base.mae_mw > 0 else np.nan
        lines.append(f"| {r['unit_name']} | {r['training_valid_hours']} | {int(fitted.n_valid_hours)} | "
                     f"{fmt(r['selected_startup_eur_per_mw'], 0)} | {fmt(base.mae_mw)} | {fmt(fixed.mae_mw)} | {fmt(fitted.mae_mw)} | "
                     f"{fmt(improvement, 1)} | {fmt(base.f1, 3)} / {fmt(fitted.f1, 3)} |")
    comparison = test.pivot(index="unit_id", columns="variant", values="mae_mw")
    delta = (comparison.without_startup - comparison.selected_startup).dropna()
    lines += ["", f"**Befund für das primäre Fehlermaß:** Von {len(delta)} Anlagen mit einem "
              f"ausgewählten S verbessert sich der Test-MAE bei {int(delta.gt(1e-9).sum())}, "
              f"bleibt bei {int(delta.abs().le(1e-9).sum())} gleich und verschlechtert sich bei "
              f"{int(delta.lt(-1e-9).sum())}. Das betrifft den Erzeugungs-MAE unter den verwendeten "
              "Annahmen; andere Kennzahlen können anders reagieren. Aus diesem Vergleich allein "
              "lässt sich nicht ableiten, ob eine Anlage reale Startkosten hat.", "",
              "Kalibrierungsgrenzen und Stichprobenhinweise je Anlage:", ""]
    for r in selected.to_dict("records"):
        if pd.isna(r["selected_startup_eur_per_mw"]):
            lines.append(f"- {r['unit_name']}: {r['selection_note']}. Der feste Vergleich S=0/S=80 bleibt enthalten.")
            continue
        lines.append(f"- {r['unit_name']}: {r['selection_note']}; "
                     f"{r['training_observed_starts']} beobachtete Starts mit gültigen Nachbarstunden im Training. "
                     f"Gridwerte innerhalb von 1 % des minimalen Trainings-MAE: "
                     f"{r['near_best_min_eur_per_mw']:.0f}–{r['near_best_max_eur_per_mw']:.0f} EUR/MW.")
    lines += [
        "", "Der Bereich innerhalb von 1 % ist eine deskriptive Sensitivität des untersuchten Grids, "
        "kein Konfidenzintervall. Ein Randoptimum oder ein breiter Bereich spricht gegen eine präzise "
        "Parameterbestimmung. Ein Optimum bei S=0 ist als mögliches Ergebnis zugelassen.", "",
        "Diagramme lassen sich mit `plot_calibrated_case_2024.py` aus diesen Ergebnissen erzeugen: "
        "[Testvergleich](test_comparison.png) und [Kalibrierungskurven](calibration_profiles.png), "
        "jeweils zusätzlich als PDF.", "",
        "`metrics.csv` enthält zusätzlich MAE, RMSE, Bias, Onlineklassifikation, Starts, Abschaltungen "
        "und vollständig beobachtete Laufzeiten. Starts zählen nur bei zwei direkt benachbarten "
        "gültigen Stunden; über Maskenlücken wird kein Start konstruiert. Als Diagnostik werden der "
        "stundenweise Ausschluss ohne Ausschluss ganzer Onlineepisoden und eine Bewertung ohne Stunden "
        "oberhalb der Nennleistung ausgewiesen. Diese Diagnostiken verändern weder Parameterwahl noch "
        "primäres Ergebnis. `dispatch_2024.csv` enthält Beobachtungen und alle drei Modellvarianten.", "",
        "## Interpretation, Endogenität und offene Punkte", "",
        "1. Der Vergleich zeigt den zusätzlichen Erklärungsbeitrag eines Startkostenparameters bei "
        "festen übrigen Modellannahmen. Rampen, Mindestlauf- und Mindeststillstandszeiten, Wärmeverpflichtungen "
        "und unterschiedliche Warm-/Kaltstarts fehlen. S kann deren Wirkung teilweise aufnehmen.",
        "2. Strompreise werden als gegeben behandelt, obwohl Strompreise und Erzeugung im Markt gemeinsam "
        "entstehen können. Das ist eine Preisnehmerannahme, keine Lösung des Endogenitätsproblems. "
        "Redispatch- und Ausfallausschlüsse beseitigen diese Gleichzeitigkeit nicht und können selbst "
        "eine selektive Stichprobe erzeugen. Hier werden weder Instrumentvariablen noch kausale Effekte geschätzt.",
        "3. Beide Halbjahre werden mit vollständiger Kenntnis ihrer realisierten Preise und Ausfälle "
        "optimiert. Der Vergleich ist ex post und kein Prognosetest mit historisch verfügbaren Informationen.",
        "4. Die technischen Parameter der ursprünglichen fünf Anlagen stammen aus der alten v2. "
        "Für Hamm-Uentrop 10 und Knapsack 1 werden die vorhandenen Efemod-Schätzungen für 2023–2024 "
        "verwendet. Damit sind die technischen Eingaben nicht durchweg unabhängig vom Testjahr. "
        "Die Rohbeobachtungen der Fallstudie bleiben ausschließlich 2024; die frühere Schätzperiode "
        "der Parameter wird ausdrücklich offengelegt. Ein sauberer unabhängiger Test erfordert "
        "technische Quellen oder eine erneute Schätzung sämtlicher datenabhängiger Parameter nur im Training.",
        "5. Die Abweichungen zwischen Nennleistung, beobachteter Leistung und Ausfallmeldungen müssen "
        "vor einer finalen Parameterschätzung geklärt werden. Die zusätzliche Anlagenzahl ersetzt "
        "keine ausreichende Zahl unbeeinflusster Onlineepisoden je Anlage.", "",
        "**Nächster fachlicher Schritt:** Kapazitäts-/Erzeugungsabgrenzung und technische Parameter "
        "bereinigen, dann den unveränderten Vergleich erneut ausführen. Die vorliegenden Zahlen "
        "eignen sich als Diagnose des Ansatzes, noch nicht als finale Parameterschätzungen für das Paper.", "",
        "Quellprüfsummen und Softwaredateien: `input_manifest.csv`; vollständige Einstellungen: "
        "`run_config.json`; alle getesteten S: `calibration_grid.csv`; ausgewählte Werte: `selected_parameters.csv`.", "",
    ]
    (output / "report.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observations", type=Path, default=ROOT.parent /
                        "german_blocks_generation_capacity_redispatch_unavailability_2023_2024.csv")
    parser.add_argument("--parameters", type=Path, default=ROOT / "parameters_calibrated_2024.json")
    parser.add_argument("--outage-events", type=Path, default=PROJECT / "data/external/entsoe_gas_outages_normalized.csv")
    parser.add_argument("--nominal-availability", action="store_true", help="Assume nominal MW throughout; retain CSV event exclusions")
    parser.add_argument("--output", type=Path, default=ROOT / "results/empirical_2024")
    args = parser.parse_args()
    config = json.loads(args.parameters.read_text(encoding="utf-8"))
    observations, audit = load_observations(args.observations, config["units"])
    market_path = ROOT / "data/market_2024.csv"
    market = pd.read_csv(market_path)
    market.index = pd.to_datetime(market.pop("DateTime"), utc=True)
    if market.index.has_duplicates:
        raise ValueError("Duplicate market timestamps.")
    market = market.reindex(INDEX_2024)
    events = None if args.nominal_availability else pd.read_csv(args.outage_events)
    args.output.mkdir(parents=True, exist_ok=True)
    all_grid, selections, metrics, dispatches, masks = [], [], [], [], []
    for unit in config["units"]:
        uid, nominal = unit["unit_id"], unit["nominal_capacity_mw"]
        obs = observations.loc[observations.block_id.eq(uid)].copy()
        if events is None:
            available = pd.DataFrame({"available_capacity_mw": nominal,
                                      "unavailability_flag": 0,
                                      "registered_event_present": False,
                                      "reported_installed_differs_from_nominal": False}, index=INDEX_2024)
        else:
            available = availability_from_events(events, uid, INDEX_2024, nominal)
        ix = audit.unit_id.eq(uid)
        audit.loc[ix, "event_reduced_capacity_hours"] = int(available.unavailability_flag.sum())
        audit.loc[ix, "csv_event_flag_disagreement_hours"] = int(obs.unavailability.ne(available.unavailability_flag).sum())
        audit.loc[ix, "outage_installed_nominal_disagreement_hours"] = int(available.reported_installed_differs_from_nominal.sum())
        audit.loc[ix, "generation_above_available_hours"] = int(obs.generation_mw.gt(available.available_capacity_mw + .01).sum())
        costs = affine_costs_from_efficiencies(market[config["thermal_cost_column"]],
            nominal_capacity_mw=nominal, minimum_load_mw=unit["minimum_load_mw"],
            efficiency_full=unit["efficiency_full"],
            efficiency_minimum=unit["efficiency_full"] - config["efficiency_loss_at_minimum"],
            variable_om_eur_per_mwh=config["variable_om_eur_per_mwh"])
        train = obs.loc[obs.index < SPLIT]
        test_initial, initial_source = test_initial_state(train.generation_mw, config["initial_online"])
        window_data = {}
        for label, select in [("train", obs.index < SPLIT), ("test", obs.index >= SPLIT)]:
            frame, av = obs.loc[select], available.loc[select]
            mask = window_mask(frame, av.unavailability_flag)
            hourly_mask = window_mask(frame, av.unavailability_flag, exclude_cycles=False)
            capacity_mask = mask & frame.generation_mw.le(frame.capacity_mw + .01)
            initial = config["initial_online"] if label == "train" else test_initial
            window_data[label] = (frame, av, mask, hourly_mask, capacity_mask, initial)
            masks.append(frame.join(av.add_prefix("events_")).assign(
                window=label, valid_primary=mask, valid_hourly_only=hourly_mask,
                valid_without_capacity_exceedances=capacity_mask,
                observed_online=observed_online_state(frame.generation_mw)))
        training_mask = window_data["train"][2]

        def solve_window(label, startup):
            frame, av, _, _, _, initial = window_data[label]
            idx = frame.index
            return optimize_dispatch(market.loc[idx, "da_price_eur_per_mwh"],
                marginal_cost=costs.loc[idx, "marginal_cost_eur_per_mwh"],
                no_load_cost=costs.loc[idx, "no_load_cost_eur_per_hour"],
                nominal_capacity_mw=nominal, minimum_load_mw=unit["minimum_load_mw"],
                startup_cost_eur_per_mw=startup, available_capacity=av.available_capacity_mw,
                initial_online=initial)

        grid_rows = []
        training_results = {}
        for startup in GRID:
            mae = np.nan
            if training_mask.any():
                result = solve_window("train", startup)
                training_results[startup] = result
                mae = (result.dispatch.power_mw[training_mask] - train.generation_mw[training_mask]).abs().mean()
            grid_rows.append({"unit_id": uid, "unit_name": unit["name"],
                              "startup_cost_eur_per_mw": startup, "mae_mw": mae,
                              "n_valid_hours": int(training_mask.sum())})
        grid_frame = pd.DataFrame(grid_rows)
        chosen = select_start_cost(grid_frame) if training_mask.any() else np.nan
        best_mae = grid_frame.mae_mw.min()
        near = grid_frame.loc[grid_frame.mae_mw.le(best_mae * 1.01 + 1e-10), "startup_cost_eur_per_mw"]
        training_score = score(train.generation_mw, training_results[chosen].dispatch, training_mask) if training_mask.any() else {}
        note = "inneres Gridoptimum"
        if pd.isna(chosen):
            note = "Keine gültigen Trainingsstunden; S nicht kalibrierbar"
        elif chosen == max(GRID):
            note = "Optimum am oberen Gridrand; keine abgeschlossene Parameterbestimmung"
        elif chosen == 0:
            note = "S=0 ausgewählt; kein positiver Startkostenparameter nach diesem Kriterium"
        if len(near) > 1:
            note += "; mehrere nahezu gleich gute Gridwerte"
        if training_mask.any() and training_score.get("observed_starts", 0) < 10:
            note += "; weniger als zehn auswertbare beobachtete Trainingsstarts"
        selections.append({"unit_id": uid, "unit_name": unit["name"],
            "selected_startup_eur_per_mw": chosen, "selected_startup_eur_per_start": chosen * nominal,
            "training_mae_mw": best_mae, "training_valid_hours": int(training_mask.sum()),
            "training_observed_starts": training_score.get("observed_starts", 0),
            "near_best_min_eur_per_mw": near.min(), "near_best_max_eur_per_mw": near.max(),
            "selection_note": note, "test_initial_online": test_initial,
            "test_initial_state_source": initial_source})
        all_grid.append(grid_frame)
        for label, (frame, av, mask, hourly_mask, capacity_mask, initial) in window_data.items():
            for variant, startup in [("without_startup", 0.), ("fixed_startup", float(config["startup_cost_eur_per_mw"])),
                                     ("selected_startup", chosen)]:
                if pd.isna(startup):
                    for sample, valid in [("primary", mask), ("hourly_only", hourly_mask),
                                          ("without_capacity_exceedances", capacity_mask)]:
                        metrics.append({"unit_id": uid, "unit_name": unit["name"], "window": label,
                            "variant": variant, "sample": sample, "startup_cost_eur_per_mw": np.nan,
                            "status": "not_calibrated_no_training_sample", "n_valid_hours": int(valid.sum()),
                            "n_excluded_hours": int((~valid).sum()), "mae_mw": np.nan, "f1": np.nan})
                    continue
                result = training_results[startup] if label == "train" and startup in training_results else solve_window(label, startup)
                for sample, valid in [("primary", mask), ("hourly_only", hourly_mask),
                                      ("without_capacity_exceedances", capacity_mask)]:
                    metrics.append({"unit_id": uid, "unit_name": unit["name"], "window": label,
                        "variant": variant, "sample": sample, "startup_cost_eur_per_mw": startup,
                        **score(frame.generation_mw, result.dispatch, valid)})
                dispatches.append(result.dispatch.assign(unit_id=uid, unit_name=unit["name"],
                    window=label, variant=variant, startup_cost_eur_per_mw=startup,
                    generation_mw=frame.generation_mw, valid_for_evaluation=mask))
        print(f"{unit['name']}: train n={int(training_mask.sum())}, selected S={chosen:g}, "
              f"test n={int(window_data['test'][2].sum())}", flush=True)
    selected, metric_frame = pd.DataFrame(selections), pd.DataFrame(metrics)
    audit.to_csv(args.output / "data_audit.csv", index=False)
    selected.to_csv(args.output / "selected_parameters.csv", index=False)
    pd.concat(all_grid).to_csv(args.output / "calibration_grid.csv", index=False)
    metric_frame.to_csv(args.output / "metrics.csv", index=False)
    pd.concat(masks).to_csv(args.output / "sample_masks_2024.csv", index_label="timestamp_utc")
    pd.concat(dispatches).to_csv(args.output / "dispatch_2024.csv", index_label="timestamp_utc")
    (args.output / "run_config.json").write_text(json.dumps({
        "parameters": config, "startup_grid_eur_per_mw": GRID,
        "training_start_inclusive": str(INDEX_2024[0]), "training_end_exclusive": str(SPLIT),
        "test_start_inclusive": str(SPLIT), "test_end_exclusive": "2025-01-01 00:00:00+00:00",
        "selection_metric": "training primary sample generation MAE; tie: lower S",
        "boundary_hours_excluded_each_side_each_window": 24,
        "availability_mode": "nominal assumption" if events is None else "normalized outage intervals; minimum overlapping available MW",
        "terminal_values": [0, 0], "perfect_foresight_within_each_window": True,
        "technical_parameters_independent_of_test_data": False,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    inputs = [args.observations, args.parameters, market_path, ROOT / "data/source_manifest.csv",
              *sorted(ROOT.glob("*.py"))]
    if events is not None:
        inputs.append(args.outage_events)
    for name in ["minimum_load_estimates.csv", "efficiency_estimates.csv"]:
        inputs.append(ROOT / "data/reference" / name)
    manifest = []
    for path in inputs:
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        manifest.append({"source_file": str(path.resolve()), "sha256": digest})
    pd.DataFrame(manifest).to_csv(args.output / "input_manifest.csv", index=False)
    render_report(args.output, audit, selected, metric_frame)
    print(f"Report: {args.output / 'report.md'}", flush=True)


if __name__ == "__main__":
    main()
