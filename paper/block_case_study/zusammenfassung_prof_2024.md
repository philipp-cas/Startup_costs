# Übertragung des Hamiltonian-Ansatzes auf die empirische Fallstudie 2024

## Ziel und Einordnung

Die Fallstudie untersucht, ob die Berücksichtigung von Startkosten die beobachtete
Erzeugung einzelner Gaskraftwerksanlagen besser erklärt. Verglichen werden zwei
Einsatzmodelle mit identischen technischen Annahmen und Bewertungsstunden:
ein Modell ohne Startkosten und ein Modell mit Startkosten. Betrachtet werden
Irsching 4 und 5, Herdecke 6, Hamm-Uentrop 10 und 20 sowie Knapsack 1 und 2
über das gesamte Jahr 2024. Die Umsetzung ist unabhängig von ParFUM.

**Der Code überträgt die ökonomische Struktur der Hamiltonian-Darstellung in
ein zeitdiskretes, binäres Optimierungsproblem. Er ist keine direkte numerische
Lösung der kontinuierlichen Vorlage.**

## Übertragung der theoretischen Struktur

In der kontinuierlichen Darstellung bezeichnet $x(t)$ den Betriebszustand,
$o(t)$ die relative Erzeugung und $u_S(t)$ bzw. $u_D(t)$ die Start- und
Stoppkontrollen. Die Zustandsdynamik lautet

$$
\dot x(t)=u_S(t)-u_D(t).
$$

Mit konsistenter, auf ein MW installierter Leistung bezogener Notation lautet
der Hamiltonian ohne ausgeschriebene Restriktionsmultiplikatoren:

$$
H=(p-c)o-bx-su_S+\lambda(u_S-u_D).
$$

Er verbindet den laufenden Deckungsbeitrag mit dem zukünftigen Wert des
Betriebszustands. Ein Start verursacht zusätzliche Kosten; ein Abschalten kann
einen späteren Neustart erforderlich machen. Deshalb kann es optimal sein,
kurze Verlustphasen zu durchfahren oder kurze profitable Fenster auszulassen.

Im implementierten Modell wird die Zeit in Stunden diskretisiert. Es gelten
$x_t\in\{0,1\}$, $q_t=Ko_t$ und der Startindikator
$y_t=\max(x_t-x_{t-1},0)$. Dabei ist $K$ die installierte und $A_t$ die verfügbare
Leistung. Das Modell löst bei $\Delta t=1$ Stunde:

$$
\max \sum_{t=1}^{T}
\left\{[(p_t-c_t)q_t-B_t x_t]\Delta t-S_t y_t\right\},
\qquad
P_{\min}x_t\le q_t\le A_t x_t.
$$

Startkosten fallen einmalig beim Wechsel von OFF nach ON an, zusätzlich zu den
laufenden Betriebskosten. Sie werden nicht nochmals mit der Stundenlänge
multipliziert. Abschaltkosten werden nicht angesetzt. Mit $b_t=B_t/K$ und
$s_t=S_t/K$ entspricht der normierte Gewinnbeitrag
$[(p_t-c_t)o_t-b_t x_t]\Delta t-s_t y_t$ der ökonomischen Struktur der Vorlage.
Finanzielle Ergebnisse werden als EUR je MW installierter Leistung ausgewiesen.

Die Lösung erfolgt über rückwärts gerichtete dynamische Programmierung
(Bellman-Rekursion). Für jede Stunde und den vorherigen Zustand werden laufender
Gewinn, etwaige Startkosten und der optimale Fortsetzungswert verglichen.
Aufgrund der affinen Kostenfunktion genügt es, OFF, Mindestlast und verfügbare
Höchstlast zu prüfen. Das ist für dieses formulierte Problem exakt, keine
heuristische Auswahl von drei Laststufen.

Der Unterschied der Bellman-Werte für vorheriges ON und OFF beschreibt einen
diskreten Zustandsvorteil. Er ist ohne zusätzliche Herleitung nicht mit der
kontinuierlichen Kostatenvariable $\lambda(t)$ gleichzusetzen. Die in der Vorlage
diskutierten Multiplikatorenverläufe werden nicht als Einsatzregeln übernommen.

## Technische und wirtschaftliche Annahmen

| Größe | Vorgabe |
|---|---|
| Wirkungsgrad bei Volllast | 60 % für alle Anlagen |
| Mindestleistung | 30 % der installierten Leistung |
| Wirkungsgrad bei Mindestleistung | 50 % |
| Variable Betriebs- und Wartungskosten | 2 EUR/MWh |
| Startkosten im dynamischen Modell | Kosten einer Stunde Volllastbetrieb |
| Preise | Beobachtete Day-Ahead-Strompreise und thermische Gas-/CO₂-Kosten auf TTF-Basis |
| Informationsstand | Vollständiger realisierter Preis- und Verfügbarkeitspfad bekannt |
| Anfangs- und Endbedingungen | Zu Jahresbeginn OFF; Endrestwert null, kein Abschaltzwang am Jahresende |

Die Kosten einer Volllaststunde werden zu den Brennstoff-/CO₂-Preisen der
jeweiligen Startstunde berechnet. Mit $f_t$ als thermischen Gas-/CO₂-Kosten und
$v=2$ EUR/MWh gilt:

$$
\begin{aligned}
C_{\mathrm{full},t}&=K(f_t/0{,}60+v),\\
C_{\mathrm{min},t}&=0{,}30K(f_t/0{,}50+v),\\
c_t&=\frac{C_{\mathrm{full},t}-C_{\mathrm{min},t}}{K-0{,}30K},
\qquad B_t=C_{\mathrm{min},t}-c_t\,0{,}30K,\\
S_t&=C_{\mathrm{full},t}\cdot1\ \mathrm{Stunde}.
\end{aligned}
$$

Die affine Kostenkurve trifft damit beide vorgegebenen Lastpunkte. Der
Onlinekostenanteil $B_t$ wird aus diesen Punkten abgeleitet; er ist kein
zusätzlich geschätzter Fixkostenparameter. Kostenkoeffizienten und Startbeträge
sind wegen der Brennstoffpreise zeitabhängig. Die technischen Parameter und
die Startkostenregel werden nicht an die beobachtete Erzeugung angepasst.

Nicht enthalten sind Anfahrdauer, Rampen, Mindestlauf- und Mindeststillstandszeiten,
Heiß-/Warm-/Kaltstartunterschiede oder eine Optimierung von Handelspositionen.
Jede Anlage wird einzeln als Preisnehmer optimiert. Der Abschnitt der Vorlage
zur endogenen Preisbildung wird bislang nicht implementiert.

## Daten und empirische Bewertung

Optimiert werden je Anlage alle 8.784 zusammenhängenden UTC-Stunden des Jahres
2024. Es gibt keine Kalibrierung und keine Aufteilung in Trainings- und Testhalbjahr.

Verfügbare MW-Grenzen stammen aus normalisierten Ausfallmeldungen; ohne Meldung
wird Nennleistung angenommen. Ein binäres Unverfügbarkeitsflag wird nicht als
vollständiger Ausfall interpretiert. Redispatch wird nicht als Fahrbefehl modelliert.

Für die Bewertung werden Stunden mit Redispatch, Unverfügbarkeit, fehlender
Erzeugung oder unbekannten relevanten Kennzeichen ausgeschlossen. Zusätzlich
entfallen betroffene zusammenhängende beobachtete Onlineepisoden sowie die
ersten und letzten 24 Jahresstunden. Diese Ausschlüsse betreffen die
Fehlerberechnung; die Stunden bleiben im Optimierungshorizont enthalten.
Fehlende Erzeugung wird nicht durch null ersetzt, Erzeugung oberhalb der
gemeldeten Nennleistung nicht abgeschnitten.

Verglichen werden insbesondere Erzeugungs-MAE, RMSE, Bias, Onlinezustände,
Starts und Laufzeiten auf identischen Masken. Starts werden nur über direkt
benachbarte gültige Stunden gezählt; Lücken werden nicht überbrückt.

## Grundlegende Probleme und bisheriger Befund

**1. Mathematische Abgrenzung.** Die kontinuierliche Vorlage erlaubt
$x(t)\in[0,1]$ und diskutiert begrenzte Start-/Stoppgeschwindigkeiten. Das
empirische Modell verwendet binäre Zustände und sofortige Wechsel an
Stundengrenzen. Eine Äquivalenz dieser Probleme ist nicht nachgewiesen.
Die exakte Lösung des binären Modells bestätigt deshalb nicht automatisch
die kontinuierliche Herleitung oder deren Schaltbedingungen.

**2. Informationsannahme.** Das Modell kennt die gesamte Zukunft des Modelljahres.
Damit werden nachträglich optimale Fahrpläne bestimmt, keine Entscheidungen
unter dem damaligen Informationsstand prognostiziert. Fest vorgegebene
Parameter machen den Vergleich nicht zu einem Ex-ante-Prognosetest.

**3. Endogenität und Identifikation.** Strompreise und Kraftwerkseinsatz entstehen
im Markt gemeinsam. Die Preisnehmerannahme behandelt beobachtete Preise im
Modell als gegeben, löst diese empirische Endogenität aber nicht auf. Auch die
Ereignisausschlüsse können eine selektive Stichprobe erzeugen. Der Vergleich
identifiziert weder kausal den Startkosteneffekt noch die tatsächliche Höhe
von Startkosten. Insbesondere wäre ein Gegenfaktum mit veränderten Startkosten
bei festgehaltenen Preisen kein vollständiges Marktgleichgewicht.

**4. Vereinfachte Betriebsstruktur.** Gemeinsame relative Parameter führen bei
gleichen relativen Verfügbarkeitspfaden und Anfangszuständen zu gleichen
relativen Einsatzentscheidungen. Unterschiede zwischen Anlagen werden nur
begrenzt erfasst. Die affine Kostenkurve erzeugt zudem Lösungen an Lastgrenzen.
Die einheitliche Startkostenregel unterscheidet nicht zwischen einem Neustart
nach einer kurzen Pause und einem Start nach langem Stillstand.

**5. Abgrenzung von Modell und Beobachtung.** Physische Erzeugung ist nicht
unmittelbar mit einer Day-Ahead-Verkaufsentscheidung gleichzusetzen.
Intraday-Anpassungen und weitere betriebliche Entscheidungen fehlen.
Unvollständige Ausfallmeldungen sowie Kapazitäts- und Erzeugungsabgrenzungen
bleiben mögliche Fehlerquellen. Sie lassen sich aus dem Erzeugungsfehler allein
nicht identifizieren.

Im aktuellen Jahresvergleich verschlechtert das Modell mit Startkosten den
Erzeugungs-MAE bei allen sieben Anlagen. Über die gültigen Blockstunden
gewichtet steigt er von **139,5 auf 161,3 MW**. Rund **82 % des absoluten Fehlers**
des Startkostenmodells entstehen bei modelliertem ON und beobachtetem OFF.
Startzahlen liegen häufig näher an den Beobachtungen, während die Erzeugung
überschätzt wird. Weniger Starts bedeuten somit nicht automatisch besseren Fit.

Ein konkretes Beispiel ist Irsching 4 am 18. April: Die Anlage pausiert sechs
Stunden. Im Modell kostet das Durchfahren dieser Pause etwa **40 EUR/MW**,
der anschließende Neustart dagegen etwa **85 EUR/MW**. Deshalb fährt das Modell
weiter. Das erklärt einen Teil des Fehlermusters, belegt jedoch keine bestimmten
realen Startkosten. Eine separate Jahresrechnung mit Intradaypreisen beseitigt
das Problem ebenfalls nicht.

Die derzeit belastbare Interpretation lautet: Die Fallstudie prüft die
Erklärungskraft eines stark vereinfachten, vorausschauenden Einsatzmodells.
Die Ergebnisse zeigen Grenzen der konkreten Annahmen; sie widerlegen nicht
die ökonomische Bedeutung von Startkosten. Als gezielte Erweiterung bietet sich
eine unabhängig parametrisierte Unterscheidung der Startkosten nach
Stillstandsdauer an. Sie ist bisher vorgeschlagen, nicht implementiert.

---

Grundlagen: [theoretische Vorlage](../hamiltonian.txt),
[dokumentierte Modelllogik](optimierungslogik.md),
[Konfiguration](parameters_2024.json),
[Jahresergebnisse](results/fixed_parameters_2024/report.md),
[weiterführende Fehleranalyse](modellanalyse_2024.md).
