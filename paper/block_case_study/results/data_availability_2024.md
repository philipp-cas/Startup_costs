# Datenstand der Blockfallstudie 2024

Quelle: `C:\Users\Philipp.Castro\OneDrive - Universitaet Duisburg-Essen\Dokumente\Git\Efemod-Paper`

Zeitraster: 2024-01-01 00:00 bis 2024-12-31 23:00 UTC, 8.784 Stunden.
Naive Zeitstempel werden entsprechend dem Efemod-Quellcode als UTC gelesen.

## Übernommen

- Marktpreise einschließlich Gas- und CO2-Kosten aus `database/all_prices.parquet`.
- Legacy-Redispatchwerte für 7 Anlagen aus derselben Datei; beide Vorzeichen markieren Eingriffe.
- Effektive Kapazität, nominale Kapazitätsmetadaten, Mindestlast, Wirkungsgrade und Mindestlauf-/Stillstandszeiten als Referenz.
- Empfehlungen zur Auswahl der Erzeugungszeitreihen in der Datenbank.

## Blockerzeugung

Die neue Datei `german_blocks_generation_capacity_redispatch_unavailability_2023_2024.csv` liefert Erzeugung und Ereigniskennzeichen für alle konfigurierten Anlagen. Der Import verwendet ausschließlich 2024 und erhält fehlende Werte. Die empirische Auswertung verwendet die neuen Redispatchkennzeichen; die Legacy-Reihe bleibt eine Referenz. Details stehen in `observation_audit_2024.csv` und nach Ausführung im Bericht `fixed_parameters_2024/report.md`.
Die Unit-ID-Spalten in `all_prices.parquet` sind Redispatchwerte. `eic_blocks_hourly.parquet` enthält geschätzte Kapazitäten. Keine dieser Dateien ersetzt die Erzeugung.
Dieser Import berechnet selbst keine historische Modellgüte.

## Hinweise für die spätere Auswertung

- Die Legacy-Redispatchwerte fehlen am 31.12.2024 von 01:00 bis 23:00 UTC; Knapsack 1 fehlt dort vollständig. Diese Werte bleiben unbekannt. Die neue Block-CSV liefert separate Kennzeichen für alle sieben Anlagen.
- Der ältere Efemod-Export aggregiert Redispatch mit einem vorzeichenbehafteten Stundenmaximum und überschreibt überlappende Meldungen. Negative Teilstundenereignisse können dadurch verloren gehen. Ein Nullwert beweist deshalb noch nicht zuverlässig die Abwesenheit eines Eingriffs; Rohereignisse sind für die abschließende Prüfung vorzuziehen.
- Die Efemod-Referenzschätzungen verwenden teilweise 2019–2024 oder 2023–2024. Sie dürfen nicht ungeprüft als unabhängige Parameter für einen Test innerhalb 2024 verwendet werden.
- Effektive Kapazität ist eine aus Erzeugung geschätzte Größe. Nominale Kapazitätsmetadaten und ihre zeitliche Gültigkeit müssen davon getrennt geprüft werden.
- Die kombinierten thermischen Gaskosten enthalten bereits Gaspreis / 0,91 und EUA-Preis * 0,201. Diese Umrechnungen dürfen nicht erneut angewendet werden.
- Der Import füllt keine Lücken. Bereits im Efemod-Preisexport vorgenommene Forward-/Backward-Fills werden dadurch nicht rückgängig gemacht.

## Abdeckung

| Reihe / Anlage | Vorhandene Stunden | Fehlende Stunden |
|---|---:|---:|
| da_price_eur_per_mwh | 8784 | 0 |
| co2_eur_per_tonne | 8784 | 0 |
| gas_ttf_source_price | 8784 | 0 |
| gas_the_source_price | 8784 | 0 |
| gas_ttf_including_co2_eur_per_mwh_th | 8784 | 0 |
| gas_the_including_co2_eur_per_mwh_th | 8784 | 0 |
| redispatch Irsching 4 | 8761 | 23 |
| actual_generation Irsching 4 | 8760 | 24 |
| redispatch Irsching 5 | 8761 | 23 |
| actual_generation Irsching 5 | 8760 | 24 |
| redispatch Herdecke 6 | 8761 | 23 |
| actual_generation Herdecke 6 | 8496 | 288 |
| redispatch Hamm-Uentrop Block 20 | 8761 | 23 |
| actual_generation Hamm-Uentrop Block 20 | 8784 | 0 |
| redispatch Knapsack 2 | 8761 | 23 |
| actual_generation Knapsack 2 | 8784 | 0 |
| redispatch Hamm-Uentrop Block 10 | 8761 | 23 |
| actual_generation Hamm-Uentrop Block 10 | 8784 | 0 |
| redispatch Knapsack 1 | 0 | 8784 |
| actual_generation Knapsack 1 | 8784 | 0 |

Quellpfade und SHA-256-Prüfsummen stehen in `data/source_manifest.csv`.
