# Die KIs im Vergleich

Dieses Dokument beantwortet eine Frage: **Spielt eine KI besser, wenn sie genau weiß, wie wahrscheinlich ihre Karten überstochen
werden?** Die Antwort ist nein. Die statistik-agents schätzen viel genauer als der heuristik-agent, spielen aber nicht besser.

## Die Agenten

| Agent                    | Wie er entscheidet                                                                    | Datei in `ai/training/agents/`               |
|--------------------------|---------------------------------------------------------------------------------------|----------------------------------------------|
| **random-agent**         | würfelt jede Entscheidung, sagt nie Tichu an                                          | `random_agent.py`                            |
| **heuristik-agent** (H1) | feste Regeln und eine grobe Schätzung der Chancen; Maßstab im Training                | `heuristic_agent.py`                         |
| **statistik-v1-agent**   | dieselben Regeln, aber mit den genauen Wahrscheinlichkeiten                           | `statistic_agent.py`                         |
| **statistik-v2-agent**   | wie v1, rechnet die Wahrscheinlichkeiten aber passend für die Regeln um (siehe unten) | `statistic_agent.py`                         |
| **Netze** (siehe unten)  | gelernte neuronale Netze, behavior-selfplay-279k-v2 spielt am Tisch                   | `net_agent.py`, Gewichte in `data/training/` |

Am Tisch spielt PHP. Dort gibt es nur zwei Agenten: den heuristik-agent (`public/api/lib/agent.php`, `chances.php`) und das Netz
(`net.php`, `netweights.php`).

Fehlt `netweights.php`, spielt am Tisch der heuristik-agent. Alle übrigen gibt es nur in der Trainingsumgebung.

Alle Tests laufen dort, weil nur sie schnell genug ist. Der heuristik-agent und die Netze entscheiden in ihr genauso wie in PHP
(`test_engine.py`).

### Die Netze

Der Name sagt, wie ein Netz entstanden ist: **Art**, **Zahl der Parameter** (gelernte Werte) und **Version**.

| Art                 | Wie es lernt                                                                      |
|---------------------|-----------------------------------------------------------------------------------|
| `mini`              | Selbstspiel, wählt aber nur den Zug; alles übrige entscheidet der heuristik-agent |
| `zero-selfplay`     | Selbstspiel von Anfang an, ohne menschliche Partien                               |
| `behavior`          | nur aus menschlichen Partien der Brettspielwelt                                   |
| `behavior-selfplay` | erst aus menschlichen Partien, danach Selbstspiel                                 |

Die Version zählt die Trainingsläufe derselben Art und Größe, die aufeinander aufbauen. Beim Selbstspiel geht ein kleiner Teil
der Runden gegen den heuristik-agent.

```
behavior-144k-v1  →  behavior-selfplay-144k-v1  →  behavior-selfplay-144k-v2
behavior-279k-v1  →  behavior-selfplay-279k-v1  →  behavior-selfplay-279k-v2   (spielt am Tisch)
```

Von jedem Trainingslauf sind alle Zwischenstände aufgehoben. Die Läufe liegen nur auf dem eigenen Rechner (nicht im
Git-Repository). Der Weg von einem Lauf zum nächsten steht im [KI-Protokoll.md](KI-Protokoll.md).

Jedes Netz hat einen eigenen Ordner in `data/training/`. Die Punkte je Runde gelten gegen den heuristik-agent, ± ist der Standardfehler:

| Netz                        | Schichten      | Trainiert mit                                 | Entscheidet | Was daran neu war                             | Punkte je Runde |
|-----------------------------|----------------|-----------------------------------------------|-------------|-----------------------------------------------|-----------------|
| `mini-8k-v1`                | 64 → 32        | Selbstspiel in PHP                            | nur den Zug | erster Versuch (`ai/training/mini/`)          | +12 ± 3         |
| `mini-139k-v1`              | 256 → 128 → 64 | Selbstspiel                                   | nur den Zug | schnelle Engine, größeres Netz                | +31,1 ± 0,9     |
| `zero-selfplay-144k-v1`     | 256 → 128 → 64 | Selbstspiel                                   | alles       | trifft alle Entscheidungen                    | +62,4 ± 1,5     |
| `behavior-144k-v1`          | 256 → 128 → 64 | Brettspielwelt                                | alles       | Vortraining                                   | –               |
| `behavior-279k-v1`          | 512 → 128 → 64 | Brettspielwelt                                | alles       | Vortraining des größeren Netzes               | –               |
| `behavior-selfplay-144k-v1` | 256 → 128 → 64 | `behavior-144k-v1`, dann Selbstspiel          | alles       | beginnt mit Vortraining                       | +66,8 ± 1,3     |
| `behavior-selfplay-279k-v1` | 512 → 128 → 64 | `behavior-279k-v1`, dann Selbstspiel          | alles       | breitere erste Schicht, zunächst kein Gewinn  | +60,2 ± 1,3     |
| `behavior-selfplay-144k-v2` | 256 → 128 → 64 | `behavior-selfplay-144k-v1`, dann Selbstspiel | alles       | länger gelernt, mit kleineren Schritten       | +80,6 ± 1,3     |
| `behavior-selfplay-279k-v2` | 512 → 128 → 64 | `behavior-selfplay-279k-v1`, dann Selbstspiel | alles       | wie zuvor, größeres Netz; **spielt am Tisch** | +88,6 ± 1,3     |

## Ergebnis

![Punkte je Runde gegen den heuristik-agent](KI-Vergleich.svg)

Jeder Agent gegen jeden, 9999 Kartenverteilungen je Paarung, jede zweimal mit vertauschten Teams. Angegeben ist der Vorsprung in
Punkten je Runde für den Agenten links in der Zeile, ± ist der Standardfehler:

|                               | random-agent | statistik-v1-agent | statistik-v2-agent | heuristik-agent | behavior-selfplay-279k-v2 |
|-------------------------------|--------------|--------------------|--------------------|-----------------|---------------------------|
| **random-agent**              |              | −197,2 ± 0,6       | −202,8 ± 0,5       | −201,8 ± 0,5    | −284,4 ± 0,5              |
| **statistik-v1-agent**        | +197,2 ± 0,6 |                    | −14,7 ± 0,9        | −13,9 ± 0,9     | −107,2 ± 1,2              |
| **statistik-v2-agent**        | +202,8 ± 0,5 | +14,7 ± 0,9        |                    | −1,3 ± 0,9      | −93,0 ± 1,1               |
| **heuristik-agent**           | +201,8 ± 0,5 | +13,9 ± 0,9        | +1,3 ± 0,9         |                 | −86,8 ± 1,2               |
| **behavior-selfplay-279k-v2** | +284,4 ± 0,5 | +107,2 ± 1,2       | +93,0 ± 1,1        | +86,8 ± 1,2     |                           |

- **statistik-v1-agent** benutzt die Wahrscheinlichkeiten unverändert und ist um 14 Punkte je Runde **schwächer** als der
  heuristik-agent.
- **statistik-v2-agent** rechnet sie passend um und ist gleich stark: −1,3 ± 0,9 ist kein gesicherter Unterschied.
- **behavior-selfplay-279k-v2** schlägt alle deutlich. Es bekommt gar keine Wahrscheinlichkeiten, sondern hat aus Partien gelernt.

## Die Wahrscheinlichkeiten stimmen

![Fehler der Schätzungen](KI-Schaetzung.svg)

Damit das Ergebnis nicht an falschen Zahlen liegt, wurden in 400 Spielsituationen die verdeckten Karten je 200-mal neu verteilt
und gezählt, wie oft ein Mitspieler die Kombination wirklich überstechen konnte (auch mit einer Bombe). Der statistik-v1-agent
liegt im Mittel 1,5 bis 3,2 Prozentpunkte daneben, und schon das begrenzte Auszählen selbst schwankt um 1 bis 3 Punkte. Der
heuristik-agent liegt 35 bis 55 Prozentpunkte daneben: Seine Werte sind keine Wahrscheinlichkeiten, sondern eine Rangfolge.

## Warum hilft das genaue Wissen nicht?

- **Gemessen** ist nur, dass es nicht hilft. Die folgenden Gründe sind Erklärungen, die zu den Messungen passen.
- **Fast alles ist sicher.** Drei Mitspieler zusammen haben früh in der Runde fast immer etwas Höheres und etwas Niedrigeres. Die
  genauen Werte liegen dann überall nahe 100 % und unterscheiden die Züge kaum. Die grobe Schätzung wächst dagegen gleichmäßig mit
  dem Rang und liefert den Regeln eine brauchbare Reihenfolge.
- **Können ist nicht wollen.** Die Wahrscheinlichkeiten sagen, ob jemand überstechen *kann*. Ob er es *tut*, hängt vom Stich, von seinem Blatt, vom
  Partner und von Ansagen ab.
- **Der Zug zählt, nicht die Karte.** Entscheidend ist, wie die ganze Hand am besten leer wird. Das lernt das Netz direkt aus dem
  Ergebnis der Runden.

**Was das nicht beweist:** Eine ganz andere KI könnte mehr daraus machen, zum Beispiel eine, die viele Züge vorausrechnet.
Geprüft ist nur der Einsatz in den Regeln des heuristik-agent.

### Welche Anpassungen ausprobiert wurden

Vorversuche gegen den heuristik-agent. Nur die beste Anpassung kam in den Vergleich oben und wurde dort neu gemessen, denn das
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

## Wie die Wahrscheinlichkeiten berechnet werden

Idee, Mathematik, Rechenweg und die bekannten Ungenauigkeiten stehen in
[Wahrscheinlichkeitsberechnung.md](Wahrscheinlichkeitsberechnung.md).

## Selbst nachprüfen

Im Projektroot, die Umgebung richtet man nach `Brettspielwelt.md` ein:

```
ai\.venv\Scripts\python ai/training/test_chances.py
ai\.venv\Scripts\python ai/training/compare.py behavior-selfplay-279k-v2 --deals 9999 --workers 9
```

Alle Prüfungen waren zuletzt am 25.12.2026 fehlerfrei. `compare.py` braucht auf dem Notebook rund zehn Minuten und schreibt die
Diagramme und `data/training/comparison.json` neu. Die Karten werden zufällig verteilt, die Ergebnisse weichen also im Rahmen
des Standardfehlers ab.