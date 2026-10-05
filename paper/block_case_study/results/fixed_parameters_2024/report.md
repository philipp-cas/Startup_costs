# Jahresvergleich 2024 mit fest vorgegebenen Parametern

Alle sieben Anlagen werden für den vollständigen Zeitraum 01.01.2024 00:00 bis 31.12.2024 23:00 UTC optimiert: 8.784 zusammenhängende Stunden je Anlage. Es gibt keine Kalibrierung, kein Suchraster und keine Aufteilung in Training und Test.

**Zwei Modelle:** dieselben Preise, Kostenkurven, technischen Leistungsgrenzen und Bewertungsstunden; nur die Startkosten unterscheiden sich. Modell 1 hat keine Startkosten. Modell 2 zahlt bei jedem OFF→ON-Wechsel die Kosten einer fest vorgegebenen Zahl von Volllaststunden.

## Vorgaben und Kostenabbildung

Einheitlicher Volllastwirkungsgrad: **60 %**. Mindestleistung: **30 %** der installierten Leistung. Wirkungsgrad bei Mindestleistung: **50 %**. Variable Betriebs- und Wartungskosten bleiben bei **2 EUR/MWh**. Startkosten entsprechen **1 Volllaststunde(n)**.

| Anlage | Installierte Leistung K (MW) | Mindestleistung (MW) |
|---|---:|---:|
| Irsching 4 | 576 | 172.80 |
| Irsching 5 | 846 | 253.80 |
| Herdecke 6 | 424 | 127.20 |
| Hamm-Uentrop Block 10 | 425 | 127.50 |
| Hamm-Uentrop Block 20 | 425 | 127.50 |
| Knapsack 1 | 784 | 235.20 |
| Knapsack 2 | 426 | 127.80 |

Die installierten Leistungen stammen aus den vorhandenen Kapazitätsangaben für 2024. Die früheren individuellen Wirkungsgrad- und Mindestlastschätzungen gehen in diesen Lauf nicht ein.

Mit f_t als thermischen Gas-/CO₂-Kosten (EUR/MWh_th), v als variablen Betriebskosten (EUR/MWh_el), eta_full und eta_min als Wirkungsgraden gilt:

```text
C_full,t = K * (f_t / eta_full + v)                 [EUR/h]
C_min,t  = P_min * (f_t / eta_min + v)              [EUR/h]
c_t      = (C_full,t - C_min,t) / (K - P_min)       [EUR/MWh]
B_t      = C_min,t - c_t * P_min                    [EUR/h]
S_t      = C_full,t * startup_full_load_hours       [EUR/Start]
```

Die affine Betriebskostenkurve c_t q_t + B_t x_t trifft die beiden vorgegebenen Kostenpunkte exakt. Startkosten sind ein **zusätzlicher einmaliger Betrag** beim Start; sie ersetzen nicht die Betriebskosten der ersten Produktionsstunde. Die Startkostenregel ist vorgegeben, ihr Eurobetrag hängt von den Gas-/CO₂-Kosten der jeweiligen Startstunde ab. Es wird weder ein Jahresmittelpreis noch ein an Erzeugung angepasster Startkostenwert verwendet. Eine vorübergehende Leistungsreduktion oder ein kürzerer Modellzeitschritt reduziert den Betrag dieser vorgegebenen Volllaststunde nicht.

Stündliche Kosteninputreihe: `gas_ttf_including_co2_eur_per_mwh_th` aus dem lokalen Marktpreisexport. CO₂ ist darin bereits enthalten und wird nicht nochmals aufgeschlagen. Die Kostenkurven und Startbeträge jeder Stunde stehen in `cost_inputs_2024.csv`.

Alle finanziellen Vergleiche beziehen sich auf **ein MW installierte Leistung**: Gewinn/K bzw. S_t/K. Der Nenner bleibt auch bei Teilverfügbarkeit K. EUR/MW über ein Zeitfenster ist nicht EUR/MWh erzeugter Energie. Absolute Eurobeträge bleiben zur Nachrechnung in den CSV-Dateien erhalten.

| Anlage | Startkosten min. EUR/MW/Start | Jahresmittel EUR/MW/Start | Max. EUR/MW/Start |
|---|---:|---:|---:|
| Irsching 4 | 61.68 | 86.95 | 114.36 |
| Irsching 5 | 61.68 | 86.95 | 114.36 |
| Herdecke 6 | 61.68 | 86.95 | 114.36 |
| Hamm-Uentrop Block 10 | 61.68 | 86.95 | 114.36 |
| Hamm-Uentrop Block 20 | 61.68 | 86.95 | 114.36 |
| Knapsack 1 | 61.68 | 86.95 | 114.36 |
| Knapsack 2 | 61.68 | 86.95 | 114.36 |

Das Jahresmittel dient nur der Beschreibung der stündlichen Startkostenreihe und wird nicht als Modellparameter verwendet. Es ist auch kein Durchschnitt nur über tatsächliche Starts.

## Ergebnisse auf identischen Bewertungsstunden

Ein niedrigerer MAE bedeutet einen kleineren mittleren absoluten Erzeugungsfehler. Positive MAE-Verbesserung spricht hier für das Modell mit Startkosten. F1 bewertet die Übereinstimmung der Onlinezustände (höher ist besser).

| Anlage | Bewertete Stunden | MAE ohne S (MW) | MAE mit S (MW) | Verbesserung (%) | F1 ohne S | F1 mit S |
|---|---:|---:|---:|---:|---:|---:|
| Irsching 4 | 5987 | 113.58 | 120.66 | -6.2 | 0.734 | 0.741 |
| Irsching 5 | 4398 | 195.00 | 221.93 | -13.8 | 0.653 | 0.635 |
| Herdecke 6 | 6629 | 116.75 | 138.99 | -19.1 | 0.585 | 0.541 |
| Hamm-Uentrop Block 10 | 1186 | 125.39 | 158.59 | -26.5 | 0.651 | 0.610 |
| Hamm-Uentrop Block 20 | 5325 | 131.11 | 155.33 | -18.5 | 0.540 | 0.496 |
| Knapsack 1 | 3267 | 230.97 | 264.50 | -14.5 | 0.538 | 0.509 |
| Knapsack 2 | 5676 | 108.63 | 129.93 | -19.6 | 0.664 | 0.634 |

**Primärer Erzeugungsfehler:** Mit Startkosten verbessert sich der MAE bei 0 von 7 bewertbaren Anlagen, bleibt bei 0 gleich und verschlechtert sich bei 7.

| Anlage | Beobachtete Starts | Modell ohne S | Modell mit S |
|---|---:|---:|---:|
| Irsching 4 | 142 | 344 | 100 |
| Irsching 5 | 81 | 235 | 54 |
| Herdecke 6 | 126 | 389 | 126 |
| Hamm-Uentrop Block 10 | 19 | 68 | 17 |
| Hamm-Uentrop Block 20 | 73 | 314 | 103 |
| Knapsack 1 | 66 | 180 | 61 |
| Knapsack 2 | 148 | 345 | 121 |

Diese Startzahlen beziehen sich auf direkt benachbarte gültige Beobachtungsstunden, nicht auf sämtliche Starts des Jahres. Es werden keine Übergänge über Auswertungslücken konstruiert. Laufzeiten werden nur für Episoden mit beobachteten Grenzen ausgewiesen. Alle Kennzahlen einschließlich RMSE, Bias und Laufzeiten stehen in `metrics.csv`; vollständige Modelljahressummen separat in `optimization_summary.csv`.

Modellgewinne stehen dort als `operating_horizon_profit_eur_per_mw_capacity`, stündliche Beiträge in `dispatch_2024.csv` als `profit_eur_per_mw_capacity`. Das sind modellierte operative Deckungsbeiträge nach den Kosten des jeweiligen Modells, keine tatsächlichen Anlagengewinne. Ein Vergleich der Zielfunktionswerte zwischen S=0 und S>0 ist kein wirtschaftlicher Nutzenvergleich unter denselben realen Kosten.

[Diagramm des Jahresvergleichs](annual_comparison.png) (zusätzlich als PDF verfügbar). Es wird mit `plot_case_study_2024.py` aus den gespeicherten Ergebnissen erzeugt.

## Daten, Ausschlüsse und Randbedingungen

Verfügbarkeitsmodus: **Normalisierte Ausfallintervalle**. Bei Verwendung von Ausfallintervallen gilt die restriktivste verfügbare MW-Leistung je überlappender Stunde; Teilstunden betreffen konservativ die ganze Stunde. Ohne registriertes Ereignis wird Nennleistung angenommen. Ein CSV-Ausfallflag wird nicht in einen Vollausfall übersetzt. Redispatch wird nicht als zusätzlicher Fahrbefehl modelliert.

Die Hauptmaske schließt fehlende Erzeugung, unbekannte Zustände oder Ereignisflags, Redispatch und Unverfügbarkeit aus. Als Unverfügbarkeit zählt das CSV-Flag oder eine MW-Reduktion aus den Ausfallmeldungen. Ganze zusammenhängende beobachtete Onlineepisoden mit solchen Eingriffen werden ausgeschlossen. Die Maske wird **einmal über das gesamte Jahr** gebildet; Betriebsphasen werden an der Jahresmitte nicht künstlich getrennt.

Zusätzlich bleiben die ersten und letzten **24 Stunden des Jahres** außerhalb der Hauptbewertung. An der Jahresmitte gibt es keinen Randausschluss. Alle Stunden bleiben Teil des Optimierungshorizonts. Beide Modelle starten mit dem konfigurierten Zustand **OFF**, ohne Übernahme eines später beobachteten Zustands. Der Restwert beider Endzustände ist null. Es gibt keinen künstlichen Abschaltzwang nach der letzten Stunde.

| Anlage | Fehlende Erzeugung h | Erzeugung über Nennleistung h | Redispatch h | Ausfallflag h |
|---|---:|---:|---:|---:|
| Irsching 4 | 24 | 697 | 685 | 1358 |
| Irsching 5 | 24 | 0 | 1332 | 2101 |
| Herdecke 6 | 288 | 0 | 675 | 723 |
| Hamm-Uentrop Block 10 | 0 | 469 | 516 | 6611 |
| Hamm-Uentrop Block 20 | 0 | 839 | 1222 | 1808 |
| Knapsack 1 | 0 | 584 | 705 | 4330 |
| Knapsack 2 | 0 | 345 | 725 | 2005 |

Die Erzeugung bleibt unverändert, auch oberhalb der Nennleistung; fehlende Werte werden nicht zu null. `metrics.csv` enthält als ergänzende Diagnostiken nur stundenweise Ereignisausschlüsse und einen zusätzlichen Ausschluss von Erzeugung oberhalb der Nennleistung. Sie verändern die Parameter und das primäre Ergebnis nicht. `sample_masks_2024.csv` dokumentiert jede bewertete und ausgeschlossene Stunde. Überlappende Ausschlussgründe dürfen nicht einfach addiert werden.

Hamm-Uentrop 10 wird nun mit beiden Modellen bewertet, auch wenn das erste Halbjahr durchgehend Ausfallkennzeichen enthält: Für diesen Vergleich sind keine Trainingsstunden nötig.

## Aussage und Grenzen

Die gemeinsamen technischen Parameter und die Startkostenregel sind vor diesem Vergleich festgelegt und werden nicht an die Erzeugung angepasst. Die Einsatzoptimierung kennt weiterhin sämtliche realisierten Preise und Ausfälle des Modelljahres: **Ex ante festgelegte Annahmen bedeuten hier keinen Ex-ante-Prognosetest des Kraftwerkseinsatzes.** Das ist ein bedingter Ex-post-Vergleich zweier Modelle.

Die Preisnehmerannahme und die Ausschlüsse lösen die gemeinsame Bestimmung von Preis und Erzeugung nicht auf. Die Auswahl von Stunden ohne bekannte Eingriffe ist ebenfalls selektiv. Rampen, Mindestlauf-/Stillstandszeiten, Prognosefehler und unterschiedliche Warm-/Kaltstarts sind nicht enthalten. Deshalb ist die beobachtete Modellgüte kein kausaler Nachweis realer Startkosten. Kapazitätsabweichungen, mögliche Brutto-/Netto-Unterschiede und Melderevisionen bleiben Datenfragen.

Reproduzierbarkeit: `run_config.json`, `parameters_used.csv`, `cost_inputs_2024.csv`, `input_manifest.csv`. Der vorherige kalibrierte Vergleich liegt weiterhin separat unter `../empirical_2024/` und verwendet andere Parameter und Bewertungsfenster.
