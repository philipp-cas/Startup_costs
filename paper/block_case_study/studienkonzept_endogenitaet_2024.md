# Vorschlag für die Weiterentwicklung der Fallstudie 2024

**Empfehlung:** Die sieben Anlagen als empirische Beobachtungsfälle behalten
und für die Endogenitätsfrage ein gemeinsames, vereinfachtes Systemmodell
ergänzen. Dafür müssen konkurrierende Erzeugung, Nachfrage und Flexibilität
abgebildet werden. Weder das getrennte Optimieren aller deutschen Anlagen zu
beobachteten Preisen noch eine unkontrollierte Preisanpassungsschleife genügt.
Das Konzept ist ein Vorschlag; die bestehende Modellimplementierung und ihre
Parameter werden dadurch nicht geändert.

## 1. Fragestellung und Priorität

Die bisherige Fallstudie beantwortet: Wie gut erklärt ein einzelnes
preisnehmendes Kraftwerk mit vorgegebenen Kosten die beobachtete Erzeugung?
Die Erweiterung soll zusätzlich untersuchen: Wie verändern Startkosten den
gemeinsamen Einsatz der Flotte und die modellierte Preisbildung?

Diese zweite Frage passt zum Abschnitt über endogene Preise in
`paper/hamiltonian.txt`. Sie erfordert eine Verbindung der einzelnen
Betriebsentscheidungen über den Markt. Die dort angenommene gemeinsame
Rangfolge nach Grenz-, Online- und Startkosten sollte als Vereinfachung
ausgewiesen werden; ein empirisches Flottenmodell muss diese Rangfolge nicht
erzwingen.

Die bisher vorgeschlagenen stillstandsabhängigen Startkosten bleiben eine
gezielte technische Sensitivität. Bei Irsching 4 und 5 erklären die konkret
identifizierten überbrückten kurzen Pausen aber nur rund 14 bzw. 11 % der
falschen ON-Stunden. Deshalb sollte die weitere Arbeit nicht ausschließlich
auf günstigere Heißstarts ausgerichtet werden.

**Wichtig:** Ein schlechter Fit des Einzelanlagenmodells beweist nicht, dass
Preisendogenität seine Ursache ist. Beobachtete Preise sind eine sinnvolle
Eingabe für eine bedingte Preisnehmeranalyse. Die zusätzliche Systemrechnung
prüft andere Annahmen und Gegenfakten; eine Verbesserung der Güte ist offen.

## 2. Welche Anlagen sollen berücksichtigt werden?

| Funktion in der Studie | Empfohlene Abbildung |
|---|---|
| Empirische Prüfung der Fahrweise | Alle bisherigen sieben Anlagen einzeln |
| Konkurrenz um die verbleibende Nachfrage | Weitere relevante Gas-, Stein- und Braunkohlekraftwerke, große Blöcke einzeln und übrige Anlagen in geeigneten Gruppen |
| Wind und PV | Aggregiertes verfügbares Erzeugungspotenzial mit Abregelungsmöglichkeit |
| Wasserkraft, Speicher, Wärmebindung und kleinere Erzeugung | Eigene Gruppen mit ihren jeweiligen Energie-, Leistungs- oder Betriebsrestriktionen |
| Ausland | Begrenzte Austauschmöglichkeiten und eine vereinfachte Angebots-/Nachfrageabbildung der Nachbargebiete |

Es geht damit um eine hinreichend vollständige Marktumgebung, nicht um
Einzeldaten für jede deutsche Kleinanlage. Nur die Gasflotte abzubilden und
Stein-/Braunkohle, Speicher und Austausch zu ignorieren würde die Konkurrenz
und Preisbildung stark einschränken. Die Gebotszone DE-LU und ihre Verbindungen
zu Nachbarzonen bilden die passendere Marktgrenze als eine vollständig
abgeschlossene deutsche Stromversorgung. Die europäische Day-Ahead-Kopplung
verarbeitet Gebote und grenzüberschreitende Kapazitäten gemeinsam.
[NEMO Committee, EUPHEMIA Public Description, August 2024](https://www.nemo-committee.eu/assets/files/euphemia-public-description-2024.pdf).

Gruppen sollten aus mehreren repräsentativen Blöcken bestehen oder eine
ganzzahlige Anzahl eingeschalteter Blöcke abbilden. Eine große Technologiegruppe
als ein einziges binäres Kraftwerk erzeugt künstlich große Leistungssprünge.
Die bisherigen Gasparameter sind außerdem keine Vorgaben für Kohle, einfache
Gasturbinen oder wärmegebundene Anlagen. Zusätzliche technische Werte sollten
anlagenspezifisch oder je Technologie unabhängig begründet werden.

Mehr Modellanlagen bedeuten nicht automatisch eine bessere Prüfung:
Jahreserzeugung je Technologie und Fahrweise der sieben Referenzanlagen sind
getrennte Validierungsziele. Bei ähnlichen Kosten können mehrere gleich gute
Flottenfahrpläne existieren, sodass die Identität des eingesetzten Blocks
schlechter bestimmt ist als die erzeugte Gesamtmenge.

## 3. Gemeinsames Optimierungsproblem

Ein überschaubarer Ausgangspunkt ist ein Systemkostenbenchmark mit vorgegebener
Nachfrage. Schematisch:

$$
\min \sum_{i,t}\{(c_{it}q_{it}+B_{it}x_{it})\Delta t+S_{it}y_{it}\}
+\text{Kosten bzw. Bewertungen der übrigen Systemoptionen},
$$

unter den technischen Bedingungen der einzelnen Anlagen und der stündlichen
Bilanz

$$
\sum_iq_{it}+q_t^{EE}+q_t^{sonstige}+q_t^{Entladen}+m_t
=D_t+q_t^{Laden}.
$$

$m_t$ bezeichnet Nettoimporte, die innerhalb technischer Grenzen und der
gewählten Außenhandelsabbildung variabel sind. Speicher haben zusätzlich eine
zeitliche Energiebilanz. Das EE-Potenzial begrenzt die erneuerbare Einspeisung.
Abregelung, Knappheitsoptionen und Wärmebindung benötigen explizite Annahmen.

Damit müssen die Anlagen gemeinsam die Nachfrage decken. Der bisherige
Einzelanlagenansatz kann dagegen bei einem gegebenen Preis mehrere Fahrpläne
liefern, deren Summe nicht zu einer Marktbilanz passt. Im gemeinsamen Modell
kann auch bei affinen Kosten Teillast erforderlich sein: Die Leistungsbilanz
koppelt die Anlagen. Die bisherige Beschränkung auf OFF/MIN/MAX ist deshalb
nicht ohne Weiteres als vollständiger Aktionsraum jeder Anlage übertragbar;
$q_{it}$ sollte innerhalb der zulässigen Grenzen kontinuierlich bleiben.

Eine zentrale Kostenoptimierung ist ein wettbewerblicher Systembenchmark.
Sie bildet nicht automatisch die reale europäische Gebotsabgabe und
Auktionsdurchführung nach. Für strategisches Verhalten großer Eigentümer wäre
ein zusätzliches Marktverhaltensmodell erforderlich.

Die Ereignismasken gelten weiterhin für die Gütebewertung der sieben Anlagen.
Ein Ausfall einer Anlage entfernt nicht die betreffende Stunde aus der
gemeinsamen Nachfragebilanz. Bekannte Ausfälle verändern ihre technische
Verfügbarkeit. Beobachtete Erzeugung darf nicht verwendet werden, um nachträglich
eine passende Nachfrage nach genau den modellierten Gaskraftwerken zu definieren.

## 4. Die Preisregel gehört ausdrücklich zum Modell

Die gemeinsame Optimierung bestimmt einen Einsatzplan. Bei binären Starts ist
damit noch kein eindeutiger, diesen Plan dezentral tragender Energiepreis
festgelegt. Grenzkostenpreise können die zusätzlichen Start-/Onlinekosten
unzureichend decken. Das ist ein bekanntes Problem nichtkonvexer Strommärkte.
[Hua und Baldick, 2017](https://users.ece.utexas.edu/~baldick/papers/convex_hull_2017.pdf).

Für einen ersten transparenten Systembenchmark bietet sich folgende Regel an:
Zunächst wird der binäre Fahrplan gemeinsam optimiert. Anschließend werden
die ON/OFF-Zustände fixiert und die kontinuierliche Einsatzoptimierung erneut
gelöst. Der Dualwert der Energiebilanz liefert dann einen bedingten kurzfristigen
Grenzkostenpreis. Er berücksichtigt die gewählten Zustände, aber nicht einen
zusätzlichen Start infolge einer Nachfrageänderung und garantiert keine Deckung
der Startkosten. Solche Ergebnisse sind als Modellpreise auszuweisen.

Wenn Preiswirkungen das zentrale Ergebnis werden sollen, ist eine zusätzliche
Sensitivität der Preisregel nötig, etwa gegenüber einer geeigneten konvexen
Preisbildungsformulierung. Eine beliebige Lockerung von Binärvariablen ist
nicht automatisch exaktes Convex-Hull-Pricing. Auch ein LP-Schattenpreis ist
nicht allein deshalb ein rekonstruierter EPEX-Preis. EUPHEMIA enthält eine
eigene Preisbestimmung und Regeln für komplexe bzw. Blockgebote.
[EUPHEMIA 2024, Abschnitte 5 und 7.5](https://www.nemo-committee.eu/assets/files/euphemia-public-description-2024.pdf).

Die technische Grenze zwischen binären und kontinuierlichen Modellen wird
damit bei der Preisinterpretation besonders wichtig. Sie ist kein Grund,
physische Einzelanlagen stillschweigend als teilweise eingeschaltet zu behandeln.
[PyPSA, Beispiel zu Preisen bei relaxiertem Unit Commitment](https://docs.pypsa.org/stable/examples/uc-prices/).

## 5. Einzeln, gemeinsam oder iterativ lösen?

**Empfehlung: gemeinsam beginnen.** Zunächst sollte ein überschaubarer Fall mit
wenigen unterschiedlichen Anlagen und einer festgelegten Nachfrage zeigen,
dass Einsatz, Bilanz, Kosten und Preisregel zusammenpassen. Anschließend wird
dieselbe Struktur auf die Marktumgebung 2024 übertragen.

Eine äußere Iteration könnte einen Preisvektor vorgeben, die Einzelanlagen
optimieren, den Restmarkt neu räumen und den Preis aktualisieren. Die Idee ist
grundsätzlich verwendbar, aber bei diskreten Starts kann sie zwischen
Überangebot und Unterangebot pendeln. Dämpfung kann helfen, garantiert aber
weder Konvergenz noch ein wirtschaftlich tragfähiges Gleichgewicht. Bei
nichtkonvexen Kosten kann ein Gleichgewicht mit ausschließlich einheitlichen
Energiepreisen fehlen.

Eine formale Lagrange-Zerlegung könnte die vorhandenen Einzelanlagenoptimierer
als Teilprobleme nutzen und die Bilanzpreise iterativ koordinieren. Eine gute
Lösung ihres Dualproblems ist jedoch noch kein zulässiger gemeinsamer binärer
Fahrplan. Die primalen Bilanzfehler und gegebenenfalls eine Dualitätslücke
müssen behandelt werden. Dies ist eine mögliche spätere Rechenmethode, keine
Voraussetzung für die erste Systemfallstudie.
[Hua und Baldick, 2017](https://users.ece.utexas.edu/~baldick/papers/convex_hull_2017.pdf).

Eine Reihenfolge, in der Anlage 1 ihren Einsatz endgültig festlegt und danach
Anlage 2 nur noch den Rest erhält, erzeugt eine zusätzliche Prioritätsannahme.
Sie sollte nicht unbemerkt als Marktgleichgewicht verwendet werden.

Auch ein Ansatz $p=p_0-\rho Q$ benötigt eine klare Interpretation. Wird ein
beobachteter Preis um Mengenänderungen korrigiert, ist die Referenzmenge
anzugeben, also beispielsweise $p^{neu}=p^{ref}-\rho(Q^{neu}-Q^{ref})$.
Wird dieser Zusammenhang von einer Anlage bei der eigenen Gewinnmaximierung
berücksichtigt, modelliert man strategischen Preiseinfluss statt eines reinen
Preisnehmers. Eine solche Anpassung ist nicht bloß eine statistische
Endogenitätskorrektur.

## 6. Konkreter Versuchsplan für 2024

| | Beobachtete Preise als Eingabe | Gemeinsamer Einsatz mit eigener Preisregel |
|---|---|---|
| Ohne Startkosten der untersuchten Gasflotte | Bedingter Referenzfall A | Systemgegenfaktum C |
| Mit Startkosten derselben Gasflotte | Bisheriger Mechanismus B | Systemfall D |

Die Intervention muss identisch abgegrenzt sein: Für den gasbezogenen
Hauptvergleich werden die Startkosten derselben modellierten flexiblen
Gasflotte verändert. Die Annahmen zu den übrigen Technologien bleiben gleich.
Ein Ausschalten sämtlicher thermischer Startkosten wäre eine andere Frage.

Alle Fälle verwenden dieselben externen Grunddaten und vorgegebenen Parameter.
Die Unterschiede B–A und D–C zeigen Modellreaktionen bei unterschiedlicher
Behandlung der Marktumgebung; ihre Differenz ist kein empirisch identifizierter
kausaler Endogenitätseffekt. Für aggregierte Vergleiche muss A/B dieselbe
Gasflotte abdecken wie C/D, nicht nur die sieben Beobachtungsanlagen.

Die Zielauswertung bleibt das gesamte Jahr 2024. Ein kurzer Entwicklungsfall
ist ein Rechen- und Mechanismustest, kein Ersatz für die Jahresbewertung.
Falls die gemeinsame Jahresoptimierung zu groß wird, sind überlappende
Horizonte, beispielsweise 72 Stunden mit jeweils 24 festgeschriebenen Stunden,
möglich. Zustände und Speicherfüllstände müssen übertragen werden. Ein solcher
Lauf mit realisierten zukünftigen Inputs bleibt ein Benchmark mit begrenzter
perfekter Voraussicht; er ist kein echter Prognosetest. Der Einfluss der
Horizontlänge und Randwerte muss ausgewiesen werden.

Zu bewerten sind Preisverlauf, Tiefpreisphasen, Erzeugung je Technologie,
Startzahlen und Laufzeiten sowie die sieben Anlagen auf den bisherigen Masken.
Die Übereinstimmung von Gesamterzeugung und vorgegebener Nachfrage ist durch
die Bilanz erzwungen und daher kein unabhängiger Gütenachweis. Modellierte
Deckungsbeiträge bleiben je MW installierter Leistung angegeben. Die optimale
Systemkostenfunktion verschiedener Kostenannahmen ist nicht ohne zusätzliche
gemeinsame Bewertung als realer Wohlfahrtsgewinn zu interpretieren.

## 7. Endogene Preise sind nicht dasselbe wie kausale Identifikation

Das Systemmodell behandelt die gemeinsame Bestimmung von Mengen und Preisen
innerhalb seiner Annahmen. Ein Kausaleffekt aus Beobachtungsdaten wäre eine
zusätzliche Forschungsaufgabe. Dafür sind weder alle deutschen Anlagen noch
eine Preisiteration grundsätzlich erforderlich.

Eine mögliche eigenständige empirische Studie könnte die Start-/Stoppreaktion
eines Panels auf unabhängig begründete Preisvariation untersuchen. Denkbare
Kandidaten wie Prognoseänderungen im übrigen System müssten die Preise verändern,
ohne die unbeobachteten eigenen Betriebsbedingungen unmittelbar zu verändern.
Diese Ausschlussbedingung ist zu prüfen, nicht allein aus dem Wetterursprung
der Variation abzuleiten. Betriebszustände, Erwartungen über zukünftige Preise
und zeitliche Abhängigkeiten gehören zur Identifikation eines Startprozesses.

Eine einfache Regression von Erzeugung auf den Preis mit Anlagen-Fixed-Effects
löst das Problem nicht. Ebenso identifiziert ein gültiges Instrument für den
aktuellen Preis nicht automatisch die Höhe von Startkosten. Methodische
Arbeiten zu instrumentierten Zeitreihen zeigen, warum zeitliche Abhängigkeit
eigenständig behandelt werden muss.
[Thams et al., 2024](https://jmlr.org/beta/papers/v25/22-0262.html).

Für dieses Paper ist die strukturelle Systemfallstudie der naheliegende nächste
Schritt. Eine zusätzliche IV-Schätzung sollte nur begonnen werden, wenn die
kausale Zielgröße und eine belastbare Identifikationsstrategie feststehen.
Nachträgliche Auswahl von Modellvarianten anhand der bereits untersuchten
2024-Daten bleibt Modellentwicklung, auch wenn einzelne Parameter extern
festgelegt werden.

## 8. Vorhandene Grundlagen und offene Arbeit

Die sieben Erzeugungsreihen, ihre Ereigniskennzeichen und die Marktpreise sind
bereits Grundlage der Fallstudie. Zusätzlich liegen im Repository Kapazitäts-
und Ausfalltabellen für Gas, Steinkohle und Braunkohle. Die Rohkapazitätstabellen
enthalten unterschiedliche Bezugsjahre und Produktionseinheiten mit teils
mehreren Generatoren; sie sind keine fertige vollständige Blockliste 2024.
Die vorliegende Öl-Kapazitätstabelle enthält 2025/2026, nicht 2024.

In den geprüften bisherigen Fallstudieninputs ist noch kein vollständiger,
validierter 2024-Systemdatensatz mit Nachfrage, EE-Potenzial, Austausch,
Speichern und technologisch vollständiger Flotte zusammengestellt.
Kapazitätsabdeckung, EIC-Zuordnung, Doppelzählungen und Markt-/Netzreserve sind
vor dem Aufbau zu prüfen. Nicht jede Anlage braucht eine gemessene Erzeugungsreihe,
um im Modell vertreten zu sein; Beobachtungen werden für die Validierung benötigt.

Im getrennten ParFUM-Zweig bestehen Schnittstellen und lokale
Preisreaktionsansätze. `price_modes.py` bricht beim vollständigen `fixed_point`
noch ausdrücklich mit `NotImplementedError` ab; auch die ParFUM-basierte
Schätzung von Preisreaktionen ist in `price_feedback.py` ein Platzhalter.
Diese Vorarbeiten sind deshalb noch kein nachgewiesen funktionsfähiges
Marktgleichgewichtsmodell. Sie wurden für dieses Konzept nur gelesen.

Der nächste konkrete Arbeitsschritt ist eine Eingabetabelle für die gemeinsame
Marktbilanz 2024 mit Quellen, Einheiten, Abdeckung und fehlenden Bestandteilen.
Darauf folgt der kleine gemeinsame Systembenchmark einschließlich Preisregel.
Erst danach wird die Zahl der explizit modellierten Anlagen erweitert.
