# Vorschlag: Paperstruktur und Aufbau der Fallstudien

Arbeitstitel: **Modelling start-up decisions for thermal power plants and their
impact on electricity prices as a Hamiltonian control problem**

Leitfrage: **Wie verändern Startkosten die intertemporalen Betriebsentscheidungen
thermischer Kraftwerke und wie wirken diese Entscheidungen, insbesondere bei
niedriger Residuallast, auf die Strompreise zurück?**

Der Vorschlag ist ausdrücklich an `paper/hamiltonian.txt` ausgerichtet. Er
umfasst zwei Fallstudien und ein kleines kontrolliertes Einzelanlagenbeispiel
im Methodenteil. Fallstudie 1 prüft die Fahrweise anhand von Beobachtungen.
Fallstudie 2 ist zunächst eine datenbezogene numerische Untersuchung der
Marktrückwirkung bei Residuallasttälern, kein vollständiges deutsches
Preisprognosemodell. Die Ergebnisse werden nicht vorab als Verbesserung
festgelegt. Dies ist eine Arbeitsstruktur, keine Beschreibung bereits vollständig
umgesetzter Untersuchungen.

Die durchgehende Argumentation lautet:

**Startkosten → Wert des Onlinezustands → Start-/Stoppentscheidungen →
online gehaltene Kapazität und Mindestleistung → Preismuster.**

Die Preisentwicklung wirkt wiederum auf den Wert des Onlinezustands zurück.

## Bezug zur vorhandenen theoretischen Datei

| Inhalt von `hamiltonian.txt` | Verwendung im Paper |
|---|---|
| `Hamiltonian control setting` | Kurze methodische Einführung; ausführliche Standardableitungen in den Anhang |
| `Defining optimal plant operation as a control problem` | Zentrale Modelldefinition für die Einzelanlage |
| `Complementary slackness conditions` und Skizze der Dynamik | Konsistente Herleitung der Schaltbedingungen; Grundlage der numerischen und empirischen Prüfung |
| `Choosing output level facing Startup costs` | Mit der vorherigen Einzelanlagenfassung zusammenführen, nicht als zweites konkurrierendes Modell stehen lassen |
| `Endogenous prices` | Ausgangspunkt der Markterweiterung und der zweiten Fallstudie |

Der letzte Abschnitt setzt eine gemeinsame Rangfolge nach $c$, $b$ und $S$
voraus und diskutiert ein Residuallasttal mit Tiefe und ab-/ansteigenden Flanken.
Diese Annahmen ermöglichen einen gezielten Mechanismustest. Sie sind nicht
bereits eine Beschreibung aller deutschen Kraftwerke.

## 1. Introduction

- Problem: Startkosten verknüpfen Entscheidungen über mehrere Stunden. Ein
  Vergleich des aktuellen Preises mit laufenden Kosten reicht deshalb nicht
  aus, um Starts und Abschaltungen zu erklären.
- Forschungsfrage und Anwendungsziel: Betriebsentscheidungen und Preiswirkungen
  aus einem gemeinsamen ökonomischen Mechanismus erklären.
- Beitrag: interpretierbare Schaltentscheidungen im Hamiltonian-Rahmen,
  nachvollziehbare numerische Umsetzung, empirische Prüfung auf Anlagenebene
  und eine datenbezogene numerische Untersuchung der Marktrückwirkung.
- Abgrenzung: Die Untersuchung ist eine strukturelle Modellanalyse mit
  empirischer Validierung. Sie identifiziert keine tatsächlichen Startkosten
  oder kausalen Preiseffekte allein aus Beobachtungsdaten.

Die Literaturpositionierung gehört hier hinein. Der Neuheitsanspruch sollte
an der tatsächlich geleisteten Herleitung und Verknüpfung mit der Preisbildung
festgemacht werden. Das bloße Hinzufügen einer Startkostenvariable wäre als
Beitragsbeschreibung zu wenig.

## 2. Hamiltonian framework and numerical implementation

### 2.1 Individual plant operation

Zielfunktion, Betriebszustand, Erzeugung, Start-/Stoppkontrollen und technische
Grenzen definieren. Den zukünftigen Wert des Betriebszustands interpretieren.
Daraus Bedingungen für Start, Weiterbetrieb, Abschaltung und die Überbrückung
einer Verlustphase herleiten. Für diesen Baustein ist der Strompreis gegeben.

### 2.2 Market coupling and price formation

Den Abschnitt `Endogenous prices` konkret ausarbeiten. Bei gemeinsamer
Mindestlastquote $\alpha$ und online gehaltener Kapazität $X(t)$ beträgt die
thermische Mindestleistung $\alpha X(t)$. In einer heterogenen Flotte wird daraus
$\sum_i \alpha_i K_i x_i(t)$. Fällt die Residuallast darunter, müssen beispielsweise
Anlagen abschalten, erneuerbare Erzeugung abgeregelt oder zusätzliche Aufnahme-
und Austauschmöglichkeiten genutzt werden. Welche Reaktion gewählt wird, hängt
unter anderem von vermiedenen Neustarts und den Kosten der Alternativen ab.

Festlegen, wie Einsatz und Preise dabei zusammen bestimmt werden. Ein
Preisnehmer-Systembenchmark und ein strategisches Marktmodell sind
unterschiedliche Annahmen; vorgesehen ist zunächst der Systembenchmark.
Die im Entwurf skizzierte Preisfunktion ist noch herzuleiten und in ihren
Voraussetzungen zu prüfen, nicht ungeprüft als fertige Preisregel zu übernehmen.

Die Preisregel muss bereits hier formuliert werden. Bei binären Starts liefert
ein optimierter Fahrplan nicht automatisch einen eindeutigen Energiepreis.
Eine Preisberechnung nach Fixierung der ON/OFF-Zustände ist ein möglicher
bedingter Grenzkostenbenchmark, garantiert aber keine Startkostendeckung und
reproduziert nicht automatisch die Börsenauktion. Die Bedeutung dieser
Beschränkung für die Preisresultate muss geprüft werden. Der Schattenwert der
Marktbilanz und die Kostate des einzelnen Betriebszustands sind verschiedene
Größen.

### 2.3 Numerical implementation and connection to the theory

Den Übergang zur Stundenauflösung und zum binären Betriebszustand offenlegen.
Die Bellman-Rekursion erläutern und genau sagen, für welches Problem sie eine
exakte Lösung liefert. Eine Äquivalenz zur kontinuierlichen Vorlage darf nur
unter nachgewiesenen Voraussetzungen behauptet werden. Ein kleinerer
Zeitschritt beseitigt Unterschiede durch Zustandsrelaxation oder begrenzte
Startgeschwindigkeiten nicht automatisch.

Im gemeinsamen Systemmodell bleibt die Erzeugung innerhalb ihrer Grenzen
kontinuierlich: Die gemeinsame Bilanz kann Teillast erfordern. Die drei Aktionen
OFF/MIN/MAX des unabhängigen Preisnehmerproblems werden nicht ungeprüft als
vollständiger gemeinsamer Aktionsraum übernommen.

### 2.4 A controlled illustration

Ein überschaubares Einzelanlagenbeispiel mit einem gegebenen Preisverlauf und
einer kurzen Verlustphase zwischen zwei profitablen Phasen zeigt die
Schaltmechanismen. Nur die Startkosten werden verändert. Ein zweiter Verlauf
kann eine kurze isolierte Preisspitze darstellen.

Eine Abbildung zeigt zusammen Preise, Fahrplan, Startzeitpunkte und die
zugehörige theoretische Wertentwicklung, soweit diese konsistent hergeleitet
ist. Der Bellman-Wertunterschied wird nicht ungeprüft als $\lambda$ beschriftet.
Hier wird geprüft, ob die numerische Umsetzung die hergeleiteten Mechanismen
unter den jeweils gleichen Annahmen wiedergibt. Das Beispiel belegt keine
empirische Realitätsnähe und ist keine dritte große Fallstudie.

## 3. Data and experimental design

- Untersuchungsjahr 2024; das vollständige Jahr ist die Zielauswertung.
- Die sieben vorhandenen Gaskraftwerke als detaillierte Beobachtungsfälle.
- Für die zweite Studie eine ausdrücklich definierte repräsentative Flotte,
  Residuallastprofile aus 2024 und Annahmen über die Aufnahme von Überschüssen.
  Die Abbildung von Speichern, Wärmebindung und Außenhandel ist als Teil der
  Modellgrenze zu dokumentieren.
- Quellen und Abgrenzung von Erzeugung, installierter Leistung, Verfügbarkeit,
  Preisen und Systemnachfrage.
- Technische Parameter und Startkostenregel vor dem jeweiligen Vergleich
  festlegen; keine Auswahl anhand des besten 2024-Fits.
- Die gemeinsamen Gaswerte 60 % / 30 % / 50 % und eine Volllaststunde als
  dokumentierter Referenzfall. Zusätzliche Technologien benötigen eigene
  begründete Werte; der Gasparametersatz wird nicht auf Kohle übertragen.
- Bewertungsmasken, Startdefinition, Kennzahlen und Informationshorizont vor
  den Ergebnisvergleichen dokumentieren.

Die vorhandenen Daten erlauben Fallstudie 1. Die für Fallstudie 2 benötigten
2024-Residuallastdaten und Flottenannahmen sind noch zusammenzustellen und zu
prüfen. Eine spätere vollständige deutsche Marktvalidierung würde zusätzliche
Daten und eine breitere Systemabdeckung erfordern.

## 4. Case study I: Plant-level validation

**Frage:** Erklärt der Startkostenmechanismus die beobachteten Betriebsentscheidungen
der sieben Anlagen besser als ein ansonsten gleiches Modell ohne Startkosten?

**Versuchseinheit:** Jede Anlage einzeln über 2024. Die sieben Anlagen werden
gemeinsam in einer Ergebnistabelle berichtet, nicht als sieben eigenständige
Fallstudien behandelt.

**Modelle:**

- A: Preisnehmermodell ohne Startkosten.
- B: Dasselbe Modell mit der vorgegebenen Startkostenregel.

Beide erhalten identische beobachtete Preisreihen, technische Verfügbarkeiten
und übrige Parameter. Die bisherigen Ausschlüsse einschließlich betroffener
Onlineepisoden gelten für beide gleich. Alle Stunden bleiben im
Optimierungshorizont; fehlende Erzeugung wird nicht zu null.

**Bewertung:** Erzeugungs-MAE und Bias, Übereinstimmung der Onlinezustände,
Startzeitpunkte und Startzahlen, Laufzeiten sowie vollständig beobachtete
Betriebspausen. Startzahlen allein reichen nicht aus. Für Anlagenvergleiche
können Erzeugungsfehler zusätzlich relativ zur installierten Leistung gezeigt
werden; finanzielle Ergebnisse werden in EUR/MW installierter Leistung ausgewiesen.

**Präsentation:**

- Eine Jahrestabelle mit denselben Kennzahlen für A und B bei allen sieben Anlagen.
- Eine übersichtliche Abbildung der Fehler bzw. Zustandsübereinstimmung je Anlage.
- Zwei kurze Zeitfenster zur Erklärung der Start-/Stoppmechanismen. Ihre Auswahl
  erfolgt nach dokumentierten Preis- oder Lastmustern, nicht nur nach gutem Fit.
  Sie ersetzen die Jahreskennzahlen nicht.

**Tragfähige Aussage:** Güte des Betriebsmodells unter beobachteten
Marktbedingungen. Keine Aussage über eine Veränderung des Marktpreises.

Der aktuelle Befund ist gemischt bzw. beim Erzeugungs-MAE negativ: Startzahlen
liegen häufig näher an den Beobachtungen, aber das Startkostenmodell erzeugt
zu viel und hat bei allen sieben Anlagen einen höheren MAE. Das gehört in die
Ergebnisse. Verbesserungen dürfen nicht durch nachträgliche Stichprobenauswahl
oder alleinige Auswahl günstiger Kennzahlen hergestellt werden.

## 5. Case study II: Residual-load valleys, minimum generation and prices

**Frage:** Wie verändern Startkosten das Abschaltverhalten einer thermischen
Flotte während eines Residuallasttals und damit die Tiefe und Dauer niedriger
Preise?

**Charakter:** Datenbezogene numerische Mechanismusstudie. Sie greift die
Skizze aus `Endogenous prices` auf und konkretisiert sie mit Residuallastverläufen
aus 2024. Sie soll zunächst nicht die komplette deutsche Preiszeitreihe oder
die gesamte historische Flotte exakt rekonstruieren.

**Flotte:** Repräsentative thermische Blöcke mit dokumentierten Kapazitäten,
Kosten und Mindestlasten. Zunächst kann die im Entwurf angenommene gemeinsame
Kostenrangfolge verwendet werden. Abweichende Rangfolgen sind eine sinnvolle
Robustheitsprüfung. Die sieben empirischen GuD-Anlagen liefern keine
repräsentativen technischen Parameter für sämtliche thermischen Technologien.
Die Marktstudie benötigt nicht für jeden repräsentativen Block eine gemessene
Erzeugungsreihe.

**Profile:** Residuallasttäler werden nach vorab festgelegten Kriterien über
2024 identifiziert, etwa Tiefe, Dauer und Anstieg nach dem Minimum. Die
Auswahl verwendet nicht den späteren Preisfit. Wenige Profile werden in
Abbildungen gezeigt; weitere qualifizierende Ereignisse können systematisch
ausgewertet werden. Fallstudie 1 bleibt in jedem Fall ein vollständiger
Jahresvergleich. Aussagen über jährliche Marktpreise erfordern dagegen eine
vollständige Jahresrechnung und dürfen nicht aus wenigen Episoden abgeleitet
werden.

**Modellgrenze:** Abregelung und gegebenenfalls Speicher-/Exportmöglichkeiten
werden ausdrücklich abgebildet oder als festgehaltene Bedingungen bezeichnet.
Beobachtete Speicher- oder Handelsmengen unverändert vorzugeben bedeutet eine
bedingte Szenariorechnung, keine vollständige Marktrückkopplung. Für ein
vollständiges Deutschlandmodell müssten diese Reaktionen und die wesentliche
konkurrierende Erzeugung hinzukommen.

**Modelle:**

- C: Gemeinsamer Einsatz der repräsentativen Flotte mit $S_i=0$.
- D: Derselbe Einsatz mit den vorgegebenen Startkosten $S_i>0$.

Weitere Startkostenhöhen dienen als vorher festgelegte Sensitivität. Die
Intervention betrifft hier ausdrücklich alle Blöcke der repräsentativen
Modellflotte, nicht nachträglich wechselnde Teilmengen. Residuallast,
Verfügbarkeiten, übrige Kosten, Flexibilitätsannahmen und die Preisregel
bleiben im Paarvergleich gleich. Onlinezustände und Modellpreise werden in
beiden Fällen neu bestimmt.

**Zu untersuchende Mechanismuskette:**

1. Welche Anlagen bleiben wegen vermiedener Neustarts online?
2. Wie hoch ist ihre gemeinsame Mindestleistung im Verhältnis zur Residuallast?
3. Wie werden Überschüsse aufgelöst und welche Preise resultieren unter der
   festgelegten Preisregel?
4. Wie verändert sich das Ergebnis bei einem längeren, tieferen oder steiler
   durchlaufenen Residuallasttal?

Niedrige oder negative Preise sind dabei eine zu erklärende Möglichkeit,
kein vorgegebenes Ergebnis. Ihre Höhe hängt insbesondere auch von der
Bewertung der Abregelung bzw. zusätzlicher Stromaufnahme ab. Ein längeres
Tal kann Abschalten attraktiver machen, während eine kurze Schwachlastphase
eher überbrückt werden kann; diese Aussagen sind unter den gewählten
Annahmen zu prüfen.

**Ausgaben:** Start-/Stoppzeitpunkte, Onlinekapazität, thermische
Mindestleistung, Abregelung bzw. Flexibilitätseinsatz und die resultierenden
Preise. Preisunterschiede D–C werden gemeinsam mit den verursachenden
Zustandsänderungen gezeigt. Der Zusammenhang zwischen Talmerkmalen und
Modellreaktion ist wichtiger als ein einzelner Durchschnittspreis.

**Präsentation:**

- Eine Grafik mit Residuallast und thermischer Mindestleistung für C und D.
- Darunter die zugehörigen Modellpreise und Start-/Stoppzeitpunkte.
- Eine Übersicht, wie Dauer/Tiefe des Tals und Startkostenhöhe die Reaktion
  verändern. Reale Preise können als deskriptive Referenz ergänzt werden.

**Tragfähige Aussage:** Ob und unter welchen Modellbedingungen die im Entwurf
beschriebene Verbindung von Startkosten, Mindestlast und Preisen entsteht.
Eine Übereinstimmung mit einzelnen realen Tiefpreisphasen ist eine
Plausibilitätsbeobachtung, kein kausaler Nachweis und noch keine Validierung
der deutschen Preisbildung. Soll diese weitergehende Aussage zum Hauptziel
werden, muss die Studie um eine vollständige Marktumgebung und Jahresbewertung
erweitert werden.

Eine äußere Preisiteration ist für diese Forschungsfrage keine Voraussetzung.
Zunächst dient die gemeinsame Optimierung als Referenz. Eine spätere Zerlegung
in iterative Einzelanlagenprobleme muss an Bilanz, Kosten, Zuständen und der
gewählten Preisregel geprüft werden. Das bestehende ParFUM-Fixed-Point-Verfahren
ist noch nicht vollständig implementiert.

## 6. Robustness and limitations

Drei Prüfungen haben Vorrang:

1. **Parameter:** Eine vorab festgelegte Startkostenbandbreite sowie unabhängig
   begründete technische Unterschiede. Stillstandsabhängige Startkosten wären
   eine gesonderte Erweiterung, nicht stillschweigend der neue Referenzfall.
2. **Information und Randbedingungen:** Einfluss von Voraussicht, Anfangs- und
   Endzuständen. Werden aus Rechengründen rollierende Horizonte verwendet,
   müssen Zustände übertragen und Vergleiche mit gleichem Informationshorizont
   durchgeführt werden. Alle Jahresstunden bleiben Ziel der Auswertung.
3. **Markt und Preise:** Einfluss der Preisregel sowie der Abbildung von
   Außenhandel und Flexibilität. Preisresultate sind nur im Rahmen dieser
   Annahmen belastbar.

Die Diskussion verbindet die beiden Fallstudien: Die empirische Güte der
Einzelanlage und die modellierte Marktrückwirkung sind unterschiedliche
Evidenzarten. Ein guter Fit der Einzelanlage garantiert keine richtige
Preisbildung; ein numerisch gezeigter Preiseffekt belegt noch keinen
entsprechenden historischen Kausaleffekt. Nachträgliche Modelländerungen
anhand von 2024 sind als Modellentwicklung offenzulegen. Strukturelle
Marktrückkopplung ersetzt keine zusätzliche kausale Identifikationsstrategie.

## 7. Conclusion

Die Schlussfolgerung beantwortet die Leitfrage anhand der tatsächlichen
Ergebnisse: Welche Schaltmechanismen sind theoretisch erklärt, welche
Betriebsmuster empirisch getroffen, welche Preiswirkungen ergeben sich im
Modell und wie robust sind sie? Grenzen und nicht bestätigte Erwartungen
gehören ausdrücklich dazu.

## Reihenfolge der praktischen Arbeit

1. Gemeinsame theoretische und numerische Definition einschließlich Preisregel
   festlegen und am kontrollierten Beispiel prüfen.
2. Den bestehenden Jahresvergleich der sieben Anlagen als Fallstudie 1
   abschließen und seine Grenzen berichten.
3. Residuallastprofile 2024, repräsentative Flotte und die Bedingungen für
   Abregelung bzw. Flexibilität für Fallstudie 2 zusammenstellen.
4. Die beiden gemeinsamen Szenarien rechnen und die gesamte Mechanismuskette
   aus Zuständen, Mindestleistung und Preisen auswerten.
5. Die gezielten Robustheitsprüfungen durchführen und beide Fallstudien gemeinsam
   interpretieren.

Der vorhandene Entwurf `paper/application.txt` enthält noch Kalibrierung und
eine geplante iterative ParFUM-Kopplung. Diese Passagen müssten bei Übernahme
dieser Struktur an den tatsächlich umgesetzten und getesteten Ansatz angepasst
werden. Sie wurden hier nicht geändert.

## Vor der Umsetzung anhand von `hamiltonian.txt` zu klären

Die Datei ist erkennbar ein Arbeitsentwurf: Der Preisabschnitt wird als
qualitative Überlegung eingeführt, und die Einzelanlagenherleitung steht in
mehreren Fassungen. Vor einer numerischen Prüfung sind insbesondere folgende
Punkte zu vereinheitlichen:

- Notation für Output und Kontrollvektor sowie die Start-/Stoppkontrollen.
- Einmal wird $M-u_S$, in der zugehörigen Lagrange-Funktion $1-u_S$ verwendet;
  später werden zustands-/outputabhängige Kontrollgrenzen formuliert.
- Die Entscheidung über das Lastniveau bei gegebenem ON hängt in der affinen
  Fassung von $p-c$ ab. Die Volllast-Rentabilitätsschwelle $c+b$ ist davon zu
  unterscheiden. In der späteren Fallunterscheidung kann andernfalls für
  $c<p<c+b$ ein negativer, zugleich als nichtnegativ geforderter Multiplikator
  entstehen.
- Richtung und Voraussetzungen der abschließenden Start-/Stoppbedingungen
  sowie der behaupteten Sprünge der Kostate müssen konsistent hergeleitet werden.
- $X(t)$ muss für die Markterweiterung eindeutig als Onlinekapazität definiert
  und endogen bestimmt werden. Die Bedeutung von $X^{min}$ und die Einheit des
  Merit-Order-Index $K$ sind von einer einzelnen Anlagenkapazität abzugrenzen.
- Die Funktion $c^{curt}$, ihre Argumente und die Vorzeichen in der Preisregel
  sind festzulegen. Der Mengenüberschuss und seine Bewertung dürfen nicht
  verwechselt werden.

Diese Punkte sind kein abgeschlossener mathematischer Review. Sie erklären,
warum Fallstudie 2 zunächst die vervollständigte Theorie gezielt prüfen sollte,
bevor aus ihr eine umfassende historische Preisprognose abgeleitet wird.
