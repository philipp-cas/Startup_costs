# Optimierungsbenchmark 2024

Zeitraum: 2024-03-15 00:00:00+00:00 bis 2024-03-16 00:00:00+00:00 (Ende exklusiv).

Exakte dynamische Optimierung des dokumentierten zeitdiskreten Problems.
Beobachtete Marktpreise werden als über den gesamten Horizont bekannt und exogen behandelt.
Die Parameter sind vorläufige Annahmen; es wurde nichts an Erzeugungsdaten kalibriert.
Startkosten: Kosten der vorgegebenen Volllaststunde(n), bewertet zu den Preisen der Startstunde.
Ohne beobachtete Erzeugung werden keine empirischen Fehlermaße berechnet.

Anfangszustand laut Konfiguration; Restwert am Horizontende für beide Zustände null.
Die Zahl der Starts zählt einschließlich eines Starts in der ersten Stunde, falls initial OFF.
Es wird keine künstliche Abschaltung nach der letzten Stunde gezählt.

Verfügbarkeit: Nennleistung in allen Stunden angenommen; keine Ausfallkorrektur.
Redispatch ist kein technischer OFF-Zwang. Redispatchdaten gehören in die spätere Bewertungsmaske.

| Anlage | Variante | Starts | Online-Stunden | Erzeugung MWh | Gewinn EUR |
|---|---|---:|---:|---:|---:|
| Irsching 4 | without_startup | 1 | 3 | 1728.0 | 25770.6 |
| Irsching 4 | with_startup | 0 | 0 | 0.0 | 0.0 |

Diese Modellgrößen sind keine Aussagen über die tatsächliche Erzeugung oder tatsächliche Anlagengewinne.
