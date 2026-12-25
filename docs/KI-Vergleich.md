# Die KIs im Vergleich

Welche Agenten es gibt, wie sie entscheiden und wie stark sie spielen. Warum die statistik-agents trotz genauer
Wahrscheinlichkeiten nicht besser sind, steht in [Wahrscheinlichkeitsberechnung.md](Wahrscheinlichkeitsberechnung.md).

## Die Agenten

| Agent                    | Wie er entscheidet                                                                    | Datei in `ai/training/agents/`               |
|--------------------------|---------------------------------------------------------------------------------------|----------------------------------------------|
| **random-agent**         | würfelt jede Entscheidung, sagt nie Tichu an                                          | `random_agent.py`                            |
| **heuristik-agent** (H1) | feste Regeln und eine grobe Schätzung der Chancen; Maßstab im Training                | `heuristic_agent.py`                         |
| **statistik-v1-agent**   | dieselben Regeln, aber mit den genauen Wahrscheinlichkeiten                           | `statistic_agent.py`                         |
| **statistik-v2-agent**   | wie v1, rechnet die Wahrscheinlichkeiten aber passend für die Regeln um               | `statistic_agent.py`                         |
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
- **behavior-selfplay-279k-v2** schlägt alle deutlich.

Die Trainingskurven aller Netze zeigt `public/dev/training.php`.

## Selbst nachprüfen

Im Projektroot, die Umgebung richtet man nach `Brettspielwelt.md` ein:

```
ai\.venv\Scripts\python ai/training/compare.py behavior-selfplay-279k-v2 --deals 9999 --workers 9
```

`compare.py` braucht auf dem Notebook rund zehn Minuten und schreibt `data/training/comparison.json` und die Diagramme in
`Wahrscheinlichkeitsberechnung.md` neu. Die Karten werden zufällig verteilt, die Ergebnisse weichen also im Rahmen des
Standardfehlers ab.
