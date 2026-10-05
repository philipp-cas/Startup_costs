# Optimierungsproblem und Änderungen gegenüber v2

Die vollständige aktuelle Beschreibung steht in `optimierungslogik.md`.
Der Solver löst den zeitdiskreten binären Kraftwerkseinsatz bei bekannten
Preisen und Verfügbarkeiten exakt. Er bestimmt kein Marktgleichgewicht.

## Zielfunktion und Grenzen

```text
max sum_t { [(p_t - c_t) q_t - B_t x_t] Δt - S_t y_t } + terminal_value(x_T)

x_t ∈ {0,1}
y_t = max(x_t - x_(t-1), 0)
P_min x_t <= q_t <= A_t x_t
0 <= A_t <= K
```

Bei A_t < P_min muss die Anlage OFF sein. Wegen der affinen Kosten genügt die
Prüfung von OFF, ON bei Mindestlast und ON an der verfügbaren Obergrenze.

Die exakte Rückwärtsrekursion lautet:

```text
V_t(s) = max_a { operating_profit_t(a)
                - S_t * 1[s=0 und a ist online]
                + V_(t+1)(online(a)) }
```

Anschließend wird die optimale Einsatzfolge vorwärts rekonstruiert. Damit
werden Gewinnphasen einschließlich dazwischenliegender Verluste gemeinsam
bewertet, statt wie in der alten v2 jeden Gewinnblock separat zu prüfen.

## Aktuelle Kostenparameter

Alle Anlagen verwenden eta_full = 0,60, P_min = 0,30 K, eta_min = 0,50 und
variable Betriebskosten v = 2 EUR/MWh. Bei thermischen Gas-/CO₂-Kosten f_t:

```text
C_full,t = K * (f_t / eta_full + v)
C_min,t = P_min * (f_t / eta_min + v)
c_t = (C_full,t - C_min,t) / (K - P_min)
B_t = C_min,t - c_t * P_min
S_t = C_full,t * 1 Stunde
```

S_t ist ein zusätzlicher Betrag beim Start zu den Preisen dieser Startstunde.
Er hängt von installierter Leistung ab, nicht von vorübergehender Verfügbarkeit.
Eine vorgegebene Volllaststunde wird nicht auf die Länge eines kürzeren
Modellzeitschritts skaliert. Laufende Kosten werden dagegen mit Δt multipliziert.

`optimize_dispatch` akzeptiert für `startup_cost_eur_per_mw` einen Skalar oder
eine exakt zum Preisindex passende Series. Fehlende, negative oder nicht
endliche Startkosten werden abgelehnt. `dispatch` enthält für jede Stunde
den möglichen Startbetrag und die tatsächlich gezahlten Startkosten.
Bei einer zeitabhängigen Reihe meldet `summary` Min./Mittel/Max. und keinen
irreführenden einzelnen konstanten Startkostenwert.

## Jahresvergleich

`run_case_study_2024.py` vergleicht S_t = 0 mit der vorgegebenen Kostenregel
über einen zusammenhängenden Horizont von 8.784 Stunden je Anlage. Keine
Kalibrierung und keine Aufteilung zur Jahresmitte. Anfang OFF, Endrestwerte null.
Beide Varianten nutzen identische Bewertungsmasken. Die ersten und letzten
24 Stunden des Jahres werden nicht bewertet, bleiben aber im Optimierungshorizont.

Ausfallintervalle liefern MW-Grenzen. Redispatch und Ausfallflags begrenzen
die Bewertungsstichprobe; ein binäres Ausfallflag ist kein automatischer
Vollausfall. Datenlücken werden nicht aufgefüllt oder überbrückt. Starts zählen
in der Bewertung nur bei benachbarten gültigen Stunden, Laufzeiten nur bei
beobachteten Episodengrenzen.

## Verbindung zur Theorie und Grenzen

Mit q_t = K o_t, alpha = P_min/K, b_t = B_t/K und s_t = S_t/K ergibt sich der
normalisierte Gewinn `[(p_t-c_t)o_t-b_t x_t] Δt-s_t y_t` entsprechend der
ökonomischen Struktur in `paper/hamiltonian.txt`. Die Fallstudie verwendet
binäre diskrete Zustände; sie löst nicht unmittelbar die kontinuierliche
Relaxation oder Start-/Stoppraten mit endlichem M. Die diskrete Wertdifferenz
ist nicht ohne Herleitung mit der kontinuierlichen Kostatenvariable identisch.

Die Parameterregel ist vorgegeben. Die Optimierung kennt jedoch die gesamte
realisierte Preis- und Verfügbarkeitsfolge und bleibt ein Ex-post-Benchmark.
Rampen, Mindestlauf-/Stillstandszeiten und Preisunsicherheit fehlen.
Preisendogenität wird nicht durch Ausschluss von Ereignisstunden gelöst.

## Prüfung

Die Tests vergleichen skalare und zeitabhängige Startkosten mit vollständiger
Enumeration kurzer Einsatzfolgen. Sie prüfen außerdem Handrechnungen der
Kostenpunkte, Startbeträge bei Teilverfügbarkeit und kürzeren Zeitschritten,
Anfangs-/Endzustände, Datenlücken und die korrekte Bewertung ausgeschlossener
Stunden. Der aktuelle Bericht liegt in `results/fixed_parameters_2024/`.
