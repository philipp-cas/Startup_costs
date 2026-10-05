# Warum der feste Parametersatz die Erzeugung 2024 schlecht trifft

Der nächste gezielte Modellversuch sollte **Startkosten nach der vorangegangenen
Stillstandsdauer unterscheiden**. Die bisherige Regel macht auch einen Neustart
nach wenigen Stunden teuer und erzeugt dadurch Betriebsphasen, in denen die
Anlagen tatsächlich pausieren. Das ist eine überprüfbare Erklärung für einen
Teil der zusätzlichen Fehler durch Startkosten. Es erklärt noch nicht die
gesamte Überschätzung der Erzeugung, die schon ohne Startkosten besteht.

Grundlage sind alle sieben Anlagen und das gesamte Jahr 2024. Die bisherigen
Bewertungsmasken einschließlich Redispatch-/Unverfügbarkeitsausschlüssen bleiben
unverändert. Keine Parameter wurden nachgeschätzt. Fehlende Erzeugungswerte
bleiben fehlend; beobachtete Nullen werden als Nullen behandelt.

## 1. Zwei verschiedene Probleme

Über alle bewerteten Blockstunden beträgt der gewichtete Erzeugungs-MAE
139,51 MW ohne Startkosten und 161,29 MW mit Startkosten. Rund 78,2 % bzw.
82,0 % der absoluten Erzeugungsfehler entstehen in Stunden, in denen das Modell
ON und die Beobachtung OFF ist. Diese Anteile sind Fehlerbeiträge, nicht Anteile
aller Stunden. Eine feinere Teillastkurve allein würde das Grundproblem daher
nicht beheben.

Bereits das Modell ohne Startkosten produziert zu häufig. Die Startkosten
reduzieren zwar die Zahl der Starts, verbinden aber zusätzliche Stunden zu
längeren Betriebsphasen. Bei Irsching 4 liegen 142 beobachtete Starts den
344 Starts ohne und 100 Starts mit Startkosten gegenüber; bei Irsching 5 sind
es 81 gegenüber 235 bzw. 54. Das Modell mit Startkosten unterschätzt hier
bereits die Anzahl der Starts. Eine nähere Gesamtzahl ist außerdem noch kein
Nachweis, dass die Startzeitpunkte stimmen.

## 2. Was gemeinsame Parameter strukturell bedeuten

Bei relativer Leistung $o_t=q_t/K$, $b_t=B_t/K$ und $s_t=S_t/K$ lautet die
normierte Zielfunktion:

$$
\max \sum_t \left\{[(p_t-c_t)o_t-b_t x_t]\Delta t-s_t y_t\right\}.
$$

Die installierte Leistung kürzt sich aus der Entscheidung heraus. Bei gleichen
relativen Verfügbarkeiten über den ganzen Horizont, Anfangszuständen und
technischen Parametern treffen unterschiedlich große Anlagen deshalb dieselben
relativen Entscheidungen, abgesehen von numerischen Gleichständen. Unterschiedliche
Ausfallpfade können auch umliegende Stunden beeinflussen.

Für Irsching 4 und 5 gibt es **3.224 gemeinsam gültige Stunden**. Darin ist
Irsching 4 in 844 Stunden ON, Irsching 5 in 690 Stunden; in 310 Stunden unterscheiden
sich ihre beobachteten Onlinezustände. Die anlagenspezifischen Eingaben des
Modells bestehen bislang im Wesentlichen aus Kapazität und Ausfallpfad. Die
gemeinsamen Vorgaben bilden deshalb nur einen begrenzten Teil dieser Unterschiede ab.

Bei voller Verfügbarkeit und ohne Startkosten liegt die Einschaltschwelle bei
$p_t>f_t/0{,}60+2$. Die beiden Lastpunkte der affinen Kostenkurve ändern diese
Volllastschwelle nicht. Online liegt ein Optimum an Mindestlast oder verfügbarer
Obergrenze; beliebige beobachtete Teillasten werden damit nicht abgebildet.

Die Annahme von 60 % ist für Irsching als Auslegungswert plausibel: Uniper nennt
60,4 % für Block 4 und 59,7 % für Block 5 bereits in seiner Mitteilung von 2020.
Das belegt keine konstante betriebliche Effizienz jeder Stunde, spricht aber
gegen eine große pauschale Absenkung allein zur Verbesserung des Fits.
[Uniper, Rückkehr von Irsching 4 und 5 in den Markt, 2020](https://www.uniper.energy/news/uniper-and-co-shareholder-decide-to-return-irsching-4-and-5-gas-power-plants-to-the-market).

## 3. Intradaypreise: informative Diagnose, keine einfache Lösung

Im vorhandenen Efemod-Parquetexport sind `id1_mean` und `id1_min` für alle
8.784 Stunden 2024 vollständig. Der Importcode bildet `id1_mean` als
arithmetisches Stundenmittel aus der Quelle `id1_price_utc.xlsx`; `id1_min` ist
das Minimum innerhalb der Stunde. Für die Sensitivität wird ausschließlich
`id1_mean` verwendet, ohne preisabhängige Auswahl zwischen DA und ID1.

Für das identische hypothetische Volllastfenster am **17.04.2024, 15–21 Uhr UTC**
ergeben sich bei beiden Irsching-Blöcken dieselben Werte je installierter MW:

| Größe für die sieben Stunden | Day-Ahead | ID1-Stundenmittel |
|---|---:|---:|
| Deckungsbeitrag vor einem Start (EUR/MW) | 267,90 | 97,28 |
| Einmalige Startkosten (EUR/MW) | 82,96 | 82,96 |
| Deckungsbeitrag nach einem Start (EUR/MW) | **184,94** | **14,33** |

Beide Anlagen erzeugen im gesamten Fenster null; die Stunden sind gültig und
haben keine Redispatch-/Unverfügbarkeitskennzeichen. Die Rechnung bewertet genau
denselben siebenstündigen Volllastfahrplan. Sie ist keine erneute Optimierung
dieses Fensters und berücksichtigt weder reale Handelspositionen noch Anfahrdauer.
Der Intradaywert bleibt positiv und erklärt den Stillstand somit nicht vollständig.

Der Unterschied der Märkte ist wirtschaftlich relevant: EPEX beschreibt
Intradayhandel als Möglichkeit, Positionen nahe der Lieferung anzupassen.
[EPEX SPOT, Trading Brochure](https://www.epexspot.com/sites/default/files/2022-05/22-05-23_TradingBrochure.pdf).
Als eigene Modellableitung: Bei feststehendem DA-Verkauf $a_t$ und späterem
Ausgleich der Differenz zur physischen Erzeugung lautet der Erlös
$p_t^{DA}a_t+p_t^{ID}(q_t-a_t)$. Für die spätere Erzeugungsentscheidung ist dann
der ID-Preis relevant, sofern die Handels- und technischen Annahmen dieser
vereinfachten Rechnung gelten. Ein profitabler DA-Verkauf erzwingt daher nicht
automatisch entsprechende physische Produktion.

Der vollständige Jahresversuch zeigt aber **keine allgemeine Verbesserung**:

| Anlage | MAE DA ohne S | MAE DA mit S | MAE ID1 ohne S | MAE ID1 mit S |
|---|---:|---:|---:|---:|
| Irsching 4 | 113,58 | 120,66 | 144,77 | 149,56 |
| Irsching 5 | 195,00 | 221,93 | 224,85 | 245,83 |
| Herdecke 6 | 116,75 | 138,99 | 126,29 | 133,57 |
| Hamm-Uentrop 10 | 125,39 | 158,59 | 124,63 | 136,22 |
| Hamm-Uentrop 20 | 131,11 | 155,33 | 131,72 | 138,14 |
| Knapsack 1 | 230,97 | 264,50 | 238,94 | 260,56 |
| Knapsack 2 | 108,63 | 129,93 | 108,83 | 116,13 |

Alle MAE-Werte in MW, jeweils dieselben Bewertungsstunden innerhalb einer Anlage.
Gewichtet über alle gültigen Blockstunden: DA 139,51/161,29 MW, ID1
152,16/162,30 MW ohne/mit Startkosten. Insbesondere Irsching wird schlechter.

Die ID1-Rechnung kennt den gesamten realisierten Preisverlauf. Sie ist eine
nachträgliche Sensitivität, kein historisch ausführbarer Handelsalgorithmus.
Ein späterer Einsatztest mit mehreren Entscheidungsstufen müsste verfügbare
Informationen, Prognosen und bereits getroffene Verpflichtungen berücksichtigen.

![Preise und normierte Erzeugung](results/model_diagnostics_2024/irsching_april_2024.png)

## 4. Kurze Betriebspausen legen einen konkreten Startkostenmechanismus offen

Untersucht werden vollständig beobachtete OFF-Pausen, deren Stunden und beide
angrenzenden ON-Stunden die unveränderte Hauptmaske erfüllen. Für die folgende
Tabelle werden Pausen bis zwölf Stunden betrachtet. Eine überbrückte Pause
bedeutet: Das DA-Modell mit S bleibt über die gesamte Pause einschließlich
beider Grenzen ON, während das Modell ohne S mindestens eine OFF-Stunde vorsieht.

| Anlage | Beobachtete gültige Pausen bis 12 h | Davon überbrückt | Überbrückte Stunden |
|---|---:|---:|---:|
| Irsching 4 | 49 | 28 | 152 |
| Irsching 5 | 26 | 22 | 116 |
| Herdecke 6 | 47 | 28 | 161 |
| Hamm-Uentrop 10 | 4 | 4 | 21 |
| Hamm-Uentrop 20 | 16 | 12 | 71 |
| Knapsack 1 | 27 | 20 | 108 |
| Knapsack 2 | 77 | 44 | 233 |

**Beispiel Irsching 4, 18.04.2024, 09–14 Uhr UTC:** Die beobachtete Anlage
pausiert sechs Stunden. Das günstigste Durchfahren unter den Modellannahmen
verursacht einen operativen Verlust von **40,11 EUR/MW**. Der Neustart um
15 Uhr kostet dagegen **85,07 EUR/MW**. Bei ON an beiden Rändern spart das
Durchfahren gegenüber dieser Pause mit anschließendem Neustart damit
44,96 EUR/MW. Die Modellentscheidung ist für diese Annahmen wirtschaftlich
nachvollziehbar, obwohl sie die Beobachtung verfehlt.

Allgemein ist der Verlust des günstigsten zulässigen Onlinefahrplans in einer
Pause $G$:

$$
L_G=-\sum_{t\in G}\max_{o\in\{0{,}30,A_t/K\}}
\{(p_t-c_t)o-b_t\}\Delta t.
$$

Bei vorgegebenen ON-Randzuständen ist Durchfahren attraktiver, wenn
$L_G<s_{\mathrm{Neustart}}$. Über die ausgewählten überbrückten Pausen beträgt
der Median von $L_G$ bei Irsching 4 rund 39 EUR/MW gegenüber einem Median der
Neustartkosten von 90 EUR/MW; bei Irsching 5 rund 29 gegenüber 95 EUR/MW.

Die Grenze dieser Erklärung ist wesentlich: Die 152 bzw. 116 Stunden machen
nur rund 14 % bzw. 11 % der 1.101 bzw. 1.051 falschen ON-Stunden des jeweiligen
DA-Startkostenmodells aus. Die Pausenregel ist gezielt verbesserbar, aber nicht
die alleinige Ursache der Jahresfehler.

## 5. Ein gezielter nächster Modellschritt

**Zuerst eine separate Erweiterung um die Stillstandsdauer entwickeln.**
Der bisherige Parametersatz bleibt der dokumentierte Referenzfall. Der
Zustand des erweiterten Modells enthält zusätzlich zur Onlineinformation die
Dauer $d_t$ des bisherigen Stillstands. Die Startkosten werden beispielsweise
als

$$
s_t(d_t)=\left(\frac{f_t}{0{,}60}+2\right)h(d_t)
$$

mit einer vorgegebenen, nach Stillstandsdauer gestaffelten Zahl äquivalenter
Volllaststunden $h(d_t)$ beschrieben. Bisher gilt überall $h=1$ Stunde.
Heiß-/Warm-/Kaltstart unterscheiden sich dann gezielt, während die vorgegebenen
Wirkungsgrade und die Mindestlast erhalten bleiben. Die bisherige eine Stunde
wird nicht ohne Begründung als gemessener Kaltstartwert umgedeutet.

Die technische Motivation ist unabhängig von dieser Stichprobe: Die
Cycling-Studie von Kumar et al. unterscheidet Startarten und beschreibt den
thermischen Zustand der GuD-Komponenten als relevantes Merkmal. Sie liefert
keine unmittelbar übertragbaren Messwerte für unsere sieben Anlagen.
[Kumar et al., Power Plant Cycling Costs, 2012](https://www.nrel.gov/docs/fy12osti/55433.pdf).

Die konkreten Schwellen und Kosten sollen aus technischen Quellen oder
transparent vorab festgelegten Sensitivitäten kommen. Sie aus den obigen
Pausenkosten passend zu machen, wäre eine Kalibrierung an 2024. Insbesondere
sind 40,11 EUR/MW im Beispiel **keine Schätzung realer Startkosten**.

Günstigere kurze Wiederanfahrten können unnötiges Durchfahren reduzieren.
Das kann gleichzeitig mehr Starts und zusätzliche Fehlstarts erzeugen; eine
Verbesserung des Jahres-MAE ist daher zu testen und nicht vorwegzunehmen.
Bewertet werden weiterhin das ganze Jahr, alle sieben Anlagen, dieselben
Masken sowie MAE, falsche ON-Stunden und Startzeitpunkte. Die Auswahl des
Erweiterungsversuchs nach Einsicht in 2024 ist als nachträgliche Modellentwicklung
offenzulegen; 2024 wird dadurch nicht zu einem unangetasteten Prognosetest.

Anfahrdauer und Rampen wären anschließend technisch verwandte Erweiterungen.
Längere Mindestlaufzeiten sind als erster Versuch weniger gezielt, weil das
gegenwärtige Modell bereits zu viele Stunden weiterläuft. Die anlagenspezifischen
Unterschiede und die verbleibenden langen Stillstände bleiben eine eigene
Erklärungsaufgabe. Allein anhand positiver modellierter Margen darf keine
zusätzliche Unverfügbarkeit konstruiert und weggefiltert werden.

## 6. Endogenität und Aussage des Papers

Fest vorgegebene Parameter vermeiden, dass derselbe Jahresverlauf sowohl zur
Parameteranpassung als auch zur Gütebewertung verwendet wird. Sie machen die
beobachteten Preise aber nicht exogen. Erzeugung und Preise entstehen gemeinsam;
das gilt auch für Intraday. Die bestehende Auswahl störungsfreier Stunden kann
zusätzlich selektiv sein.

Die tragfähige Aussage bleibt deshalb: **Wie gut erklären zwei bedingte
Einsatzmodelle mit vorgegebenen Annahmen beobachtete Erzeugung?** Eine bessere
Güte identifiziert weder kausal die Wirkung realer Startkosten noch deren Höhe.
Ein kausaler Preis- oder Startkosteneffekt würde eine zusätzliche, eigenständig
begründete Identifikationsstrategie benötigen. Ein Preisreihenwechsel oder das
Anpassen von Kosten ersetzt diese nicht.

## 7. Umsetzung und Nachrechnung

`optimization.py` gibt operative Deckungsbeiträge und Wertfunktionen zusätzlich
in EUR/MW installierter Leistung aus. Die Referenzberichte und die numerische
Benchmarkausgabe verwenden diese Normierung. Absolute Eurobeträge bleiben als
Rechengrößen erhalten; Einsatz, technische Parameter und Masken ändern sich nicht.

`analyze_model_2024.py` reproduziert den Jahresvergleich DA/ID1, die Fehlerzerlegung,
identischen OFF-Fenster, vollständigen Betriebspausen und die Irsching-Abbildung.
Er liest die gespeicherte Konfiguration und die unveränderten Masken des
Referenzlaufs. Ergebnisse liegen separat unter `results/model_diagnostics_2024/`:

| Datei | Inhalt |
|---|---|
| `price_sensitivity_metrics.csv` | Alle Kennzahlen für beide Preise und beide Startkostenvarianten |
| `price_sensitivity_comparison.csv` | Vergleich je Anlage |
| `error_decomposition.csv` | Fehler nach beobachtetem/modelliertem Onlinezustand |
| `observed_off_windows.csv` | Gleiche DA-positive OFF-Fenster zu beiden Preisen, EUR/MW |
| `observed_operating_pauses.csv` | Vollständige Pausen, Verluste des Durchfahrens und Neustartkosten, EUR/MW |
| `matched_irsching_hours.json` | Vergleich der Anlagen auf gemeinsam gültigen Stunden |
| `irsching_april_2024.csv`, `.png`, `.pdf` | Beispielzeitraum, Tabelle und Abbildungen |
| `id1_dispatch_2024.csv`, `prices_2024.csv` | Vollständige alternative Modellfahrpläne und Preisinputs |
| `diagnostic_manifest.json` | Eingaben, Quellenprüfsummen und Grenzen des Versuchs |

Die Erweiterung um stillstandsabhängige Startkosten ist hier begründet und
formuliert, aber noch nicht im Optimierer implementiert.
