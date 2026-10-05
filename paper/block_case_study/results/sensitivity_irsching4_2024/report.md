# Irsching 4: MSO- und Startkostensensitivität 2024

**Realität auf denselben 5.987 Bewertungsstunden: 2.008 h an, 3.979 h aus, 142 Starts (10-MW-Schwelle).**

| MSO [%] | Startkosten [Volllast-h] | An [h] | Aus [h] | Starts | MAE [MW] | Bias [MW] | Fälschlich an [h] | Status korrekt [%] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 30 | 0 | 2361 | 3626 | 344 | 113,6 | 70,7 | 749 | 80,9 |
| 30 | 1 | 2963 | 3024 | 100 | 120,7 | 102,9 | 1126 | 78,3 |
| 30 | 2 | 3189 | 2798 | 45 | 130,7 | 104,0 | 1374 | 73,8 |
| 30 | 3 | 3328 | 2659 | 31 | 137,9 | 106,9 | 1533 | 70,8 |
| 40 | 0 | 2361 | 3626 | 344 | 113,6 | 70,7 | 749 | 80,9 |
| 40 | 1 | 2845 | 3142 | 108 | 125,2 | 109,1 | 1022 | 79,8 |
| 40 | 2 | 2964 | 3023 | 54 | 135,7 | 108,2 | 1189 | 76,2 |
| 40 | 3 | 3025 | 2962 | 35 | 145,2 | 107,7 | 1303 | 73,5 |
| 50 | 0 | 2361 | 3626 | 344 | 113,6 | 70,7 | 749 | 80,9 |
| 50 | 1 | 2785 | 3202 | 113 | 128,4 | 110,8 | 980 | 80,2 |
| 50 | 2 | 2775 | 3212 | 66 | 137,2 | 105,2 | 1046 | 77,9 |
| 50 | 3 | 2772 | 3215 | 44 | 148,7 | 101,5 | 1124 | 75,2 |

Unter den neun Szenarien mit Startkosten hat MSO 30 % / 1 Volllaststunden den kleinsten MAE (120.7 MW). Der bisherige Referenzfall 30 % / 1 h erreicht 120.7 MW. Dies ist eine Beschreibung dieses Rasters, keine Empfehlung, die tatsächlichen Parameter anhand desselben Jahres zu schätzen.

## Interpretation dieses Rasters

- Eine höhere MSO reduziert bei jeweils gleichen Startkosten die modellierten An-Stunden und die fälschlichen An-Stunden. Trotzdem steigt der Erzeugungs-MAE: Weniger falsche Betriebsstunden bedeuten bei höherer Mindestleistung nicht automatisch weniger Erzeugungsfehler. Auch die affine Kostenkurve ändert sich gemäß den konstanten Wirkungsgradvorgaben.

- Höhere Startkosten senken bei jeder MSO die Startzahl, erhöhen aber den MAE. Bei 30 und 40 % MSO steigen die An-Stunden; bei 50 % bleiben sie etwa konstant bzw. sinken leicht. Die fälschlichen An-Stunden steigen bei allen drei MSO.

- Der Vergleich ohne Startkosten ergibt auf der unveränderten Hauptstichprobe für alle drei MSO dieselben Kennzahlen. Das bedeutet nicht, dass die gesamte Fahrweise einschließlich nicht bewerteter Stunden identisch sein muss.

- Die getesteten Erhöhungen lösen die Überproduktion daher nicht. Bei 1 h Startkosten nähert eine höhere MSO die Startzahl zwar den beobachteten 142 an; Startanzahl, Startzeitpunkte, Betriebsdauer und Erzeugungsfehler müssen gemeinsam beurteilt werden.

![Sensitivitätsübersicht](sensitivity_grid.png)

## Annahmen und Prüfung

- Irsching 4, 576 MW, vollständiger Optimierungshorizont 2024 (8.784 UTC-Stunden); dieselben 5.987 primären Bewertungsstunden in allen Szenarien.

- Realität in der Stichprobe: 2.008 An-Stunden, 3.979 Aus-Stunden, 142 Starts. An ab 10 MW; keine Hysterese. Start nur bei zwei benachbarten bewertbaren Stunden.

- MSO 30/40/50 % entspricht 172,8/230,4/288,0 MW. Alle neun Kombinationen mit 1/2/3 Volllaststunden Startkosten; zusätzlich drei Vergleiche ohne Startkosten.

- Wirkungsgrad bei Volllast 60 %, bei der jeweiligen Mindestlast 50 %. Die affine Kostenkurve (c und B) wird für jede MSO neu aus diesen Punkten berechnet. Dies ist eine Sensitivität des MSO-Parameters bei konstanten Wirkungsgradvorgaben, keine isolierte Änderung nur der Leistungsuntergrenze bei unveränderter Kostenkurve.

- Startkosten sind 0/1/2/3 mal die Kosten einer Volllaststunde zu Gas-/CO2-Preisen der jeweiligen Startstunde, einschließlich 2 EUR/MWh variabler Betriebskosten. Die Volllastkosten sind für alle MSO gleich.

- Day-Ahead-Preise, thermische Preise, verfügbare Kapazität und Bewertungsmaske stammen unverändert aus dem gespeicherten Referenzlauf. Ausfall- und Redispatchfilter einschließlich betroffener Betriebsphasen bleiben identisch.

- Bei verfügbarer Leistung unter der jeweiligen Mindestlast ist ON unzulässig. Alle Stunden einschließlich nicht bewerteter Ausfälle bleiben Teil der durchgehenden Optimierung.

- Anfangsstatus OFF, Endwerte null, vollständige Voraussicht. Der MAE verwendet unveränderte MW-Werte; keine Nullsetzung unterhalb der 10-MW-Schwelle.

- MAE/Bias/Status/Startzahlen beziehen sich auf die Bewertungsstichprobe. Finanzielle Ergebnisse in EUR je MW installierter Leistung; volle Jahresgewinne und Gewinne in bewerteten Stunden sind getrennt beschriftet. Sie sind modellierte Betriebsgewinne, keine beobachteten Unternehmensgewinne.

- Nachträgliche Sensitivitätsanalyse auf bereits betrachteten Daten. Ein geringerer Fehler in diesem Raster ist keine unabhängige Validierung oder Schätzung der tatsächlichen Anlagenparameter.

- Prüfungen: Referenzläufe 30 % / 0 und 1 h reproduziert (Fahrweise, Starts, Gewinn); Kapazitäts- und Mindestlastgrenzen, Kostenstützpunkte, konstante Stichprobe und fallender optimaler Gewinn bei höheren Startkostensätzen geprüft.

[Excel](sensitivitaet_irsching4_2024.xlsx) · [Kennzahlen CSV](metrics.csv) · [Abbildung PDF](sensitivity_grid.pdf)

Erneut ausführen: `python -B paper/block_case_study/sensitivity_irsching4_2024.py`.
