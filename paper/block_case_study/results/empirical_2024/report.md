# Empirische Blockfallstudie 2024 – erster bedingter Vergleich

Alle sieben Anlagen der gelieferten CSV werden einbezogen. Ausschließlich Beobachtungen vom 01.01. bis 31.12.2024 werden importiert und bewertet (UTC, 8.784 Stunden je Anlage).

**Status:** Die Datenanbindung und der Modellvergleich sind ausführbar. Die Startkostenkalibrierung ist vorläufig und bedingt auf die bisherigen technischen Parameter. Sie identifiziert noch keine kausalen oder unabhängig validierten technischen Startkosten.

## Datenprüfung

| Anlage | Fehlende Erzeugung h | Nennleistung MW | Maximum MW | Über Nennleistung h | Redispatch h | Unverfügbarkeit h |
|---|---:|---:|---:|---:|---:|---:|
| Irsching 4 | 24 | 576 | 590.30 | 697 | 685 | 1358 |
| Irsching 5 | 24 | 846 | 839.65 | 0 | 1332 | 2101 |
| Herdecke 6 | 288 | 424 | 421.90 | 0 | 675 | 723 |
| Hamm-Uentrop Block 20 | 0 | 425 | 468.32 | 839 | 1222 | 1808 |
| Knapsack 2 | 0 | 426 | 433.90 | 345 | 725 | 2005 |
| Hamm-Uentrop Block 10 | 0 | 425 | 464.85 | 469 | 516 | 6611 |
| Knapsack 1 | 0 | 784 | 883.10 | 584 | 705 | 4330 |

Die vollständigen Prüfzahlen stehen in `data_audit.csv`. Die Erzeugung wird weder auf Nennleistung begrenzt noch bei fehlenden Werten mit null aufgefüllt. Überhöhte Erzeugung bleibt im primären Fehlermaß enthalten und wird separat ausgewiesen. Eine automatische Kapazitätsanpassung an das Maximum des ganzen Jahres findet nicht statt.

`capacity_mw` enthält in dieser Datei konstante Nennleistungen je Anlage. Ein binäres `unavailability` gibt keine verfügbare MW-Zahl an und erzwingt deshalb kein OFF. Der Hauptlauf verwendet die separat vorhandenen normalisierten Ausfallintervalle als vorläufige MW-Grenzen. Bei Überlappung gilt die kleinste gemeldete verfügbare Leistung; ohne Meldung wird Nennleistung angenommen. Teilstundenereignisse begrenzen konservativ die ganze Stunde. Quellenabdeckung, Melderevisionen und Brutto-/Netto-Abgrenzung bleiben zu klären. Der gewählte Modus steht in `run_config.json`.

Die neue CSV liefert die Redispatchkennzeichen. Unverfügbarkeit aus der CSV **oder** eine Leistungsreduktion in den Ausfallintervallen führt zum Ausschluss aus der Bewertung. Ganze beobachtete Onlineepisoden mit solchen Eingriffen, Redispatch oder unbekannten Ereignisflags werden ebenfalls ausgeschlossen. Fehlende Erzeugung unterbricht beobachtete Episoden. `sample_masks_2024.csv` macht die Auswahl stundenweise nachvollziehbar. Die Stichprobe beschreibt damit ausgewählte Stunden ohne bekannte Eingriffe, nicht den gesamten Jahresbetrieb.

## Kalibrierung und zeitlich getrennter Vergleich

Januar–Juni dient allein zur Auswahl von S aus 0, 20, …, 400 EUR/MW Nennleistung pro Start nach kleinstem MAE der Erzeugung. Bei gleichen Fehlern wird das kleinere S gewählt. Juli–Dezember wird anschließend mit diesem S bewertet. Preise, Einsatzfolgen und Masken des Testhalbjahres gehen nicht in diese Auswahl ein. Die beiden Optimierungshorizonte werden getrennt gelöst. Der Test startet mit dem beobachteten Zustand am Ende Juni, bei unbekanntem Zustand mit dem konfigurierten Ersatzwert. Restwerte sind null. Die ersten und letzten 24 Stunden jedes Halbjahres bleiben im Optimierungshorizont, aber außerhalb der Bewertung. Dies begrenzt Randprobleme, beseitigt sie nicht nachweislich vollständig.

Verglichen werden S=0, der vorab konfigurierte Referenzwert S=80 und das ausschließlich im ersten Halbjahr ausgewählte S. Alle sonstigen Annahmen und die Bewertungsstunden bleiben gleich. Die folgende Tabelle vergleicht S=0 mit dem ausgewählten S im zweiten Halbjahr. Positive MAE-Verbesserung bedeutet geringeren Erzeugungsfehler.

| Anlage | Training h | Test h | Gewähltes S EUR/MW | MAE S=0 MW | MAE S=80 MW | MAE gewähltes S MW | MAE-Verbesserung % | F1 S=0 / gewählt |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Irsching 4 | 3337 | 2640 | 0 | 110.09 | 124.08 | 110.09 | 0.0 | 0.782 / 0.782 |
| Irsching 5 | 2693 | 1705 | 100 | 139.44 | 144.97 | 146.00 | -4.7 | 0.698 / 0.705 |
| Herdecke 6 | 3883 | 2698 | 0 | 133.00 | 165.73 | 133.00 | 0.0 | 0.522 / 0.522 |
| Hamm-Uentrop Block 20 | 2482 | 2808 | 0 | 138.20 | 173.40 | 138.20 | 0.0 | 0.555 / 0.555 |
| Knapsack 2 | 2322 | 3306 | 400 | 110.41 | 136.77 | 133.93 | -21.3 | 0.690 / 0.628 |
| Hamm-Uentrop Block 10 | 0 | 1186 | — | 127.57 | 159.87 | — | — | 0.648 / — |
| Knapsack 1 | 1069 | 2159 | 160 | 175.47 | 201.68 | 178.53 | -1.7 | 0.616 / 0.590 |

**Befund für das primäre Fehlermaß:** Von 6 Anlagen mit einem ausgewählten S verbessert sich der Test-MAE bei 0, bleibt bei 3 gleich und verschlechtert sich bei 3. Das betrifft den Erzeugungs-MAE unter den verwendeten Annahmen; andere Kennzahlen können anders reagieren. Aus diesem Vergleich allein lässt sich nicht ableiten, ob eine Anlage reale Startkosten hat.

Kalibrierungsgrenzen und Stichprobenhinweise je Anlage:

- Irsching 4: S=0 ausgewählt; kein positiver Startkostenparameter nach diesem Kriterium; 73 beobachtete Starts mit gültigen Nachbarstunden im Training. Gridwerte innerhalb von 1 % des minimalen Trainings-MAE: 0–0 EUR/MW.
- Irsching 5: inneres Gridoptimum; mehrere nahezu gleich gute Gridwerte; 44 beobachtete Starts mit gültigen Nachbarstunden im Training. Gridwerte innerhalb von 1 % des minimalen Trainings-MAE: 100–120 EUR/MW.
- Herdecke 6: S=0 ausgewählt; kein positiver Startkostenparameter nach diesem Kriterium; 79 beobachtete Starts mit gültigen Nachbarstunden im Training. Gridwerte innerhalb von 1 % des minimalen Trainings-MAE: 0–0 EUR/MW.
- Hamm-Uentrop Block 20: S=0 ausgewählt; kein positiver Startkostenparameter nach diesem Kriterium; 31 beobachtete Starts mit gültigen Nachbarstunden im Training. Gridwerte innerhalb von 1 % des minimalen Trainings-MAE: 0–0 EUR/MW.
- Knapsack 2: Optimum am oberen Gridrand; keine abgeschlossene Parameterbestimmung; 59 beobachtete Starts mit gültigen Nachbarstunden im Training. Gridwerte innerhalb von 1 % des minimalen Trainings-MAE: 400–400 EUR/MW.
- Hamm-Uentrop Block 10: Keine gültigen Trainingsstunden; S nicht kalibrierbar. Der feste Vergleich S=0/S=80 bleibt enthalten.
- Knapsack 1: inneres Gridoptimum; mehrere nahezu gleich gute Gridwerte; 15 beobachtete Starts mit gültigen Nachbarstunden im Training. Gridwerte innerhalb von 1 % des minimalen Trainings-MAE: 160–180 EUR/MW.

Der Bereich innerhalb von 1 % ist eine deskriptive Sensitivität des untersuchten Grids, kein Konfidenzintervall. Ein Randoptimum oder ein breiter Bereich spricht gegen eine präzise Parameterbestimmung. Ein Optimum bei S=0 ist als mögliches Ergebnis zugelassen.

Diagramme lassen sich mit `plot_case_study_2024.py` aus diesen Ergebnissen erzeugen: [Testvergleich](test_comparison.png) und [Kalibrierungskurven](calibration_profiles.png), jeweils zusätzlich als PDF.

`metrics.csv` enthält zusätzlich MAE, RMSE, Bias, Onlineklassifikation, Starts, Abschaltungen und vollständig beobachtete Laufzeiten. Starts zählen nur bei zwei direkt benachbarten gültigen Stunden; über Maskenlücken wird kein Start konstruiert. Als Diagnostik werden der stundenweise Ausschluss ohne Ausschluss ganzer Onlineepisoden und eine Bewertung ohne Stunden oberhalb der Nennleistung ausgewiesen. Diese Diagnostiken verändern weder Parameterwahl noch primäres Ergebnis. `dispatch_2024.csv` enthält Beobachtungen und alle drei Modellvarianten.

## Interpretation, Endogenität und offene Punkte

1. Der Vergleich zeigt den zusätzlichen Erklärungsbeitrag eines Startkostenparameters bei festen übrigen Modellannahmen. Rampen, Mindestlauf- und Mindeststillstandszeiten, Wärmeverpflichtungen und unterschiedliche Warm-/Kaltstarts fehlen. S kann deren Wirkung teilweise aufnehmen.
2. Strompreise werden als gegeben behandelt, obwohl Strompreise und Erzeugung im Markt gemeinsam entstehen können. Das ist eine Preisnehmerannahme, keine Lösung des Endogenitätsproblems. Redispatch- und Ausfallausschlüsse beseitigen diese Gleichzeitigkeit nicht und können selbst eine selektive Stichprobe erzeugen. Hier werden weder Instrumentvariablen noch kausale Effekte geschätzt.
3. Beide Halbjahre werden mit vollständiger Kenntnis ihrer realisierten Preise und Ausfälle optimiert. Der Vergleich ist ex post und kein Prognosetest mit historisch verfügbaren Informationen.
4. Die technischen Parameter der ursprünglichen fünf Anlagen stammen aus der alten v2. Für Hamm-Uentrop 10 und Knapsack 1 werden die vorhandenen Efemod-Schätzungen für 2023–2024 verwendet. Damit sind die technischen Eingaben nicht durchweg unabhängig vom Testjahr. Die Rohbeobachtungen der Fallstudie bleiben ausschließlich 2024; die frühere Schätzperiode der Parameter wird ausdrücklich offengelegt. Ein sauberer unabhängiger Test erfordert technische Quellen oder eine erneute Schätzung sämtlicher datenabhängiger Parameter nur im Training.
5. Die Abweichungen zwischen Nennleistung, beobachteter Leistung und Ausfallmeldungen müssen vor einer finalen Parameterschätzung geklärt werden. Die zusätzliche Anlagenzahl ersetzt keine ausreichende Zahl unbeeinflusster Onlineepisoden je Anlage.

**Nächster fachlicher Schritt:** Kapazitäts-/Erzeugungsabgrenzung und technische Parameter bereinigen, dann den unveränderten Vergleich erneut ausführen. Die vorliegenden Zahlen eignen sich als Diagnose des Ansatzes, noch nicht als finale Parameterschätzungen für das Paper.

Quellprüfsummen und Softwaredateien: `input_manifest.csv`; vollständige Einstellungen: `run_config.json`; alle getesteten S: `calibration_grid.csv`; ausgewählte Werte: `selected_parameters.csv`.
