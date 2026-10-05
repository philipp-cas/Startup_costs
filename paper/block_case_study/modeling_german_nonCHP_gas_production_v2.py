"""Standalone 2024 benchmark replacing the legacy blockwise dispatch heuristic.

The unchanged original is in original/. This runner uses local input files and
never connects to databases or imports a ParFUM component. It does not calibrate
parameters. For the annual empirical comparison use run_case_study_2024.py.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from availability import availability_from_events
from optimization import optimize_dispatch
from fixed_parameters import cost_inputs, resolve_units


CASE_ROOT = Path(__file__).resolve().parent


def timestamp(value: str) -> pd.Timestamp:
    return pd.to_datetime(value, utc=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2024-01-01", help="Inclusive UTC timestamp within 2024")
    parser.add_argument("--end", default="2025-01-01", help="Exclusive UTC timestamp, at most 2025-01-01")
    parser.add_argument("--parameters", type=Path, default=CASE_ROOT / "parameters_2024.json")
    parser.add_argument("--unit", help="One configured unit ID; default: all seven units")
    parser.add_argument("--startup-cost", type=float, help="EUR per MW nominal capacity per start")
    parser.add_argument("--outage-events", type=Path,
                        help="Normalized CSV with UnitID, DateTime, DateTimeEnd, Available, Installed")
    args = parser.parse_args()
    start, end = timestamp(args.start), timestamp(args.end)
    if not timestamp("2024-01-01") <= start < end <= timestamp("2025-01-01"):
        parser.error("Only the case-study year 2024 is supported; --end is exclusive.")
    if start != start.floor("h") or end != end.floor("h"):
        parser.error("Start and end must be aligned to full UTC hours.")
    config = json.loads(args.parameters.read_text(encoding="utf-8"))
    units = resolve_units(config)
    if args.unit:
        units = [u for u in units if u["unit_id"] == args.unit]
        if not units:
            parser.error(f"Unknown unit: {args.unit}")
    if args.startup_cost is not None and (not np.isfinite(args.startup_cost) or args.startup_cost <= 0):
        parser.error("--startup-cost must be finite and positive; S=0 is always run as the benchmark.")
    market_path = CASE_ROOT / "data/market_2024.csv"
    market = pd.read_csv(market_path)
    market["DateTime"] = pd.to_datetime(market.DateTime, utc=True)
    market = market.set_index("DateTime").sort_index()
    if market.index.has_duplicates:
        raise ValueError("Duplicate market timestamps.")
    index = pd.date_range(start, end, freq="h", inclusive="left")
    market = market.reindex(index)
    events = pd.read_csv(args.outage_events) if args.outage_events else None
    output_dir = CASE_ROOT / "results" / f"optimization_{start:%Y%m%dT%H}_{end:%Y%m%dT%H}"
    output_dir.mkdir(parents=True, exist_ok=True)
    summaries = []
    availability_frames = []
    for unit in units:
        uid = unit["unit_id"]
        nominal = unit["nominal_capacity_mw"]
        if events is None:
            availability = pd.DataFrame({
                "available_capacity_mw": nominal,
                "registered_event_present": False,
                "reported_installed_differs_from_nominal": False,
                "unavailability_flag": pd.array([0] * len(index), dtype="Int8"),
            }, index=index)
        else:
            availability = availability_from_events(events, uid, index, nominal)
        availability_frames.append(availability.assign(unit_id=uid))
        costs = cost_inputs(market[config["thermal_cost_column"]], unit, config)
        startup = costs.prescribed_startup_cost_eur_per_mw if args.startup_cost is None else args.startup_cost
        for label, start_cost in [("without_startup", 0.0), ("with_startup", startup)]:
            result = optimize_dispatch(
                market.da_price_eur_per_mwh,
                marginal_cost=costs.marginal_cost_eur_per_mwh,
                no_load_cost=costs.no_load_cost_eur_per_hour,
                nominal_capacity_mw=nominal, minimum_load_mw=unit["minimum_load_mw"],
                startup_cost_eur_per_mw=start_cost,
                available_capacity=availability.available_capacity_mw,
                initial_online=config["initial_online"],
            )
            result.dispatch.join(result.values).to_csv(output_dir / f"{uid}_{label}.csv", index_label="DateTime")
            summaries.append({
                "unit_id": uid, "unit_name": unit["name"], "variant": label,
                "available_below_minimum_hours": int(availability.available_capacity_mw.lt(unit["minimum_load_mw"]).sum()),
                "outage_nominal_mismatch_hours": int(availability.reported_installed_differs_from_nominal.sum()),
                **result.summary,
            })
    summary = pd.DataFrame(summaries)
    summary.to_csv(output_dir / "summary.csv", index=False)
    pd.concat(availability_frames).to_csv(output_dir / "availability_used.csv", index_label="DateTime")
    (output_dir / "parameters_used.json").write_text(json.dumps({
        **config, "units": units, "startup_cost_override_eur_per_mw": args.startup_cost,
        "start_inclusive_utc": str(start), "end_exclusive_utc": str(end),
        "terminal_value_offline_eur": 0, "terminal_value_online_eur": 0,
        "outage_events_source": str(args.outage_events.resolve()) if args.outage_events else None,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    inputs = [market_path, args.parameters]
    if args.outage_events:
        inputs.append(args.outage_events)
    manifest = []
    for path in inputs:
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        manifest.append({"source_file": str(path.resolve()), "sha256": digest})
    pd.DataFrame(manifest).to_csv(output_dir / "input_manifest.csv", index=False)
    report = [
        "# Optimierungsbenchmark 2024", "",
        f"Zeitraum: {start} bis {end} (Ende exklusiv).", "",
        "Exakte dynamische Optimierung des dokumentierten zeitdiskreten Problems.",
        "Beobachtete Marktpreise werden als über den gesamten Horizont bekannt und exogen behandelt.",
        "Die Parameter sind vorläufige Annahmen; es wurde nichts an Erzeugungsdaten kalibriert.",
        ("Startkosten: Kosten der vorgegebenen Volllaststunde(n), bewertet zu den Preisen der Startstunde."
         if args.startup_cost is None else f"Startkosten explizit überschrieben: {args.startup_cost:g} EUR/MW pro Start."),
        "Ohne beobachtete Erzeugung werden keine empirischen Fehlermaße berechnet.", "",
        "Anfangszustand laut Konfiguration; Restwert am Horizontende für beide Zustände null.",
        "Die Zahl der Starts zählt einschließlich eines Starts in der ersten Stunde, falls initial OFF.",
        "Es wird keine künstliche Abschaltung nach der letzten Stunde gezählt.", "",
        ("Verfügbarkeit: gemeldete Ausfallintervalle; ohne Meldung wird Nennleistung angenommen. "
         "Teilintervalle und überlappende Meldungen werden mit der kleinsten verfügbaren Leistung je Stunde abgebildet. "
         "Abweichungen zwischen gemeldeter und konfigurierter Nennleistung werden in der Ergebnistabelle ausgewiesen."
         if events is not None else "Verfügbarkeit: Nennleistung in allen Stunden angenommen; keine Ausfallkorrektur."),
        "Redispatch ist kein technischer OFF-Zwang. Redispatchdaten gehören in die spätere Bewertungsmaske.", "",
        "Modellierter operativer Deckungsbeitrag je MW installierter Leistung über den gesamten Zeitraum.", "",
        "| Anlage | Variante | Starts | Online-Stunden | Erzeugung MWh | Deckungsbeitrag EUR/MW |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in summaries:
        report.append(f"| {row['unit_name']} | {row['variant']} | {row['starts']} | {row['online_hours']:.0f} | {row['generation_mwh']:.1f} | {row['objective_eur_per_mw_capacity']:.1f} |")
    report += ["", "Diese Modellgrößen sind keine Aussagen über die tatsächliche Erzeugung oder tatsächliche Anlagengewinne.", ""]
    (output_dir / "report.md").write_text("\n".join(report), encoding="utf-8")
    print(summary[["unit_name", "variant", "starts", "online_hours", "objective_eur_per_mw_capacity"]].to_string(index=False))
    print(f"Results: {output_dir}")
    print("Ex-post model benchmark only; no historical generation validation.")


if __name__ == "__main__":
    main()
