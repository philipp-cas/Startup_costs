# Blockscharfe Fallstudie 2024

**Aktueller Ansatz:** zwei Modelle über das gesamte Jahr 2024 vergleichen,
mit vorgegebenen gemeinsamen technischen Parametern und ohne Kalibrierung.
Alle sieben Anlagen sind enthalten: Irsching 4 und 5, Herdecke 6,
Hamm-Uentrop 10 und 20 sowie Knapsack 1 und 2. Der Code ist unabhängig von ParFUM.

Der aktuelle Bericht steht in
[`results/fixed_parameters_2024/report.md`](results/fixed_parameters_2024/report.md),
die Modelllogik in [`optimierungslogik.md`](optimierungslogik.md).

Die [kompakte Ergebnisübersicht](ergebnisuebersicht_2024.md) verwendet eine
einheitliche **10-MW-Schwelle** für beobachtete und modellierte An-/Aus-Zustände
auf derselben gespeicherten Hauptstichprobe. Sie enthält bewertete Stunden,
An-/Aus-Stunden, Starts und Erzeugungsfehler für alle sieben Anlagen.
Eine [Excel-Datei](results/overview_2024/ergebnisuebersicht_2024_10mw.xlsx)
enthält zusätzlich die detaillierten Kennzahlen und Definitionen.
Erneut erstellen mit `python -B paper/block_case_study/create_results_overview_2024.py`.

Die [Sensitivitätsanalyse für Irsching 4](results/sensitivity_irsching4_2024/report.md)
vergleicht MSO 30/40/50 % und Startkosten von 1/2/3 Volllaststunden sowie je MSO
einen Vergleich ohne Startkosten. Sie nutzt dieselben Bewertungsstunden und die
10-MW-Schwelle. Der Wirkungsgrad beträgt an der jeweiligen Mindestlast weiterhin
50 %, bei Volllast 60 %; die affine Kostenkurve wird entsprechend neu berechnet.
Ausführen: `python -B paper/block_case_study/sensitivity_irsching4_2024.py`.

Die weiterführende Fehleranalyse und der Vorschlag für die nächste Erweiterung
stehen in [`modellanalyse_2024.md`](modellanalyse_2024.md). Finanzielle Vergleiche
werden generell in EUR je MW **installierter** Leistung dargestellt.

## Vorgaben

| Parameter | Wert für alle Anlagen |
|---|---|
| Volllastwirkungsgrad | 60 % |
| Mindestleistung / MSO | 30 % der installierten Leistung |
| Wirkungsgrad bei Mindestleistung | 50 % |
| Variable Betriebs- und Wartungskosten | 2 EUR/MWh |
| Startkosten Modell 1 | 0 |
| Startkosten Modell 2 | Kosten einer Stunde Volllast |

Die installierten Leistungen stehen in `parameters_2024.json`. Mindestleistungen
und Wirkungsgrade werden daraus mit den gemeinsamen Vorgaben abgeleitet;
die früheren individuellen Parameterschätzungen werden nicht verwendet.

Die Kosten einer Volllaststunde werden mit den Gas-/CO₂-Kosten **der jeweiligen
Startstunde** und den variablen Betriebskosten berechnet:

```text
S_t = K * (thermische Gas-/CO2-Kosten_t / 0,60 + 2 EUR/MWh) * 1 Stunde
```

Das ist ein zusätzlicher Betrag beim Start. Er ersetzt die laufenden
Betriebskosten der ersten Stunde nicht. Er wird weder mit temporärer
Verfügbarkeit noch mit der Länge eines kürzeren Modellzeitschritts reduziert.
Die Kostenregel ist vorgegeben; der Eurobetrag ist zeitabhängig.

## Ausführen

Aus dem Repository-Hauptordner:

```powershell
python -B paper/block_case_study/run_case_study_2024.py
python -B paper/block_case_study/plot_case_study_2024.py
```

Separate Diagnose mit den vorhandenen Intradaypreisen:

```powershell
python -B paper/block_case_study/analyze_model_2024.py
```

Sie schreibt nach `results/model_diagnostics_2024/`, übernimmt die gespeicherten
Parameter und Bewertungsmasken des Jahreslaufs und passt keine Parameter an.
Der Intradayvergleich ist eine nachträgliche Preissensitivität mit perfekter
Voraussicht, kein Prognosetest und kein implementiertes Handelsmodell mit zwei
Entscheidungsstufen. `id1_mean` stammt aus dem vorhandenen Efemod-Parquetexport.

Falls die lokalen Marktinputs neu importiert werden sollen:

```powershell
python -B paper/block_case_study/prepare_efemod_data.py
```

Der Import liest Marktpreise aus `../Efemod-Paper` und den gelieferten Export
`paper/german_blocks_generation_capacity_redispatch_unavailability_2023_2024.csv`.
`--source-root` wählt einen anderen Efemod-Ordner. Die Parameterreferenzen im
Import sind historische Zusatzinformationen, keine technischen Eingaben des
aktuellen Jahresvergleichs. 2023 wird nicht ausgewertet.

## Zeitraster und Bewertung

Ein zusammenhängender Horizont mit 8.784 UTC-Stunden pro Anlage, ohne
Trainings-/Testtrennung. Anfangszustand OFF, Endrestwert null. Es erfolgt kein
Zustandswechsel oder Neustart des Modells an der Jahresmitte. Beide Modelle
kennen im Optimierungslauf alle realisierten Preise und Ausfälle des Jahres.
Die vorgegebenen Parameter machen diesen Einsatzbenchmark nicht zu einer
Prognose mit dem historisch verfügbaren Informationsstand.

Die bisherigen Ausschlussregeln gelten weiter: unbekannte Beobachtungen oder
Ereignisflags, Redispatch, Unverfügbarkeit und davon betroffene beobachtete
Onlineepisoden werden nicht bewertet. Die Maske wird einmal über das Jahr
gebildet. Nur die ersten und letzten 24 Stunden des **Jahres** werden zusätzlich
ausgeschlossen. Keine Stunden werden aus dem Optimierungshorizont entfernt.
Alle Varianten verwenden dieselben Bewertungsstunden.

MW-Verfügbarkeit stammt standardmäßig aus
`data/external/entsoe_gas_outages_normalized.csv`. Ohne Ereignis gilt vorläufig
Nennleistung; bei Überlappung die kleinste verfügbare Leistung. Binäre
Ausfallflags sind kein Vollausfall. Redispatch wird nicht als Fahrbefehl
modelliert. Fehlende Erzeugung bleibt unbekannt, Erzeugung über Nennleistung
bleibt im Hauptfehlermaß enthalten. Ergänzende Diagnosemasken sind dokumentiert.

## Ergebnisdateien

Alle aktuellen Dateien liegen unter `results/fixed_parameters_2024/`:

| Datei | Inhalt |
|---|---|
| `report.md` | Parameter, Vergleich, Stichprobe und Grenzen |
| `annual_comparison.png` / `.pdf` | MAE- und Onlinevergleich der zwei Modelle |
| `comparison.csv` | Vergleich je Anlage auf der primären Maske |
| `metrics.csv` | MAE, RMSE, Bias, Onlinezustände, Starts und Laufzeiten |
| `optimization_summary.csv` | Modelljahressummen ohne empirische Ausschlussmaske |
| `parameters_used.csv` | Verwendete technische Werte je Anlage |
| `cost_inputs_2024.csv` | Stündliche Kostenkurven und vorgeschriebene Startbeträge |
| `startup_cost_statistics.csv` | Min./Mittel/Max. der stündlichen Startkostenreihe |
| `sample_masks_2024.csv` | Beobachtungen, Verfügbarkeit und Bewertungsausschlüsse |
| `dispatch_2024.csv` | Vollständige Einsatzfolgen und Kosten beider Modelle |
| `data_audit.csv` | Datenlücken, Kapazitätsabweichungen und Ereignisabgrenzung |
| `run_config.json` / `input_manifest.csv` | Einstellungen und Quellenprüfsummen |

Andere Eingaben: `--observations`, `--parameters`, `--outage-events`.
`--nominal-availability` setzt durchgehend Nennleistung im Optimierer an;
die CSV-Ereignisausschlüsse bleiben. Für einen separaten Vergleich einen
anderen `--output`-Ordner wählen. Ein erneuter Lauf im gleichen Ordner ersetzt
die Ergebnisdateien und entfernt eine gegebenenfalls vorhandene alte
`verification.json`, da sie sich auf den früheren Lauf bezieht.

## Tests und früherer Ansatz

```powershell
python -B -m unittest discover -s paper/block_case_study/tests -v
```

Die Tests prüfen auch zeitabhängige Startkosten mit vollständiger Enumeration
kurzer Einsatzfolgen sowie die korrekte Berechnung einer Volllaststunde.

Der bisherige Vergleich mit Kalibrierung im ersten und Bewertung im zweiten
Halbjahr liegt separat unter `results/empirical_2024/`. Er ist nicht der aktuelle
Ansatz. Sein Code und Parametersatz bleiben als `run_calibrated_case_2024.py`,
`plot_calibrated_case_2024.py` und `parameters_calibrated_2024.json` erhalten.
Die neue Jahresmaske und die früheren Halbjahresmasken sind nicht identisch.
`original/` enthält weiterhin das ursprüngliche v2-Skript.

Vor einer inhaltlichen Schlussfolgerung bleiben Kapazitäts-/Erzeugungsabgrenzung
und die Vollständigkeit der Ausfallmeldungen zu prüfen. Der Jahresvergleich
unter Preisnehmerverhalten identifiziert keine kausalen Startkosteneffekte.

## Gemeinsame Sensitivität für Irsching 4 (2024)

`python -B paper/block_case_study/joint_sensitivity_irsching4_2024.py` berechnet
256 Sobol-Parametersätze jeweils mit/ohne Startkosten, zwei bedingte
Vertiefungsraster und separate Varianten für MSO-Übergänge, von der Stillstandsdauer
abhängige Startkosten und 24/48/72-Stunden-Planung. Mindestlauf-/Stillstandszeiten werden
endogen mitgeführt; ungeplante Nichtverfügbarkeit erzwingt bei Bedarf Abschaltung.
Alle Vergleiche nutzen dieselben 5.987 Bewertungsstunden und die 10-MW-Schwelle.
Grafiken und kompakte Ergebnisdateien liegen unter
`results/joint_sensitivity_irsching4_2024/`; `settings.json` enthält Wertebereiche,
Zustands-/Randbedingungen und die Auswahlregel für die Vertiefung.
Ein Cache mit Quellenprüfsummen ermöglicht Wiederaufnahme. Die Auswertung ist
explorativ auf 2024, keine unabhängige Validierung oder formale Sobol-Zerlegung.

`python -B paper/block_case_study/analyze_irsching4_mae_attribution.py` zerlegt
den MAE der einfachen Variante (60/50 %, MSO 30 %, Onlinezuschlag 6 €/MW/h,
Start/Stopp über MSO) für 0/0,5/1 Volllaststunden in additive Fehlerbeiträge.
Übersicht und Zeitreihenbeispiele liegen unter `results/mae_attribution_irsching4_2024/`.
Die zeitlichen Kategorien beschreiben Überlappungen von Betriebsphasen;
Bewertungsgrenzen bleiben unzugeordnet. Es handelt sich nicht um kausale Ursachen.

`python -B paper/block_case_study/transfer_simple_variant_2024.py` überträgt die
einfache Irsching-4-Variante (60/50 %, MSO 30 %, S=0,5 Volllaststunden,
zusätzlich 6 €/MW/An-Stunde, Start/Stopp über MSO) unverändert auf die anderen
sechs Anlagen. Unter `results/simple_variant_transfer_2024/` liegen der Vergleich
mit dem ursprünglichen Modell und ein gesonderter Mit-/Ohne-Startkosten-Vergleich.
Irsching 4 wird nur zur Reproduktion mitgerechnet und aus den Sechser-Aggregaten ausgeschlossen.

`python -B paper/block_case_study/heatmaps_mso_startup_2024.py --all-units`
erstellt je Anlage zwei MAE-Heatmaps: MSO 30/40/50 % und Startkosten
0/0,5/1/2/3 Volllaststunden, mit 0 beziehungsweise 6 €/MW/An-Stunde Zuschlag.
Der Lauf nutzt vorhandene Ergebnisse im Cache. JPG-Grafiken liegen unter
`results/heatmaps_mso_startup_2024/`. `--plot-only --all-units` aktualisiert nur die
Grafiken; `--from-cache --all-units` prüft und exportiert ohne Optimierungsläufe.

`python -B paper/block_case_study/sensitivity_online_adder_2024.py` untersucht
den Onlinekostenzuschlag bei konstanten 60/50 % Wirkungsgrad, MSO 30 % und
0,5 Volllaststunden Startkosten. Vorhandene Punkte werden wiederverwendet;
auf ein grobes Raster folgen höchstens zwei Erweiterungen bis 24 €/MW/An-Stunde
und ein lokaler Zwischenpunkt je Anlage. JPG und kompakte Kennzahlen liegen unter
`results/online_adder_transfer_2024/`. Die ermittelten Minima sind nachträglich
ausgewählte, bedingte Vergleichswerte und keine identifizierten Anlagenkosten.
