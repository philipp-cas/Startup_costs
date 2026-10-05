# Optimierungsbenchmark 2024

Zeitraum: 2024-01-01 00:00:00+00:00 bis 2025-01-01 00:00:00+00:00 (Ende exklusiv).

Exakte dynamische Optimierung des dokumentierten zeitdiskreten Problems.
Beobachtete Marktpreise werden als über den gesamten Horizont bekannt und exogen behandelt.
Die Parameter sind vorläufige Annahmen; es wurde nichts an Erzeugungsdaten kalibriert.
Ohne beobachtete Erzeugung werden keine empirischen Fehlermaße berechnet.

Anfangszustand laut Konfiguration; Restwert am Horizontende für beide Zustände null.
Die Zahl der Starts zählt einschließlich eines Starts in der ersten Stunde, falls initial OFF.
Es wird keine künstliche Abschaltung nach der letzten Stunde gezählt.

Verfügbarkeit: gemeldete Ausfallintervalle; ohne Meldung wird Nennleistung angenommen. Teilintervalle und überlappende Meldungen werden mit der kleinsten verfügbaren Leistung je Stunde abgebildet. Abweichungen zwischen gemeldeter und konfigurierter Nennleistung werden in der Ergebnistabelle ausgewiesen.
Redispatch ist kein technischer OFF-Zwang. Redispatchdaten gehören in die spätere Bewertungsmaske.

| Anlage | Variante | Starts | Online-Stunden | Erzeugung MWh | Gewinn EUR |
|---|---|---:|---:|---:|---:|
| Irsching 4 | without_startup | 429 | 3389 | 1950852.0 | 55390774.8 |
| Irsching 4 | with_startup | 151 | 3893 | 2216529.8 | 44483269.8 |
| Irsching 5 | without_startup | 403 | 2384 | 2007804.8 | 58894820.4 |
| Irsching 5 | with_startup | 103 | 3110 | 2184118.5 | 45093144.5 |
| Herdecke 6 | without_startup | 470 | 3651 | 1548024.0 | 43800718.7 |
| Herdecke 6 | with_startup | 164 | 4299 | 1756479.7 | 35038795.0 |
| Hamm-Uentrop Block 20 | without_startup | 412 | 3227 | 1371475.0 | 40123432.1 |
| Hamm-Uentrop Block 20 | with_startup | 152 | 3744 | 1578272.4 | 32259542.2 |
| Knapsack 2 | without_startup | 411 | 3011 | 1282346.0 | 38738858.1 |
| Knapsack 2 | with_startup | 163 | 3458 | 1453848.0 | 30513238.0 |

Diese Modellgrößen sind keine Aussagen über die tatsächliche Erzeugung oder tatsächliche Anlagengewinne.
