"""Export the configured 2024 input subset from local Efemod artifacts.

This script does not connect to a database or execute Efemod/ParFUM models.
Generation is deliberately not inferred from redispatch or effective capacity.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from observations import load_observations


CASE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = CASE_ROOT.parents[1]
UNIT_CONFIG = json.loads((CASE_ROOT / "parameters_2024.json").read_text(encoding="utf-8"))["units"]
UNITS = {u["unit_id"]: u["name"] for u in UNIT_CONFIG}
MARKET_COLUMNS = {
    "DE_LU": "da_price_eur_per_mwh",
    "EUA_spot": "co2_eur_per_tonne",
    "gas_fD_01": "gas_ttf_source_price",
    "gas_the_fD_01": "gas_the_source_price",
    "gas_ttf_eua_cost": "gas_ttf_including_co2_eur_per_mwh_th",
    "gas_the_eua_cost": "gas_the_including_co2_eur_per_mwh_th",
}
INDEX = pd.date_range("2024-01-01", "2025-01-01", freq="h", inclusive="left", tz="UTC")


def utc_hourly(frame: pd.DataFrame) -> pd.DataFrame:
    """Treat source naive timestamps as UTC, following Efemod's source code."""
    frame = frame.copy()
    frame.index = pd.to_datetime(frame.index, utc=True)
    if frame.index.has_duplicates:
        raise ValueError("Duplicate source timestamps; resolve source selection before exporting.")
    if not frame.index.equals(frame.index.floor("h")):
        raise ValueError("Source contains timestamps off the hourly grid.")
    return frame.sort_index().reindex(INDEX).rename_axis("DateTime")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=PROJECT_ROOT.parent / "Efemod-Paper")
    args = parser.parse_args()
    source_root = args.source_root.resolve()
    data_dir = CASE_ROOT / "data"
    reference_dir = data_dir / "reference"
    results_dir = CASE_ROOT / "results"
    reference_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    coverage: list[dict] = []
    generation_source = CASE_ROOT.parent / "german_blocks_generation_capacity_redispatch_unavailability_2023_2024.csv"
    observations = None
    if generation_source.exists():
        observations, observation_audit = load_observations(generation_source, UNIT_CONFIG)
        observations.to_csv(data_dir / "observations_2024.csv")
        observation_audit.to_csv(results_dir / "observation_audit_2024.csv", index=False)

    def record(source: Path, output: Path, rows: int, meaning: str) -> None:
        with source.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        manifest.append({
            "source_file": str(source),
            "source_sha256": digest,
            "output_file": output.relative_to(CASE_ROOT).as_posix(),
            "rows": rows,
            "meaning": meaning,
        })

    if observations is not None:
        record(generation_source, data_dir / "observations_2024.csv", len(observations),
               "Supplied generation, nominal capacity and binary intervention flags; only 2024; no filling")

    price_source = source_root / "database" / "all_prices.parquet"
    price_schema = set(pq.read_schema(price_source).names)
    missing_market = set(MARKET_COLUMNS) - price_schema
    if missing_market:
        raise ValueError(f"Missing market columns: {sorted(missing_market)}")
    existing_units = [uid for uid in UNITS if uid in price_schema]
    source = utc_hourly(pd.read_parquet(price_source, columns=[*MARKET_COLUMNS, *existing_units]))
    source = source.reindex(columns=[*MARKET_COLUMNS, *UNITS])
    market = source[list(MARKET_COLUMNS)].rename(columns=MARKET_COLUMNS)
    market_path = data_dir / "market_2024.csv"
    market.to_csv(market_path)
    record(price_source, market_path, len(market), "2024 UTC market inputs, no new filling or interpolation")
    for column in market:
        values = pd.to_numeric(market[column], errors="raise")
        if not np.isfinite(values.dropna()).all():
            raise ValueError(f"Non-finite market values: {column}")
        coverage.append({
            "dataset": column, "unit_id": "", "unit_name": "",
            "expected_hours": len(INDEX), "observed_hours": int(values.notna().sum()),
            "missing_hours": int(values.isna().sum()), "nonzero_hours": pd.NA,
            "status": "complete" if values.notna().all() else "incomplete",
        })

    rd_frames = []
    for uid, name in UNITS.items():
        values = pd.to_numeric(source[uid], errors="raise")
        if not np.isfinite(values.dropna()).all():
            raise ValueError(f"Non-finite redispatch values: {uid}")
        flag = values.ne(0).astype("Int8").where(values.notna())
        rd_frames.append(pd.DataFrame({
            "DateTime": INDEX, "unit_id": uid, "unit_name": name,
            "redispatch_mw_source": values.to_numpy(),
            "redispatch_flag": flag.array,
            "source_value_present": values.notna().to_numpy(),
        }))
        coverage.append({
            "dataset": "redispatch", "unit_id": uid, "unit_name": name,
            "expected_hours": len(INDEX), "observed_hours": int(values.notna().sum()),
            "missing_hours": int(values.isna().sum()),
            "nonzero_hours": int(flag.eq(1).sum()),
            "status": "legacy_hourly_export" if uid in existing_units else "absent_in_legacy_export",
        })
        generation = observations.loc[observations.block_id.eq(uid), "generation_mw"] if observations is not None else pd.Series(dtype=float)
        observed_hours = int(generation.notna().sum())
        coverage.append({
            "dataset": "actual_generation", "unit_id": uid, "unit_name": name,
            "expected_hours": len(INDEX), "observed_hours": observed_hours,
            "missing_hours": len(INDEX) - observed_hours, "nonzero_hours": int(generation.gt(0).sum()),
            "status": "supplied_block_csv" if observations is not None else "generation_source_missing",
        })
    rd = pd.concat(rd_frames, ignore_index=True)
    rd_path = data_dir / "redispatch_2024.csv"
    rd.to_csv(rd_path, index=False)
    record(price_source, rd_path, len(rd), "Unit-ID columns are legacy redispatch MW, NOT actual generation")

    eic_source = source_root / "results/02_effective_capacity/eic_blocks_hourly.parquet"
    eic = utc_hourly(pd.read_parquet(eic_source, columns=list(UNITS)))
    eic_path = reference_dir / "effective_capacity_hourly_2024.csv"
    eic.to_csv(eic_path)
    record(eic_source, eic_path, len(eic), "Estimated effective capacity; NOT observed generation or independently measured technical availability")

    references = [
        ("results/02_effective_capacity/effective_installed_capacity_blocks.csv", "BlockID", "effective_capacity_estimates.csv"),
        ("results/03_mso/mso_results_blocks.csv", "BlockID", "minimum_load_estimates.csv"),
        ("results/05_efficiency/efficiency_results_blocks.csv", "BlockID", "efficiency_estimates.csv"),
        ("results/04_min_up_down_time/min_up_time_blocks.csv", "BlockID", "minimum_up_time_estimates.csv"),
        ("results/04_min_up_down_time/min_down_time_blocks.csv", "BlockID", "minimum_down_time_estimates.csv"),
        ("results/90_reporting/timeseries_source_diagnostics/unit_timeseries_recommendation_2019_2024.csv", "UnitID", "generation_source_recommendations.csv"),
        ("results/90_reporting/timeseries_source_diagnostics/installed_capacity_generation_units_unit_level.csv", "UnitID", "nominal_capacity_metadata.csv"),
    ]
    for relative, key, output_name in references:
        ref_source = source_root / relative
        frame = pd.read_csv(ref_source)
        subset = frame.loc[frame[key].isin(UNITS)].copy()
        missing = set(UNITS) - set(subset[key])
        if missing:
            raise ValueError(f"Units absent in {relative}: {sorted(missing)}")
        output = reference_dir / output_name
        subset.to_csv(output, index=False)
        record(ref_source, output, len(subset), "Reference only: preserve original estimation windows and provenance; not independent training/test inputs")

    inventory = pd.DataFrame([{"unit_id": uid, "unit_name": name} for uid, name in UNITS.items()])
    inventory.to_csv(data_dir / "units.csv", index=False)
    pd.DataFrame(manifest).to_csv(data_dir / "source_manifest.csv", index=False)
    audit = pd.DataFrame(coverage)
    audit.to_csv(results_dir / "data_availability_2024.csv", index=False)
    report = [
        "# Datenstand der Blockfallstudie 2024", "",
        f"Quelle: `{source_root}`", "",
        "Zeitraster: 2024-01-01 00:00 bis 2024-12-31 23:00 UTC, 8.784 Stunden.",
        "Naive Zeitstempel werden entsprechend dem Efemod-Quellcode als UTC gelesen.", "",
        "## Übernommen", "",
        "- Marktpreise einschließlich Gas- und CO2-Kosten aus `database/all_prices.parquet`.",
        f"- Legacy-Redispatchwerte für {len(UNITS)} Anlagen aus derselben Datei; beide Vorzeichen markieren Eingriffe.",
        "- Effektive Kapazität, nominale Kapazitätsmetadaten, Mindestlast, Wirkungsgrade und Mindestlauf-/Stillstandszeiten als Referenz.",
        "- Empfehlungen zur Auswahl der Erzeugungszeitreihen in der Datenbank.", "",
        "## Blockerzeugung", "",
        (f"Die neue Datei `{generation_source.name}` liefert Erzeugung und Ereigniskennzeichen für alle konfigurierten Anlagen. "
         "Der Import verwendet ausschließlich 2024 und erhält fehlende Werte. "
         "Die empirische Auswertung verwendet die neuen Redispatchkennzeichen; die Legacy-Reihe bleibt eine Referenz. "
         "Details stehen in `observation_audit_2024.csv` und nach Ausführung im Bericht `fixed_parameters_2024/report.md`."
         if observations is not None else "Die tatsächliche stündliche Erzeugung fehlt weiterhin als lokaler Export."),
        "Die Unit-ID-Spalten in `all_prices.parquet` sind Redispatchwerte. `eic_blocks_hourly.parquet` enthält geschätzte Kapazitäten. Keine dieser Dateien ersetzt die Erzeugung.",
        "Dieser Import berechnet selbst keine historische Modellgüte.", "",
        "## Hinweise für die spätere Auswertung", "",
        "- Die Legacy-Redispatchwerte fehlen am 31.12.2024 von 01:00 bis 23:00 UTC; Knapsack 1 fehlt dort vollständig. Diese Werte bleiben unbekannt. Die neue Block-CSV liefert separate Kennzeichen für alle sieben Anlagen.",
        "- Der ältere Efemod-Export aggregiert Redispatch mit einem vorzeichenbehafteten Stundenmaximum und überschreibt überlappende Meldungen. Negative Teilstundenereignisse können dadurch verloren gehen. Ein Nullwert beweist deshalb noch nicht zuverlässig die Abwesenheit eines Eingriffs; Rohereignisse sind für die abschließende Prüfung vorzuziehen.",
        "- Die Efemod-Referenzschätzungen verwenden teilweise 2019–2024 oder 2023–2024. Sie dürfen nicht ungeprüft als unabhängige Parameter für einen Test innerhalb 2024 verwendet werden.",
        "- Effektive Kapazität ist eine aus Erzeugung geschätzte Größe. Nominale Kapazitätsmetadaten und ihre zeitliche Gültigkeit müssen davon getrennt geprüft werden.",
        "- Die kombinierten thermischen Gaskosten enthalten bereits Gaspreis / 0,91 und EUA-Preis * 0,201. Diese Umrechnungen dürfen nicht erneut angewendet werden.",
        "- Der Import füllt keine Lücken. Bereits im Efemod-Preisexport vorgenommene Forward-/Backward-Fills werden dadurch nicht rückgängig gemacht.", "",
        "## Abdeckung", "",
        "| Reihe / Anlage | Vorhandene Stunden | Fehlende Stunden |",
        "|---|---:|---:|",
    ]
    for row in coverage:
        label = f"{row['dataset']} {row['unit_name']}".strip()
        report.append(f"| {label} | {row['observed_hours']} | {row['missing_hours']} |")
    report.extend(["", "Quellpfade und SHA-256-Prüfsummen stehen in `data/source_manifest.csv`.", ""])
    (results_dir / "data_availability_2024.md").write_text("\n".join(report), encoding="utf-8")
    print(f"Exportiert: {len(market):,} Marktstunden und {len(rd):,} Blockstunden Redispatch.")
    print(f"Datenbericht: {results_dir / 'data_availability_2024.md'}")
    print("Generation CSV imported." if observations is not None else "Generation source missing.")


if __name__ == "__main__":
    main()
