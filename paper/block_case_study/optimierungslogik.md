# Optimierungslogik der Blockfallstudie 2024

**Aktueller Ansatz:** Für alle sieben Anlagen gelten gemeinsam vorgegebene
technische Parameter. Zwei Modelle werden über das gesamte Jahr 2024 bewertet.
Sie unterscheiden sich ausschließlich durch Startkosten. Es findet keine
Kalibrierung an beobachteter Erzeugung statt.

## 1. Fragestellung und Vergleich

Das Modell entscheidet stündlich, ob ein einzelner Gaskraftwerksblock startet,
weiterläuft, abgeschaltet wird oder ausgeschaltet bleibt. Bei laufendem Betrieb
bestimmt es die Erzeugungsleistung. Alle Anlagen erhalten dieselben Marktpreise,
beeinflussen diese im Modell aber nicht. ParFUM wird nicht verwendet.

Modell 1 hat keine Startkosten. Modell 2 trägt beim Start die Kosten einer Stunde
Volllastbetrieb. Ein Abschalten kann dadurch einen späteren Neustart verteuern.
Es kann sich lohnen, eine kurze Verlustphase zu durchfahren. Umgekehrt kann ein
kurzes profitables Zeitfenster zu wenig erlösen, um einen Start zu rechtfertigen.

Der Vergleich untersucht, ob diese zusätzliche Dynamik die beobachtete
Erzeugung, Onlinezustände, Starts und Laufzeiten besser erklärt. Die beiden
Varianten verwenden identische übrige Parameter und identische Bewertungsstunden.

## 2. Fest vorgegebene technische Parameter

| Größe | Vorgabe |
|---|---|
| Wirkungsgrad bei Volllast | 60 % |
| Mindestleistung / MSO | 30 % der installierten Leistung |
| Wirkungsgrad bei Mindestleistung | 50 % |
| Variable Betriebs- und Wartungskosten | 2 EUR/MWh |
| Startkosten ohne Startkostenmodell | 0 |
| Startkosten im dynamischen Modell | Kosten einer Stunde Volllast |

Die installierten Leistungen entsprechen den Kapazitätsangaben für 2024:

| Anlage | Installierte Leistung K (MW) | Mindestleistung (MW) |
|---|---:|---:|
| Irsching 4 | 576 | 172,80 |
| Irsching 5 | 846 | 253,80 |
| Herdecke 6 | 424 | 127,20 |
| Hamm-Uentrop 10 | 425 | 127,50 |
| Hamm-Uentrop 20 | 425 | 127,50 |
| Knapsack 1 | 784 | 235,20 |
| Knapsack 2 | 426 | 127,80 |

Die früheren individuellen Wirkungsgrad- und Mindestlastschätzungen werden im
aktuellen Vergleich nicht verwendet. Konfiguration: `parameters_2024.json`.

## 3. Von Wirkungsgraden zu einer affinen Kostenkurve

Sei $f_t$ der thermische Gaspreis einschließlich CO₂-Kosten in EUR/MWh_th und
$v = 2$ EUR/MWh_el. Die Betriebskosten bei den beiden vorgegebenen Lastpunkten sind:

$$
C_{\mathrm{full},t} = K \left(\frac{f_t}{0{,}60} + v\right) \quad [\mathrm{EUR/h}]
$$

$$
C_{\mathrm{min},t} = (0{,}30K) \left(\frac{f_t}{0{,}50} + v\right) \quad [\mathrm{EUR/h}]
$$

Zwischen diesen Punkten wird eine affine Kostenfunktion verwendet:

$$
C_t(q_t, x_t) = c_t q_t + B_t x_t
$$

$$
c_t = \frac{C_{\mathrm{full},t} - C_{\mathrm{min},t}}{K - P_{\mathrm{min}}}
\quad [\mathrm{EUR/MWh}]
$$

$$
B_t = C_{\mathrm{min},t} - c_t P_{\mathrm{min}}
\quad [\mathrm{EUR/h}]
$$

Damit werden die Kosten bei Mindest- und Volllast exakt getroffen. $B_t$ ist der
Kostenanteil je Online-Stunde; $c_t$ beschreibt den zusätzlichen Aufwand je MWh.
Die beiden Wirkungsgrade werden nicht nochmals als zusätzliche Aufschläge
angewendet. Die effektive Effizienz zwischen den Lastpunkten folgt aus dieser
Kostenkurve; sie wird nicht einfach linear zwischen 50 und 60 % interpoliert.

Beispiel mit $K = 100$ MW und $f_t = 30$ EUR/MWh_th: Volllast kostet 5.200 EUR/h,
Mindestlast 1.860 EUR/h. Daraus folgen $c_t = 47{,}7143$ EUR/MWh und
$B_t = 428{,}5714$ EUR/h. Bei 30 MW entstehen wieder genau 1.860 EUR/h.

## 4. Startkosten als eine Volllaststunde

Im Modell mit Startkosten gilt:

$$
S_t = C_{\mathrm{full},t} \cdot 1\ \mathrm{Stunde}
$$

$$
S_t = K \left(\frac{f_t}{0{,}60} + 2\ \mathrm{EUR/MWh}\right)
\cdot 1\ \mathrm{Stunde} \quad [\mathrm{EUR/Start}]
$$

Dieser Betrag wird **einmal beim Übergang von OFF nach ON** zusätzlich zu den
laufenden Betriebskosten berechnet. Er ersetzt die Kosten der ersten
Produktionsstunde nicht. Im Zahlenbeispiel fallen 5.200 EUR pro Start an.

Die Regel ist vorgegeben; der Eurobetrag ändert sich mit den Gas-/CO₂-Kosten
der jeweiligen Startstunde. Es wird kein Preisjahresmittel zur Festlegung
eines konstanten $S$ verwendet. Ebenso wenig wird $S$ an Erzeugung angepasst.
Der Betrag bezieht sich auf die installierte Leistung, auch wenn in der
Startstunde eine Teilverfügbarkeit vorliegt. Die vorgegebene Stunde bleibt
eine Stunde, auch bei einem hypothetischen kürzeren Modellzeitschritt.

Die stündlichen Beträge vor einem möglichen Start sind in
`cost_inputs_2024.csv` und `dispatch_2024.csv` nachvollziehbar. Tatsächlich
angefallene Startkosten stehen in `startup_cost_eur`; außerhalb von Starts null.

## 5. Optimierungsproblem

Für einen Block seien $x_t \in \{0,1\}$ der Onlinezustand, $q_t$ die Leistung,
$A_t$ die verfügbare Leistung und $y_t = \max(x_t - x_{t-1}, 0)$ der Startindikator.

$$
\max \sum_t \left\{ [(p_t - c_t) q_t - B_t x_t] \Delta t - S_t y_t \right\}
 + \operatorname{Restwert}(x_T)
$$

$$
P_{\min} x_t \leq q_t \leq A_t x_t
$$

$$
0 \leq A_t \leq K
$$

$$
P_{\min} = 0{,}30K
$$

$$
x_t \in \{0,1\}, \qquad \Delta t = 1\ \mathrm{Stunde}
$$

Wenn $A_t$ unter $P_{\min}$ liegt, ist ON nicht zulässig. Bei einem Vollausfall gilt
deshalb $q_t = x_t = 0$. Nach erneuter Verfügbarkeit kann ein neuer Start nötig sein.

Modell 1 setzt $S_t = 0$. Ohne weitere zeitliche Restriktionen lassen sich seine
Stunden wirtschaftlich unabhängig entscheiden. Modell 2 berücksichtigt die
Kopplung über Startkosten. Abschaltkosten sind nicht enthalten.

## 6. Bezug zur Hamiltonian-Darstellung

Die Vorlage `paper/hamiltonian.txt` beschreibt einen kontinuierlichen Zustand
$x(t)$, den relativen Output $o(t)$ und Start-/Stoppkontrollen mit
$\frac{dx}{dt} = u_S - u_D$. Der Hamiltonian verbindet laufenden Gewinn mit dem Wert
zukünftiger Zustandsänderungen.

Die Fallstudie verwendet die korrespondierende zeitdiskrete Einsatzentscheidung
mit binärem Onlinezustand. Bei $q_t = K o_t$, $\alpha = P_{\min}/K = 0{,}30$,
$b_t = B_t/K$ und $s_t = S_t/K$ lautet der auf $K$ normierte Gewinn:

$$
[(p_t - c_t) o_t - b_t x_t] \Delta t - s_t y_t
$$

Die Kostenkoeffizienten und Startkosten sind hier wegen der beobachteten
Brennstoff-/CO₂-Preise zeitabhängig. Der Solver löst **nicht unmittelbar** die
kontinuierliche Zustandsrelaxation oder ein Problem mit endlicher Startgeschwindigkeit $M$.
Binäre Starts erfolgen an Stundengrenzen. Diese Modellwahl muss im Paper
von einer exakten numerischen Lösung der kontinuierlichen Vorlage unterschieden werden.

## 7. Exakte dynamische Programmierung

Bei gegebenem Onlinezustand sind die Kosten affin in der Leistung. Ein Optimum
liegt deshalb an einer Leistungsgrenze. Pro Stunde genügt die Prüfung von:

1. OFF: $q_t = 0$.
2. ON bei Mindestlast: $q_t = P_{\min}$.
3. ON an der verfügbaren Obergrenze: $q_t = A_t$.

ON-Aktionen sind bei $A_t < P_{\min}$ unzulässig. Für den Zustand $s$ vor Stunde $t$
lautet die Rekursion:

$$
V_t(s) = \max_a \left\{
[(p_t-c_t) q_t(a) - B_t x_t(a)] \Delta t
 - S_t \mathbf{1}_{[s=0\ \mathrm{und}\ x_t(a)=1]}
 + V_{t+1}(x_t(a))
\right\}
$$

Die Wertfunktionen werden rückwärts berechnet; die optimale Einsatzfolge wird
anschließend vorwärts rekonstruiert. Das ist global optimal für das formulierte
binäre Problem. Bei gleichen Werten wird der bisherige Zustand bevorzugt.

Der Wertunterschied zwischen vorherigem ON und OFF beschreibt einen diskreten
Zustandsvorteil. Er ist nicht ohne zusätzliche Herleitung mit der kontinuierlichen
Kostatenvariable $\lambda$ gleichzusetzen. Die zeitabhängigen Startkosten werden
mit $S_t$ in genau der Stunde bewertet, in der der Start stattfindet.

## 8. Gesamtes Jahr, Anfang und Ende

Alle 8.784 UTC-Stunden des Schaltjahres 2024 bilden **einen** Horizont je Anlage.
Es gibt weder Training noch Testhalbjahr, keinen Zustandstransfer Ende Juni
und keine Optimierungsunterbrechung zur Jahresmitte.

Beide Modelle starten mit dem vorgegebenen Zustand OFF. Ein Start in der
ersten Stunde wird entsprechend berechnet. Der Restwert am Jahresende beträgt
für beide Endzustände null. Der Block muss nach der letzten Stunde nicht
künstlich abgeschaltet werden. Randentscheidungen können durch diese
Anfangs- und Endannahmen beeinflusst werden.

Die vollständigen realisierten Preise und Verfügbarkeiten des Jahres werden
als bekannt behandelt. **Ex ante vorgegebene Parameter machen diesen Vergleich
nicht zu einem Ex-ante-Prognosetest.** Die Einsatzfolgen bleiben Ex-post-Benchmarks.

## 9. Redispatch, Unverfügbarkeit und Datenlücken

Technische MW-Grenzen stammen aus den separat vorhandenen normalisierten
Ausfallintervallen. Bei Überlappung gilt die kleinste verfügbare Leistung,
bei einem Teilstundenereignis konservativ die gesamte Stunde. Ohne Meldung
wird vorläufig Nennleistung angenommen. Ein binäres `unavailability` liefert
keine MW-Grenze und wird nicht pauschal zu einem Vollausfall.

Redispatch wird nicht als Fahrbefehl in den Optimierer eingebaut. Für die
Bewertung werden Redispatch, Unverfügbarkeit laut CSV oder Ausfallintervallen,
unbekannte Ereignisflags und fehlende beobachtete Zustände ausgeschlossen.
Ganze zusammenhängende beobachtete Onlineepisoden mit solchen Eingriffen
werden ebenfalls nicht bewertet. Die Maske wird einmal über das Jahr gebildet.

Zusätzlich werden die ersten und letzten 24 Stunden des Jahres nicht bewertet.
An der Jahresmitte gibt es keinen solchen Ausschluss. Alle Stunden bleiben
im Optimierungshorizont; Lücken werden nicht zusammengedrückt. Fehlende
Erzeugung bleibt unbekannt. Onlinezustände werden ab 2 MW erkannt; laufende
Zustände bleiben bei positiver Erzeugung online, null bedeutet OFF. Nach einer
Lücke bleibt ein positiver Wert unter 2 MW zunächst uneindeutig.

Erzeugung oberhalb der Nennleistung wird dokumentiert und im Hauptfehlermaß
nicht begrenzt oder entfernt. Ergänzende Diagnostiken verwenden nur stundenweise
Ereignisausschlüsse oder entfernen zusätzlich Kapazitätsüberschreitungen.
Keine dieser Diagnostiken verändert die festgelegten Parameter.

## 10. Kennzahlen und Interpretation

Beide Varianten werden auf genau derselben primären Maske anhand von
Erzeugungs-MAE, RMSE und Bias, Onlineklassifikation, Starts, Abschaltungen und
Laufzeiten verglichen. Starts zählen nur bei zwei direkt benachbarten gültigen
Stunden; Laufzeiten nur bei vollständig beobachteten Episodengrenzen.
Modelljahressummen sind gesondert gespeichert und nicht mit diesen maskierten
empirischen Kennzahlen gleichzusetzen.

Finanzielle Vergleiche werden auf **ein MW installierte Leistung** normiert:
$\Pi/K$ in EUR/MW über den jeweils genannten Zeitraum, Startkosten als $S_t/K$
in EUR/MW je Start. Der Nenner ist immer die installierte Leistung, auch bei
Teilverfügbarkeit. Diese Größe ist nicht EUR/MWh erzeugter Energie. In den
CSV-Dateien bleiben absolute Eurobeträge zur Nachrechnung erhalten; zusätzlich
stehen dort `profit_eur_per_mw_capacity` und in den Jahressummen
`operating_horizon_profit_eur_per_mw_capacity`. Wertfunktionen werden ebenfalls
je MW ausgegeben. Die Normierung ändert keine Einsatzentscheidung.

Diese Gewinne sind operative Modelldeckungsbeiträge, keine beobachteten
Unternehmensgewinne. Die Zielfunktionswerte der beiden Varianten enthalten
unterschiedliche Startkosten; ihr Abstand ist daher kein wirtschaftlicher
Vorteil einer Fahrweise unter identischen tatsächlichen Kosten.

Ein Modell kann die Zahl der Starts besser treffen und zugleich größere
Erzeugungsfehler aufweisen. Deshalb wird die Performance anhand mehrerer
Kennzahlen beschrieben und nicht auf einen einzigen positiven Befund reduziert.

Die Preisnehmerannahme löst die gemeinsame Bestimmung von Preis und Erzeugung
nicht auf. Eingriffe und Ausfälle auszuschließen kann eine selektive Stichprobe
erzeugen; es ist kein Instrumentvariablenansatz und kein kausaler Nachweis
realer Startkosten. Rampen, Mindestlauf-/Stillstandszeiten, Prognosefehler und
Warm-/Kaltstartunterschiede fehlen weiterhin. Kapazitätsabweichungen und die
Abgrenzung von Erzeugung und Ausfallmeldungen bleiben Datenfragen.

## 11. Umsetzung und Ergebnisse

| Datei | Aufgabe |
|---|---|
| `parameters_2024.json` | Gemeinsame Vorgaben und installierte Leistungen |
| `fixed_parameters.py` | Abgeleitete Mindestleistungen und Startkostenregel |
| `optimization.py` | Affine Betriebskosten und exakte Optimierung mit $S_t$ |
| `availability.py` | Technische Grenzen aus Ausfallintervallen |
| `observations.py`, `evaluation.py` | Datenimport, Bewertungsmasken und Kennzahlen |
| `run_case_study_2024.py` | Jahresvergleich ohne Kalibrierung |
| `plot_case_study_2024.py` | Diagramm des Jahresvergleichs |

Der aktuelle Ergebnisbericht liegt unter `results/fixed_parameters_2024/report.md`.
Der frühere Ansatz mit individuellen Parametern und Halbjahreskalibrierung
bleibt separat unter `results/empirical_2024/` dokumentiert. Seine Zahlen
verwenden andere technische Annahmen und Bewertungsfenster.
