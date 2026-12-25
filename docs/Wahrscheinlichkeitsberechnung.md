# Wahrscheinlichkeitsberechnung

Wie wahrscheinlich ist es, dass jemand meine Karten überstechen kann? Dieses Dokument beschreibt den ganzen Weg: die Idee, die
Mathematik, die beiden statistik-agents und was sie bringen.

**Kurz gesagt:** Die Wahrscheinlichkeit für einen Mitspieler lässt sich exakt berechnen. Eine KI mit festen Regeln
spielt mit diesen Werten aber nicht besser als mit einer groben Schätzung.

## 1. Die Idee

Wer in Tichu eine Kombination ausspielt, möchte zwei Dinge wissen:

| Wert | Frage                                                                              | Bedeutung                                      |
|------|------------------------------------------------------------------------------------|------------------------------------------------|
| `hi` | Hat ein Mitspieler eine höhere Kombination gleicher Art und Länge oder eine Bombe? | Ich verliere das Anspiel.                      |
| `lo` | Hat ein Mitspieler eine niedrigere Kombination gleicher Art und Länge?             | Spielt er sie aus, werde ich meine leicht los. |

Bekannt sind die eigenen Karten, die gespielten Karten und wie viele Karten jeder noch hat. Die übrigen Karten sind verdeckt.
Angenommen wird, dass jede Verteilung dieser Karten gleich wahrscheinlich ist. Hinweise aus dem Spiel, etwa aus Ansagen, Passen oder den
geschupften Karten, bleiben unberücksichtigt.

## 2. Die Mathematik

### Hände zählen

Ein Mitspieler hält `k` von `n` verdeckten Karten. Dafür gibt es `C(n, k)` gleich wahrscheinliche Hände. `C(n, k)` ist der
Binomialkoeffizient „k aus n“. Gesucht ist also nur eine Zahl:

```
Wahrscheinlichkeit = passende Hände / C(n, k)
```

Bei Einzelkarten ist das leicht. Sind `m` der verdeckten Karten höher als meine, dann gilt:

```
hi = 1 − C(n − m, k) / C(n, k)
```

### Warum das bei Kombinationen schwierig wird

Schon beim Paar darf man die Möglichkeiten nicht einfach addieren. Eine Hand mit zwei Damen und zwei Königen enthält beide Paare und würde
doppelt gezählt. Alle Hände einzeln aufzuzählen ist zwar immer richtig, geht aber nur bei wenigen Karten: 14 aus 42 Karten ergeben
53 Milliarden Hände.

### Das Gegenteil zählen

Einfacher ist es, die Hände zu zählen, die **keine** passende Kombination haben. Dabei gibt es keine Überschneidungen, denn „keine“ ist nur
ein einziger Fall:

```
Wahrscheinlichkeit = 1 − Hände ohne passende Kombination / C(n, k)
```

`ai/training/lib/chances.py` geht dafür die Ränge der Reihe nach durch. Es merkt sich nicht die Hände, sondern nur, wie viele es je Kartenzahl
und Zwischenstand gibt. Ein Zwischenstand ist das Wenige, was für die nächsten Ränge noch wichtig ist:

| Kombination            | Zwischenstand                                        |
|------------------------|------------------------------------------------------|
| Paar, Drilling, Vierer | keiner, jeder Rang steht für sich                    |
| Full House             | ob es schon ein Paar oder einen Drilling gibt        |
| Treppe, Straße         | wie lang die laufende Folge ist, ohne und mit Phönix |
| Farbbombe              | wie lang die laufende Folge in dieser Farbe ist      |

Gibt es von einem Rang `h` verdeckte Karten und hat die Hand davon `c`, sind das `C(h, c)` Möglichkeiten. Damit wird die Zahl der bisherigen
Hände malgenommen. Sobald die Kombination vollständig wäre, fällt der Fall weg. Solche Verfahren heißen dynamische Programmierung.

- **Schnell:** Eine Wahrscheinlichkeit dauert rund 0,15 ms, auch bei 14 aus 42 Karten.
- **Alles auf einmal:** Heraus kommen gleich die Werte für alle Handgrößen von 0 bis 14, also für alle drei Mitspieler.

### Ein Beispiel zum Nachrechnen

Verdeckt sind acht Karten: zwei Asse, zwei Könige, eine Dame, zwei Buben und eine Fünf. Der Mitspieler hält drei davon. Kann er mein
Bubenpaar überstechen?

Kein höheres Paar heißt: von Ass, König und Dame höchstens je eine Karte. Für das Ass gibt es dann eine Möglichkeit mit null Karten und zwei
Möglichkeiten mit einer Karte, kurz `1 + 2x`. Für den König gilt dasselbe, für die eine Dame `1 + x`. Die drei übrigen Karten sind beliebig:
`(1 + x)³`. Ausmultipliziert steht vor `x³` die Zahl der Hände mit drei Karten:

```
(1 + 2x)² · (1 + x) · (1 + x)³  →  44 · x³
1 − 44 / 56 = 12 / 56 = 21,4 %
```

**Gegenprobe:** Zwei Asse und eine der sechs anderen Karten sind 6 Hände, zwei Könige und eine der sechs anderen ebenfalls 6. Beide Paare
zugleich passen nicht auf drei Karten. Zusammen sind das 12 von C(8,3) = 56 Händen.

### Sonderfälle

- **Phönix:** Gerechnet wird zweimal, einmal für Hände ohne und einmal für Hände mit Phönix. Mit Phönix reicht zum Beispiel eine einzelne
  Karte für ein Paar. Beide Ergebnisse werden addiert.
- **Phönix als Einzelkarte:** Er sticht alles bis zum Ass. Spiele ich ihn selbst, sticht ihn alles, was höher ist als die Karte davor, im
  Anspiel also alles ab der 2.
- **Hund:** Er gibt das Anspiel ab. Das zählt wie überstochen (`hi` = 1, `lo` = 0).
- **Bomben:** Eine Bombe schlägt jede einzelne Karte, `lo` ist deshalb 1.
- **Farbbomben:** Hier zählt auch die Farbe. Jede Farbe wird für sich gerechnet, danach werden die vier Ergebnisse zusammengesetzt.
- **Höhere Kombination oder Bombe:** Eine Hand kann beides haben. Wie oft das vorkommt, wird nicht berechnet, siehe Abschnitt 3.

### Kontrolle

`ai/training/test_chances.py` vergleicht die Rechnung mit dem Aufzählen aller Hände (`ai/training/lib/hands.py`) und mit 159 ausgesuchten
Fällen (`test_chances.json`).

### Bekannte Ungenauigkeiten

- **Farbbomben als Straßen:** Eine Farbbombe zählt auch als Straße. Das kommt selten vor.
- **Zwei Paare und Phönix:** Bei `lo` zählt auch das niedrigere Paar als Drilling eines Full House, unsere Regeln nehmen immer das höhere.

## 3. Von der Wahrscheinlichkeit zum statistik-agent

### Drei Mitspieler zusammenfassen

Für jeden Mitspieler ist der Wert exakt. Gefragt ist aber, ob **irgendeiner** überstechen kann. Der statistik-v1-agent (`ai/training/agents/statistic_agent.py`)
tut so, als wären die drei Hände unabhängig voneinander, und ebenso höhere Kombinationen und Bomben:

```
hi = 1 − (1 − hi₁) · (1 − hi₂) · (1 − hi₃)
```

Das ist eine Näherung, denn was der eine hat, kann der andere nicht haben. Im Mittel liegt sie höchstens etwa drei Prozentpunkte daneben.

### Dieselben Regeln wie der heuristik-agent

Die statistik-agents übernehmen alle Regeln des heuristik-agent und tauschen nur `lo` und `hi` aus. Benutzt werden die Werte beim Ausspielen, an zwei
Stellen:

1. **Hand zerlegen:** Die Hand wird in möglichst wenige Kombinationen zerlegt. Unter gleich kurzen Zerlegungen gewinnt die mit hohem `lo` und
   niedrigem `hi`.
2. **Kombination wählen:** Davon wird die mit dem niedrigsten `lo` gespielt, also die, die man sonst schwer loswird. Je mehr Punkte im Stich
   liegen, desto mehr zählt stattdessen ein niedriges `hi`.

Der heuristik-agent schätzt gröber (`public/api/lib/chances.php`). Er zählt, wie viele der möglichen Kombinationen höher oder niedriger sind, und
gewichtet sie damit, wie wahrscheinlich jemand so viele bestimmte Karten auf der Hand hat. Das ergibt keine Wahrscheinlichkeit, aber eine
Rangfolge.

### Was dabei herauskommt

Zu Beginn der Runde, mit der Hand Hund, 2, 2, 5, 7, 7, 8, 9, 10, Bube, Bube, Dame, König, Ass:

| Kombination | heuristik `lo` / `hi` | statistik-v1 `lo` / `hi` | statistik-v2 `lo` / `hi` |
|-------------|-----------------------|--------------------------|--------------------------|
| Paar 2      | 0 % / 28 %            | 0 % / 100 %              | 0 % / 100 %              |
| Paar 7      | 14 % / 14 %           | 100 % / 100 %            | 5 % / 94 %               |
| Paar Bube   | 21 % / 7 %            | 100 % / 98,5 %           | 25 % / 75 %              |
| Einzelne 5  | 22 % / 56 %           | 100 % / 100 %            | 0 % / 100 %              |
| Einzelne 9  | 46 % / 32 %           | 100 % / 100 %            | 0 % / 100 %              |
| Ass         | 74 % / 4 %            | 100 % / 92 %             | 42 % / 58 %              |

Die Tabelle zeigt zwei Dinge:

- **Die genauen Werte sagen früh wenig aus.** Drei Mitspieler mit je 14 Karten haben zusammen fast immer etwas Höheres und etwas Niedrigeres. Die
  Regeln können die Kombinationen dann kaum unterscheiden. Die groben Werte des heuristik-agent wachsen dagegen gleichmäßig mit dem Rang.
- **Die Näherung ist sichtbar.** Beim Bubenpaar rechnet der statistik-v1-agent 98,5 %, richtig sind genau 100 %: Verdeckt sind drei Damen, drei Könige,
  drei Asse und der Phönix. Selbst wenn jeder Mitspieler von allem nur eine Karte hat, macht der Phönix bei einem davon ein höheres Paar.

### Die zweite Fassung

Damit `lo` wieder unterscheidet, nimmt der statistik-v2-agent den Durchschnitt der drei Mitspieler und zählt `lo` nur, soweit niemand
überstechen kann:

```
hi = (hi₁ + hi₂ + hi₃) / 3
lo = (lo₁ + lo₂ + lo₃) / 3 · (1 − hi)
```

Sieben Varianten wurden ausprobiert, diese war die beste.

### Ausprobierte Varianten

Vorversuche gegen den heuristik-agent. Nur die beste Anpassung kam in den Vergleich in Abschnitt 4 und wurde dafür neu gemessen, denn das
beste von mehreren Ergebnissen sieht leicht zu gut aus.

| Was die Regeln bekommen (`lo` = etwas Niedrigeres da, `hi` = kann überstechen) | Punkte je Runde                     |
|--------------------------------------------------------------------------------|-------------------------------------|
| `lo` und `hi`: irgendeiner der drei Mitspieler (**statistik-v1-agent**)        | −15,0 ± 2,0                         |
| `lo` und `hi`: nur die beiden Gegner                                           | −15,4 ± 2,0                         |
| `lo` und `hi`: Durchschnitt der drei Mitspieler                                | −7,2 ± 2,0, Wiederholung −2,9 ± 1,8 |
| `1 − hi` statt `lo`, irgendeiner                                               | −29,9 ± 1,8                         |
| `1 − hi` statt `lo`, Durchschnitt                                              | −30,8 ± 1,8                         |
| `lo · (1 − hi)` statt `lo`, irgendeiner                                        | −10,4 ± 1,9                         |
| `lo · (1 − hi)` statt `lo`, Durchschnitt (**statistik-v2-agent**)              | +0,8 ± 1,8                          |

## 4. Das Ergebnis

### Die Wahrscheinlichkeiten stimmen

![Statistik-KI: Fehler der Schätzungen](Statistik-Schaetzung.svg)

In 400 Spielsituationen wurden die verdeckten Karten je 200-mal neu verteilt und gezählt, wie oft ein Mitspieler die Kombination
wirklich überstechen konnte (auch mit einer Bombe). Der statistik-v1-agent liegt im Mittel 1,5 bis 3,2 Prozentpunkte daneben, und
schon das begrenzte Auszählen selbst schwankt um 1 bis 3 Punkte. Der heuristik-agent liegt 35 bis 55 Prozentpunkte daneben: Seine
Werte sind keine Wahrscheinlichkeiten, sondern eine Rangfolge.

### Gewonnen ist damit nichts

![Statistik-KI: Punkte je Runde gegen den heuristik-agent](Statistik-Vergleich.svg)

Gemessen über 9999 Kartenverteilungen, jede zweimal mit vertauschten Teams, ± ist der Standardfehler:

| Agent                     | Punkte je Runde gegen den heuristik-agent |
|---------------------------|-------------------------------------------|
| statistik-v1-agent        | −13,9 ± 0,9                               |
| statistik-v2-agent        | −1,3 ± 0,9 (kein gesicherter Unterschied) |
| behavior-selfplay-279k-v2 | +86,8 ± 1,2                               |

Wie alle Agenten gegeneinander abschneiden, steht in [KI-Vergleich.md](KI-Vergleich.md).

### Warum hilft das genaue Wissen nicht?

Gemessen ist nur, dass es nicht hilft. Die folgenden Gründe sind Erklärungen, die zu den Messungen passen:

- **Fast alles ist sicher.** Früh in der Runde liegen die genauen Werte überall nahe 100 % und unterscheiden die Züge kaum (Beispiel in
  Abschnitt 3).
- **Können ist nicht wollen.** Die Wahrscheinlichkeiten sagen, ob jemand überstechen *kann*. Ob er es *tut*, hängt vom Stich, von seinem
  Blatt, vom Partner und von Ansagen ab.
- **Der Zug zählt, nicht die Karte.** Entscheidend ist, wie die ganze Hand am besten leer wird. Das neuronale Netz bekommt gar keine
  Wahrscheinlichkeiten und spielt trotzdem viel besser, weil es genau das aus Partien lernt.

**Was offen bleibt:** Geprüft ist nur der Einsatz in den Regeln des heuristik-agent. Nicht ausprobiert ist,

- die Werte dem Netz als zusätzliche Merkmale zu geben,
- sie erst gegen Ende der Runde zu benutzen, wenn sie nicht mehr alle nahe 100 % liegen,
- sie für eine KI zu nutzen, die mehrere Züge vorausrechnet.

## 5. Selbst nachprüfen

```
ai\.venv\Scripts\python ai/training/test_chances.py
ai\.venv\Scripts\python ai/training/compare.py behavior-selfplay-279k-v2 --deals 9999 --workers 9
```

Der erste Befehl prüft die Rechnung, der zweite wiederholt den Vergleich der Agenten (rund zehn Minuten) und zeichnet die beiden
Diagramme neu.
