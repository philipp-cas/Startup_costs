# Ergebnisübersicht 2024 – Schwelle 10 MW

**Ohne / Mit = ohne / mit Startkosten. Alle Angaben verwenden dieselbe bereinigte Hauptstichprobe.**

| Anlage | Stunden | An / Aus: Realität [h] | An / Aus: Ohne Startkosten [h] | An / Aus: Mit Startkosten [h] | Starts: Realität | Starts: Ohne | Starts: Mit | MAE: Ohne [MW] | MAE: Mit [MW] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Irsching 4 | 5987 | 2008 / 3979 | 2361 / 3626 | 2963 / 3024 | 142 | 344 | 100 | 113,6 | 120,7 |
| Irsching 5 | 4398 | 987 / 3411 | 1588 / 2810 | 2005 / 2393 | 81 | 235 | 54 | 195,0 | 221,9 |
| Herdecke 6 | 6629 | 1356 / 5273 | 2736 / 3893 | 3471 / 3158 | 126 | 389 | 126 | 116,7 | 139,0 |
| Hamm-Uentrop Block 10 | 1186 | 347 / 839 | 598 / 588 | 787 / 399 | 19 | 68 | 17 | 125,4 | 158,6 |
| Hamm-Uentrop Block 20 | 5325 | 998 / 4327 | 2357 / 2968 | 2953 / 2372 | 72 | 314 | 103 | 131,1 | 155,3 |
| Knapsack 1 | 3267 | 619 / 2648 | 1350 / 1917 | 1664 / 1603 | 66 | 180 | 61 | 231,0 | 264,5 |
| Knapsack 2 | 5676 | 1588 / 4088 | 2423 / 3253 | 3093 / 2583 | 148 | 345 | 121 | 108,6 | 129,9 |

## Ergänzende Vergleichskennzahlen

| Anlage | MAE ohne [% Kapazität] | MAE mit [% Kapazität] | Status korrekt ohne [%] | Status korrekt mit [%] |
| --- | --- | --- | --- | --- |
| Irsching 4 | 19,7 | 20,9 | 80,9 | 78,3 |
| Irsching 5 | 23,0 | 26,2 | 79,6 | 75,0 |
| Herdecke 6 | 27,5 | 32,8 | 74,1 | 66,2 |
| Hamm-Uentrop Block 10 | 29,5 | 37,3 | 71,9 | 62,4 |
| Hamm-Uentrop Block 20 | 30,9 | 36,5 | 70,9 | 62,3 |
| Knapsack 1 | 29,5 | 33,7 | 72,2 | 65,5 |
| Knapsack 2 | 25,5 | 30,5 | 76,1 | 69,3 |

## Definitionen

- Vergleich der gespeicherten Jahresergebnisse 2024 mit einheitlicher Schwelle: an bei Erzeugung >= 10 MW, aus bei < 10 MW. Keine Hysterese.

- Dieselbe gespeicherte Hauptmaske gilt für Realität und beide Modelle. Die Maske wird für die neue Schwelle nicht neu berechnet; ihre bisherigen Ausschlüsse betroffener Betriebsphasen bleiben bestehen.

- Ausgeschlossen bleiben Unavailability, Redispatch, betroffene beobachtete Onlinephasen, unbekannte Ereignisflags/Zustände, fehlende Erzeugung und die ersten/letzten 24 Jahresstunden gemäß Hauptmaske.

- An- und Aus-Stunden sowie Starts beziehen sich ausschließlich auf die Bewertungsstichprobe, nicht auf das ungefilterte Jahr. An + Aus = bewertete Stunden.

- Ein Start ist hier der Übergang von < 10 MW auf >= 10 MW zwischen zwei direkt benachbarten, bewertbaren Stunden. Lücken werden nicht überbrückt. Lastwechsel um 10 MW können als Start zählen; dies ist eine aus Erzeugung abgeleitete Startdefinition.

- Die Modellzustände stimmen in der Stichprobe mit der 10-MW-Klassifikation überein. Die bisherigen Ergebnisse nutzten für beobachtete Zustände eine 2-MW-Einschaltschwelle mit Hysterese; reale An-Stunden und Starts können sich daher ändern.

- MAE = mittlerer absoluter Fehler der unveränderten Erzeugung in MW. Werte unter 10 MW werden für den MAE nicht auf null gesetzt. Die neue Schwelle ändert den MAE nicht.

- MAE in Prozent der installierten Kapazität = MAE / Kapazität * 100 (kein MAPE). Bias > 0 bedeutet zu hohe modellierte Erzeugung.

- Status korrekt misst den Anteil übereinstimmender An-/Aus-Zustände. Starts in gleicher Stunde zählt zeitlich exakt übereinstimmende Starts, nicht nur ähnliche Startzahlen.

- Quellen: results/fixed_parameters_2024/dispatch_2024.csv, metrics.csv und parameters_used.csv. Es wurde keine Optimierung neu gerechnet und kein Parameter angepasst.

[Excel mit Übersicht und Details](results/overview_2024/ergebnisuebersicht_2024_10mw.xlsx) · [CSV](results/overview_2024/overview_10mw.csv)

Erneut erstellen: `python -B paper/block_case_study/create_results_overview_2024.py`.
