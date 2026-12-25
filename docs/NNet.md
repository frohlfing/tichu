# Das neuronale Netz (NNet)

Aufbau, Training, Ergebnisse und Protokoll der lernenden KI, danach der Plan für die nächste Generation.

- [1. Generation](#1-generation): Stand, Agenten, Architektur, Training, Messen, Ergebnisse, Erkenntnisse, Einsatz, Protokoll
- [2. Generation (geplant)](#2-generation-geplant): neue Eingaben, neues Lernziel, neue Messverfahren
- [Spätere Ideen](#spätere-ideen): Suche, mehrere Rechner, andere Netzarten
- [Begriffe](#begriffe)

Verwandte Dokumente: [Brettspielwelt.md](Brettspielwelt.md) (menschliche Partien und ihre Auswahl),
[Wahrscheinlichkeitsberechnung.md](Wahrscheinlichkeitsberechnung.md) (statistik-agents).

## 1. Generation

### Stand

Das stärkste Netz ist `behavior-selfplay-279k-v2`. Es trifft alle Entscheidungen eines Spielers, gewinnt 96,7 % der Partien gegen
den heuristik-agent und spielt seit dem 25.12.2026 am Tisch. Gelernt hat es erst aus rund einer Million menschlicher Runden, dann
aus viereinhalb Millionen Runden Selbstspiel, alles auf einem Notebook ohne Grafikkarte.

### Die Agenten

| Agent                    | Wie er entscheidet                                                      | Datei in `ai/training/agents/`               |
|--------------------------|-------------------------------------------------------------------------|----------------------------------------------|
| **random-agent**         | würfelt jede Entscheidung, sagt nie Tichu an                            | `random_agent.py`                            |
| **heuristik-agent** (H1) | feste Regeln und eine grobe Schätzung der Chancen; Maßstab im Training  | `heuristic_agent.py`                         |
| **statistik-v1-agent**   | dieselben Regeln, aber mit den genauen Wahrscheinlichkeiten             | `statistic_agent.py`                         |
| **statistik-v2-agent**   | wie v1, rechnet die Wahrscheinlichkeiten aber passend für die Regeln um | `statistic_agent.py`                         |
| **Netze**                | gelernte neuronale Netze, behavior-selfplay-279k-v2 spielt am Tisch     | `net_agent.py`, Gewichte in `data/training/` |

Am Tisch spielt PHP. Dort gibt es nur zwei Agenten: das Netz (`net.php`, `netweights.php`) und, falls `netweights.php` fehlt, den
heuristik-agent (`agent.php`, `chances.php`). Alle übrigen gibt es nur in der Trainingsumgebung. Der heuristik-agent und die Netze
entscheiden dort genauso wie in PHP (`test_engine.py`).

**Namen der Netze:** Art, Zahl der Parameter (gelernte Werte) und Version. Die Version zählt die Trainingsläufe derselben Art und
Größe, die aufeinander aufbauen.

| Art                 | Wie es lernt                                                                      |
|---------------------|-----------------------------------------------------------------------------------|
| `mini`              | Selbstspiel, wählt aber nur den Zug; alles übrige entscheidet der heuristik-agent |
| `zero-selfplay`     | Selbstspiel von Anfang an, ohne menschliche Partien                               |
| `behavior`          | nur aus menschlichen Partien der Brettspielwelt                                   |
| `behavior-selfplay` | erst aus menschlichen Partien, danach Selbstspiel                                 |

```
behavior-144k-v1  →  behavior-selfplay-144k-v1  →  behavior-selfplay-144k-v2
behavior-279k-v1  →  behavior-selfplay-279k-v1  →  behavior-selfplay-279k-v2   (spielt am Tisch)
```

### Architektur

**Eine einzige Frage:** „Mit welcher Punktdifferenz endet die Runde für mein Team, wenn ich das tue?“ Das Netz beantwortet sie für
jede erlaubte Möglichkeit, die beste wird gewählt. So trifft ein Netz mit einem einzigen Ausgang alle Entscheidungen:

| Entscheidung          | Verglichene Möglichkeiten                                                        |
|-----------------------|----------------------------------------------------------------------------------|
| Zug                   | jede spielbare Kombination, dazu Passen                                          |
| kleines Tichu         | der beste Zug mit und ohne Ansage                                                |
| großes Tichu          | ansagen oder nicht, nach den ersten acht Karten                                  |
| Schupfen              | jede Handkarte, Karte für Karte: zuerst für den Partner, dann rechts, dann links |
| Wunsch                | jeder Rang von 2 bis Ass                                                         |
| Drache verschenken    | rechter oder linker Gegner                                                       |
| Bombe außer der Reihe | jede spielbare Bombe oder keine                                                  |

**Schichten:** 400 Eingaben → 512 → 128 → 64 → 1 Ausgang, alle voll verbunden, nach jeder verdeckten Schicht ReLU, der Ausgang
linear. Das sind 279.297 Parameter; mit 256 statt 512 Knoten sind es 143.873. Der Ausgang ist die Punktdifferenz ÷ 100, damit die
Zahlen klein bleiben und das Training stabil läuft.

**Eingabe:** die Lage direkt nach der möglichen Entscheidung, nur mit dem Wissen des Spielers (`lib/features.py`). Plätze zählen relativ:
selbst, rechts, Partner, links.

| Information                                      | Kodierung                                               | Nummern          | Zahl |
|--------------------------------------------------|---------------------------------------------------------|------------------|------|
| eigene Restkarten                                | je Rang mind. 1, 2, 3, 4 Karten; dazu vier Sonderkarten | 0–55             | 56   |
| verdeckte Karten der anderen                     | ebenso                                                  | 56–111           | 56   |
| gerade gespielte Karten                          | ebenso                                                  | 112–167          | 56   |
| Stich: Art, Besitzer                             | One-Hot                                                 | 168–174, 176–179 | 11   |
| Stich: Drache oben, wer gepasst hat              | 0/1                                                     | 180–184          | 5    |
| Stich: Länge, Rang                               | Zahl, ÷ 14 und ÷ 30                                     | 185–186          | 2    |
| Handkarten der drei anderen                      | One-Hot, je 0 bis 14                                    | 187–231          | 45   |
| Wunsch: offen, Rang                              | 0/1, One-Hot                                            | 232, 342–354     | 14   |
| von den anderen gespielte Karten                 | Anzahl je Mitspieler und Rang, ÷ 2                      | 240–290          | 51   |
| von mir geschupfte Karten, noch nicht gespielt   | One-Hot je Mitspieler                                   | 291–341          | 51   |
| Tichu-Ansagen                                    | 0/1, je Platz klein und groß                            | 355–362          | 8    |
| wer zuerst fertig war; mind. 1, mind. 2 fertig   | One-Hot, 0/1                                            | 363–369          | 7    |
| Punkte im Stich und je Platz                     | Zahl, in Fünfern, um 25 Punkte verschoben, ÷ 20         | 370–374          | 5    |
| eigene Kartenzahl                                | One-Hot: 0, 1, 2, 3, 4, mind. 5                         | 375–380          | 6    |
| Art der Entscheidung; bei Bomben, wer am Zug ist | One-Hot, beim gewöhnlichen Zug alles 0                  | 381–391          | 11   |

Die übrigen 16 Nummern sind Reserve.

**Regeln für die Kodierung:**

- **One-Hot** für Werte ohne Reihenfolge und für Zustände mit eigener Bedeutung. „Null Karten“ bekommt ein eigenes Feld, statt es als
  „alles 0“ zu verstecken.
- **Thermometer** (mind. 1, mind. 2 …) für kleine Anzahlen: Der Schritt von zwei auf drei Karten kann wichtiger sein als der von
  einer auf zwei.
- **Skalierte Zahl** für Werte mit vielen Stufen, etwa Punkte.
- **Doppelt ist erlaubt**, wenn es dem Netz Arbeit abnimmt, z. B. die eigene Kartenzahl neben den eigenen Karten.

**Was das Netz nicht sieht:** Kartenfarben und damit eigene Farbbomben, den Spielstand der Partie, die beim Schupfen erhaltenen Karten
als eigene Information, die Reihenfolge früherer Stiche.

**Erwogene Alternativen:**

| Aufbau                                                       | Warum nicht                                                                                          |
|--------------------------------------------------------------|------------------------------------------------------------------------------------------------------|
| Zug-Netz (Policy): ein Ausgang je Karte und einer für Passen | Die Noten der Karten müssten zu einer Note je Zug verrechnet werden, das bevorzugt leicht lange Züge |
| Netz mit Zielvorgabe: „Wie erreiche ich +80?“                | braucht ein zweites Netz, das das erreichbare Ziel schätzt                                           |
| ein Netz je Entscheidung                                     | mehr Teile, jedes müsste allein lernen, was eine starke Hand ist                                     |
| Transformer über den ganzen Spielverlauf                     | Training auf dem Notebook und Rechnen in PHP wären sehr aufwendig                                    |

Ausprobiert ist davon nichts, es sind nur Überlegungen.

### Training

**1. Vortraining mit Menschen** (`prepare.py`, `pretrain.py`): 1,06 Mio. Runden der Brettspielwelt, einmal durch. Gelernt wird nur von
Spielern mit mindestens 50 Partien und über 50 % Gewinnquote. Das Netz lernt zweierlei zugleich:

- das Rundenergebnis vorherzusagen (mittlerer quadratischer Fehler),
- die Wahl des Menschen höher zu bewerten als bis zu elf andere Möglichkeiten (Kreuzentropie, Gewicht 0,1).

Die letzten 1500 Runden dienen nur zur Kontrolle.

**2. Selbstspiel** (`train.py`): ein Kreislauf aus Spielen, Lernen und Messen.

1. Das Netz spielt 8000 Runden, 5 % der Züge zufällig, damit es Neues ausprobiert.
2. Es lernt aus den letzten sechs Durchläufen: Jede Lage bekommt als Ziel das Ergebnis, mit dem ihre Runde wirklich endete.
3. Gespielt wird mit gemittelten Gewichten, das glättet Schwankungen.
4. Nach jedem fünften Durchlauf wird gemessen und der Stand aufgehoben.

| Anteil | Gegner          | Grund                                                         |
|--------|-----------------|---------------------------------------------------------------|
| 60 %   | aktuelles Netz  | eigentliches Lernen                                           |
| 25 %   | ältere Stände   | es darf nicht vergessen, wie man andere Spielweisen schlägt   |
| 15 %   | heuristik-agent | anderer Stil; mehr nicht, sonst lernt es nur dessen Schwächen |

**Lernrate:** 0,0007, halbiert je 2 Mio. Runden; bei den Fortsetzungen 0,0003, halbiert je 1 Mio. Verfahren: Adam, 2048 Lagen je Schritt.

**Rechenaufwand** auf dem Notebook (i7-1255U, 16 GB, acht Threads):

| Lauf                        | Runden    | Rechenzeit | Selbstspiel, Runden je Sekunde |
|-----------------------------|-----------|------------|--------------------------------|
| `behavior-144k-v1`          | 1,06 Mio. | 25 min     | –                              |
| `behavior-279k-v1`          | 1,06 Mio. | 48 min     | –                              |
| `zero-selfplay-144k-v1`     | 1,39 Mio. | 45 min     | 1060                           |
| `behavior-selfplay-144k-v1` | 1,24 Mio. | 45 min     | 1140                           |
| `behavior-selfplay-144k-v2` | 2,45 Mio. | 90 min     | 1120                           |
| `behavior-selfplay-279k-v1` | 1,44 Mio. | 75 min     | 770                            |
| `behavior-selfplay-279k-v2` | 3,07 Mio. | 3,8 h      | 750                            |

### Bedienung

Im Projektroot, die Python-Umgebung richtet man nach [Brettspielwelt.md](Brettspielwelt.md) ein:

```
ai\.venv\Scripts\python -X utf8 ai/training/train.py <Name> --minutes 120
```

Ein neuer Name beginnt einen neuen Lauf, ein vorhandener setzt ihn fort. Strg+C hält an, verloren geht höchstens der laufende Durchlauf.
Einstellungen ändert `--set`, zum Beispiel `--set start=behavior-selfplay-279k-v2 rate=0.0003 sizes=[512,128,64]`.

Die Kurven zeigt `public/dev/training.php`, auf dem eigenen Rechner http://tichu.test/dev/training.php.

```
ai/training/
 ├── train.py             # Selbstspiel-Training
 ├── prepare.py           # wandelt Partien der Brettspielwelt zum Lernen um
 ├── pretrain.py          # Vortraining mit diesen Partien (lib/human.py)
 ├── measure.py           # misst ein Netz genau, auch gegen ein anderes
 ├── compare.py           # vergleicht alle Agenten miteinander
 ├── export.py            # schreibt ein Netz für PHP
 ├── test_chances.py      # prüft die Wahrscheinlichkeiten der statistik-agents
 ├── test_engine.py       # vergleicht die Engine mit PHP (test_engine.php)
 ├── agents/              # die Agenten: random, heuristic, statistic (v1, v2), net
 ├── lib/
 │    ├── chances.py      # exakte Wahrscheinlichkeiten für die statistik-agents
 │    ├── engine.py       # Spielregeln, mit Numba in Maschinencode übersetzt
 │    ├── features.py     # Lage nach einer Entscheidung als 400 Zahlen
 │    ├── hands.py        # zählt Hände einzeln auf, zur Kontrolle
 │    ├── human.py        # spielt Partien der Brettspielwelt nach
 │    ├── net.py          # Netz (PyTorch)
 │    └── play.py         # Selbstspiel und Messen
 └── mini/                # erster Versuch in PHP (mini-8k-v1)
data/training/<Name>/     # je Lauf: config.json, metrics.jsonl, state.pt, nets/ (ältere Stände)
```

- `ai/` und die großen Ordner unter `data/` werden nicht auf den Webspace geladen. `data/` ist auch nicht im Git-Repository.
- **Numba** bemerkt geänderte Funktionen aus einer anderen Datei nicht. Nach Änderungen an `agents/` oder `lib/` deshalb die Ordner
  `__pycache__` darin löschen.

### Messen

- **Gewonnene Partien** sind der wichtigste Wert: ganze Partien bis 1000 Punkte.
- **Punkte je Runde**, der mittlere Vorsprung samt Tichu, zeigen Fortschritte auch dann noch, wenn fast jede Partie gewonnen wird. Jede
  Kartenverteilung wird zweimal gespielt, mit vertauschten Teams. Das nimmt viel Glück heraus.
- **Maßstab** ist der heuristik-agent, eingefroren als „H1“.
- **Genauigkeit:** Je Verteilung streut das Ergebnis um rund 80 Punkte. 1000 Verteilungen ergeben ± 2,5, 4000 ergeben ± 1,3.
- **±** ist hier der Standardfehler. Die Diagrammseite zeigt den 95-%-Bereich, also etwa das Doppelte.

Zur Einordnung: +31 Punkte je Runde entsprechen 79 % gewonnenen Partien, +62 rund 90 % und +89 rund 97 %.

### Ergebnisse

Punkte je Runde gegen den heuristik-agent:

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

Jeder Agent gegen jeden, 9999 Kartenverteilungen je Paarung. Angegeben ist der Vorsprung in Punkten je Runde für den Agenten links in
der Zeile:

|                               | random-agent | statistik-v1-agent | statistik-v2-agent | heuristik-agent | behavior-selfplay-279k-v2 |
|-------------------------------|--------------|--------------------|--------------------|-----------------|---------------------------|
| **random-agent**              |              | −197,2 ± 0,6       | −202,8 ± 0,5       | −201,8 ± 0,5    | −284,4 ± 0,5              |
| **statistik-v1-agent**        | +197,2 ± 0,6 |                    | −14,7 ± 0,9        | −13,9 ± 0,9     | −107,2 ± 1,2              |
| **statistik-v2-agent**        | +202,8 ± 0,5 | +14,7 ± 0,9        |                    | −1,3 ± 0,9      | −93,0 ± 1,1               |
| **heuristik-agent**           | +201,8 ± 0,5 | +13,9 ± 0,9        | +1,3 ± 0,9         |                 | −86,8 ± 1,2               |
| **behavior-selfplay-279k-v2** | +284,4 ± 0,5 | +107,2 ± 1,2       | +93,0 ± 1,1        | +86,8 ± 1,2     |                           |

Wiederholen lässt sich der Vergleich in rund zehn Minuten:

```
ai\.venv\Scripts\python -X utf8 ai/training/compare.py behavior-selfplay-279k-v2 --deals 9999 --workers 9
```

### Erkenntnisse

- **Ein Netz für alles** brachte den größten Sprung: von +31 auf +62 Punkte. Solange der heuristik-agent Ansagen, Schupfen und Wunsch
  entschied, wurde die Kurve flach.
- **Vortraining mit Menschen hilft**, vor allem am Anfang: nach 40.000 Runden +44 statt −18 Punkte. Am Ende blieben davon 6,6 Punkte
  im direkten Vergleich.
- **Das Selbstspiel überholt die Menschen:** Nur mit menschlichen Partien gewinnt das Netz rund 75 % gegen den heuristik-agent, nach dem
  Selbstspiel 96,7 %. Kleine Tichus gelingen ihm dann zu rund 80 % statt 55 %.
- **Länger lernen mit kleineren Schritten** brachte 26 Punkte im direkten Vergleich.
- **Größer ist kaum besser:** Bei gleich vielen Runden sind 144k und 279k fast gleich stark. Der Vorsprung von 4,4 Punkten kann auch an
  der längeren Rechenzeit liegen.
- **Die Kurve wird flach.** Mehr Rechenzeit allein bringt wenig, deshalb ändert die 2. Generation Eingaben und Lernziel.
- **Genaue Wahrscheinlichkeiten** machen feste Regeln nicht stärker (Wahrscheinlichkeitsberechnung.md).
- **Farbbomben übersieht das Netz**, solange sie auf der Hand sind. Werfen kann es sie, denn die Regeln bieten sie als Zug an. Gezählt in
  15.000 Runden Selbstspiel mit `behavior-selfplay-279k-v2`:

| Farbbomben                                                         | Anzahl      |
|--------------------------------------------------------------------|-------------|
| Hände mit Farbbombe vor dem Schupfen                               | 903 (1,5 %) |
| beim Schupfen zerrissen                                            | 490         |
| davon unnötig: gleiche Ränge in anderen Farben hätten sie erhalten | 189         |
| beim Ausspielen zerrissen                                          | 248         |
| davon unnötig                                                      | 43          |

### Einsatz in PHP

- `python ai/training/export.py <Lauf>` schreibt das Netz nach `public/api/lib/netweights.php` (2,5 MB). Danach nur diese Datei auf den
  Server laden. Ändern sich die Eingaben, gehört `net.php` dazu.
- Ein Zug dauert im Mittel 9,5 ms.
- `test_engine.py` prüft, dass PHP und Python gleich entscheiden.
- Auf dem Webspace wird nur gespielt, nicht trainiert.

### Protokoll

Jede Entscheidung zu Aufbau und Training mit Grund und Messwert, die neueste zuerst. Punkte sind der mittlere Vorsprung je Runde gegen
den heuristik-agent (H1).

#### 7 · Größeres Netz mit demselben Rezept

**Entscheidung:** Das größere Netz aus Punkt 5 (512 → 128 → 64) bekommt dieselbe Fortsetzung wie in Punkt 6:
`behavior-selfplay-279k-v2` beginnt mit `behavior-selfplay-279k-v1` und lernt mit denselben kleineren Schritten weiter. Es
rechnet langsamer und bekommt deshalb 130 statt 90 Minuten, damit es auf ähnlich viele Runden kommt.

**Grund:** In Punkt 5 blieb offen, ob das größere Netz schlechter ist oder nur länger braucht. Dieser Lauf soll das klären.

**Maßstab:** Übernommen wird `behavior-selfplay-279k-v2` nur, wenn es `behavior-selfplay-144k-v2` im direkten Vergleich schlägt.
Sonst bleibt es beim kleineren Netz.

**Zwischenstand** nach 107 Minuten (2,03 Millionen Runden, der Speicher des Rechners wurde knapp): Gleichstand, direkt gegen
`behavior-selfplay-144k-v2` **−1,2 ± 1,4**. Der Lauf wurde danach fortgesetzt.

**Ergebnis:** Nach 3,07 Millionen Runden schlägt `behavior-selfplay-279k-v2` das kleinere Netz: direkt gegen
`behavior-selfplay-144k-v2` **+4,4 ± 0,8** und 52,1 ± 0,9 % der Partien (24 000 Verteilungen; eine erste Messung mit 8000 ergab
+3,2 ± 1,4). Gegen den heuristik-agent sind es **+88,6 ± 1,3** und 96,1 %. Seit dem 25.12.2026 spielt es am Tisch, in PHP im
Mittel 9,5 ms je Zug.

**Folgerung:** Das größere Netz ist nicht schlechter, es braucht nur länger. Der Vorsprung ist klein;
`behavior-selfplay-144k-v2` hat allerdings auch weniger Runden gelernt.

#### 6 · Länger lernen mit kleineren Schritten

**Entscheidung:** Aufbau wie `behavior-selfplay-144k-v1` (256 → 128 → 64). Der neue Lauf `behavior-selfplay-144k-v2` beginnt mit
dessen letztem Stand und lernt 90 Minuten weiter. Die Lernrate startet bei 0,0003 statt 0,0007 und halbiert sich je Million
Runden statt je zwei Millionen.

**Grund:** Die Kurve von `behavior-selfplay-144k-v1` stieg am Ende noch. Das Rundenergebnis hängt stark vom Kartenglück ab;
kleinere Schritte mitteln diesen Zufall besser heraus.

**Maßstab:** Übernommen wird `behavior-selfplay-144k-v2` nur, wenn es `behavior-selfplay-144k-v1` im direkten Vergleich schlägt.

**Ergebnis:** Bisher der größte Gewinn seit Punkt 3. `behavior-selfplay-144k-v2` schlägt `behavior-selfplay-144k-v1` direkt um
**+26,3 ± 1,4** und gewinnt 65 % der Partien. Gegen den heuristik-agent sind es **+80,6 ± 1,3** und 95 %. Dazu kamen 2,45
Millionen Runden in 90 Minuten. Seit dem 24.12.2026 spielt `behavior-selfplay-144k-v2` am Tisch.

**Einschränkung:** Geändert wurden Dauer und Lernrate zugleich. Welcher Teil wie viel beiträgt, ist nicht gemessen.

**Beobachtet:** Die Kurve steigt anfangs schnell und ab etwa 1,5 Millionen Runden nur noch langsam. Große Tichus gelingen zuletzt
zu rund 78 %, kleine zu rund 80 %.

#### 5 · Breitere erste Schicht

**Entscheidung:** Netz 400 → 512 → 128 → 64 → 1 statt 256 → 128 → 64, wieder mit Vortraining (`behavior-279k-v1`, danach
`behavior-selfplay-279k-v1`).

**Grund:** Ein größeres Netz kann mehr Zusammenhänge unterscheiden. Die erste Schicht ist dafür die günstigste Stelle: Von ihren
400 Eingängen sind die meisten 0 und werden übersprungen.

**Verworfen:** 512 → 256 → 128. Das Selbstspiel lief damit im früheren Versuch nur gut ein Drittel so schnell.

**Ergebnis:** Kein Gewinn, `behavior-selfplay-144k-v1` bleibt am Tisch. `behavior-selfplay-279k-v1` hatte 75 statt 45 Minuten
und etwas mehr Runden (1,44 statt 1,24 Millionen), verliert aber direkt gegen `behavior-selfplay-144k-v1` mit **−10,2 ± 1,5**
und gewinnt nur 43 % der Partien. Gegen den heuristik-agent sind es +60,2 ± 1,3 statt +66,8 ± 1,3.

**Einschränkung:** Verglichen ist je ein Lauf. Wie stark gleiche Läufe voneinander abweichen, ist nicht gemessen. Mit viel mehr
Runden könnte das größere Netz noch aufholen.

**Beobachtet:** Kurz vor Ende stieg die Zahl der großen Tichus in 2000 Verteilungen von 31 auf 420. Das Netz schwankt bei
dieser Entscheidung also noch stark.

#### 4 · Vortraining mit Partien der Brettspielwelt

**Entscheidung:** Vor dem Selbstspiel lernt das Netz aus rund einer Million menschlicher Runden (`behavior-144k-v1`), dann
spielt es gegen sich selbst weiter (`behavior-selfplay-144k-v1`). Der Vergleich mit `zero-selfplay-144k-v1` zeigt, ob es hilft.

**Grund:** Menschliche Partien enthalten Schupfen, Ansagen und Zusammenspiel, auf die das Selbstspiel erst zufällig stoßen müsste.

**Wie:** Das Netz lernt zugleich das Rundenergebnis und, die Wahl des Menschen höher zu bewerten als die anderen Möglichkeiten.
Benutzt werden nur Spieler mit mindestens 50 Partien und mehr als 50 % Gewinnquote.

**Fehler unterwegs:** Zuerst sagte das Netz ständig Tichu an (−110). Es kannte Ansagen nur von starken Händen, die Wahl „nicht
ansagen“ fehlte. Seither ist sie eine eigene Entscheidung.

**Ergebnis:** Es hilft. Nach gleicher Zeit (45 Minuten Selbstspiel) schlägt `behavior-selfplay-144k-v1` den Lauf ohne
Vortraining direkt um **+6,6 ± 1,4** und gewinnt 56 % der Partien. Gegen den heuristik-agent sind es **+66,8 ± 1,3** und 93 %.
Der Vorsprung ist am Anfang am größten: nach 40000 Runden +44 statt −18. Seit dem 24.12.2026 spielt `behavior-selfplay-144k-v1`
am Tisch.

#### 3 · Ein Netz für alle Entscheidungen

**Entscheidung:** Das Netz bekommt auch großes und kleines Tichu, Schupfen, Wunsch, Drache und Bomben außer der Reihe.

**Grund:** Der Lauf `mini-139k-v1` wurde flach. Er durfte nur den Zug wählen, den Rest entschied weiter der heuristik-agent.

**Wie:** Kein eigener Ausgang je Entscheidung, sondern dieselbe Frage wie bisher: „Mit welcher Punktdifferenz endet die Runde,
wenn ich das tue?“ Bewertet wird jede Möglichkeit, die beste gewinnt. 19 neue Merkmale sagen dem Netz, um welche Art
Entscheidung es geht. Beim Schupfen wählt es Karte für Karte: zuerst für den Partner, dann rechts, dann links.

**Verworfen:** getrennte Netze je Entscheidung. Das wären mehr Teile, und jedes müsste allein lernen, was eine starke Hand ist.

**Ergebnis:** `zero-selfplay-144k-v1` erreicht nach 45 Minuten **+62,4 ± 1,5** und gewinnt 88 % der ganzen Partien gegen den
heuristik-agent. Gegen das vorige Netz sind es +39,5 ± 2,1 und 80 % der Partien. Seit dem 24.12.2026 spielt es am Tisch.

**Beobachtet:** Kleine Tichus gelingen zu rund 72 %, große ebenso. Die Kurve steigt am Ende noch leicht.

**Dabei geändert:** Vor dem ersten Zug sieht das Netz für die anderen immer 14 Karten. Sonst hinge seine Entscheidung davon ab,
wer am Tisch schneller geschupft hat.

#### 2 · Eigene schnelle Engine und größeres Netz

**Entscheidung:** Spielregeln und heuristik-agent in Python mit Numba nachgebaut, Netz 381 → 256 → 128 → 64 → 1.

**Grund:** PHP schaffte rund 40 Runden je Sekunde, die neue Engine rund 1.240.

**Ergebnis:** `mini-139k-v1` erreichte nach 25 Minuten **+31,1 ± 0,9** und gewinnt 79 % der ganzen Partien.

#### 1 · Bewertungsnetz statt Zug-Netz

**Entscheidung:** Das Netz schätzt den Wert der Lage nach einem Zug, statt Züge direkt vorzuschlagen.

**Grund:** Die Zahl der möglichen Züge schwankt stark. So genügt ein einziger Ausgang, und gelernt wird direkt aus dem
Rundenergebnis.

**Ergebnis:** Das Mini-Netz (86 → 64 → 32 → 1) erreichte **+12 ± 3**.

## 2. Generation (geplant)

Davon ist noch nichts gebaut. Ziel ist ein Netz, das die beste KI der 1. Generation schlägt und dabei keine Fehler macht, die einen
menschlichen Partner ärgern.

### Vorgehen

Jeder Schritt wird einzeln gebaut und gemessen, damit seine Wirkung sichtbar ist:

| Nr. | Schritt                                                        | Neues Training |
|-----|----------------------------------------------------------------|----------------|
| 1   | neue Referenz und Messverfahren für die übrigen Entscheidungen | nein           |
| 2   | Verhalten untersuchen                                          | nein           |
| 3   | Farbbomben erkennen                                            | ja             |
| 4   | Spielstand als Eingabe, Lernen auf gewonnene Partien           | ja             |
| 5   | erhaltene Schupfkarten als Eingabe (Vorschlag)                 | ja             |

**Fairer Vergleich:** Alle Läufe beginnen mit `behavior-selfplay-279k-v2` und lernen gleich viele Runden. Dazu kommt ein Kontrolllauf
ohne Änderung, denn auch Weiterlernen allein kann etwas bringen. Übernommen wird ein Netz nur, wenn es im direkten Vergleich gewinnt.

### 1. Neue Referenz und Messverfahren

- **Referenz** wird `behavior-selfplay-279k-v2`, eingefroren und gegen Fortsetzen gesperrt. Gegen den heuristik-agent gewinnen starke
  Netze fast immer, Fortschritte sind dort kaum noch zu sehen.
- **Je Entscheidung messen:** Das Netz spielt gegen sich selbst, aber bei einem Team trifft ein anderer Agent genau eine Art von
  Entscheidung, zum Beispiel nur das Schupfen. Der Verlust zeigt, wie viel das Netz bei dieser Entscheidung besser ist. Das geht für
  Zug, kleines und großes Tichu, Schupfen, Wunsch, Drache und Bomben.

### 2. Verhalten untersuchen

Gesucht sind Situationen, in denen das Netz einen Menschen überrascht:

- Der Partner hat großes Tichu angesagt und bekommt trotzdem keine gute Karte.
- Das Netz übersticht den Partner, der Tichu angesagt hat, oder gibt ihm den Hund nicht.
- Es sagt Tichu an, obwohl der Partner schon angesagt hat oder die Partie auch ohne sicher ist.
- Es hält einen Gegner mit Tichu und wenigen Karten nicht auf.
- Es zerreißt eine Bombe oder wirft sie auf einen fast wertlosen Stich.
- Es könnte fertig werden und tut es nicht.

Für jede Situation drei Fragen:

1. **Wie oft** kommt das vor?
2. **Was tun gute Menschen** in derselben Lage (Partien der Brettspielwelt)?
3. **Ist es ein Fehler?** Dieselbe Runde wird zweimal zu Ende gespielt, einmal mit der Wahl des Netzes, einmal mit der üblichen. Der
   Unterschied über viele Runden zeigt, was besser ist. Überraschend heißt nicht automatisch falsch.

### 3. Farbbomben

- **Regel:** Sind zwei Züge bis auf die Farben gleich, nimmt das Netz den, der die bessere Farbbombe übrig lässt.
- **Eingabe:** drei neue Zahlen für die Restkarten: Farbbombe ja oder nein, ihre Länge, ihr höchster Rang. Damit kann das Netz auch bei
  Ansagen mit ihr rechnen.

### 4. Spielstand und gewonnene Partien

Beides gehört zusammen: Wer auf Punkte lernt, dem nützt der Spielstand nichts.

- **Eingabe:** der Stand beider Teams als Zahl und dazu, ob höchstens 50, 100, 150, 200, 300, 400, 500 oder 700 Punkte bis 1000 fehlen.
- **Lernziel:** Eine Tabelle gibt für jeden Spielstand die Chance an, die Partie zu gewinnen, wenn beide Teams gleich gut spielen. Berechnet
  wird sie aus den Rundenergebnissen im Selbstspiel. Gelernt wird, wie sehr eine Runde diese Chance verändert.
- **Warum nicht einfach Sieg oder Niederlage?** Eine Partie dauert viele Runden. Eine einzelne Entscheidung ginge im Glück der
  übrigen unter.
- **Maßstab je Stand:** Die Änderung wird so gestreckt, dass sie bei jedem Stand etwa so stark schwankt wie bisher die Punkte. So kann
  das neue Netz mit dem alten beginnen, und die Wahl bei einem Stand ändert sich dadurch nicht.

### 5. Erhaltene Schupfkarten

Welche Karte kam von wem? Das sagt etwas über die Hand des Gebers. 51 neue Eingaben, kodiert wie die abgegebenen Karten.

### Technik

- **Neue Eingaben kommen hinten dazu**, nicht in die Reserve. Deren Gewichte sind bei den alten Netzen nie trainiert worden, sie würden
  die Referenz stören. Alte Netze bekommen für neue Eingaben das Gewicht 0 und rechnen unverändert.
- **Name:** Neue Eingaben ändern die Zahl der Parameter und damit den Namen, z. B. `behavior-selfplay-290k-v1`.

## Spätere Ideen

### Suche

Vor jedem Zug vorausrechnen, wie es AlphaZero tut. Weil die Karten der anderen verdeckt sind:

1. Die verdeckten Karten werden passend zu allem Bekannten verteilt.
2. Auf dieser Verteilung sucht die KI einige Züge voraus, das Netz bewertet die Endpunkte.
3. Das wiederholt sich mit vielen Verteilungen. Alle benutzen denselben Baum aus Sicht des Spielers (Information Set MCTS), sonst täte
   die KI so, als sähe sie die fremden Karten.
4. Gespielt wird der am häufigsten gewählte Zug.

Das Netz lernt dann, gleich so zu spielen, wie die Suche entschieden hätte; am Tisch bleibt es ohne Suche schnell. Der Aufwand ist hoch:
Bei 100 Suchschritten je Entscheidung wären es grob geschätzt 13 Runden je Sekunde, also etwa ein Tag je Million Runden.

### Mehrere Rechner

Das Selbstspiel lässt sich verteilen, weil jede Runde für sich steht. Der Webspace dient als Sammelstelle, rechnet aber nicht mit:

| Rolle        | Wo                       | Aufgabe                                                                       |
|--------------|--------------------------|-------------------------------------------------------------------------------|
| Sammelstelle | Webspace, `training.php` | gibt das neueste Netz aus, nimmt Runden an, zeigt Fortschritt und Mitwirkende |
| Zentrale     | eigener Rechner          | holt die Runden ab, prüft sie, trainiert, misst, stellt neue Netze bereit     |
| Helfer       | beliebig viele           | holt das neueste Netz, spielt Runden, schickt sie in Paketen zurück           |

Weil Fremde Daten liefern, braucht es Schutz:

- eigener, sperrbarer Schlüssel je Helfer, gültig nur für die Sammelstelle; Grenzen für Größe, Häufigkeit und Speicherplatz
- Die Zentrale spielt jede Runde nach und berechnet das Ergebnis selbst. Stichproben mit fester Startzahl decken erfundene Züge auf.
- Netze nur als reine Zahlen, nie in einem Format, das beim Laden Code ausführen kann
- keine Partien der Brettspielwelt im Paket, sie enthalten Spielernamen

Verteilt wird nur das Spielen. Am meisten lohnt es sich zusammen mit der Suche.

### Weitere Ideen

- Wahrscheinlichkeiten als Eingabe, vor allem gegen Ende der Runde
- ein zweiter Ausgang, der schätzt, welche verdeckte Karte bei wem liegt; nützlich für die Suche
- strengere Auswahl oder mehr Partien der Brettspielwelt
- ein kleiner Anteil menschlicher Runden im Selbstspiel, damit das Netz für Menschen ein verständlicher Partner bleibt

## Begriffe

| Begriff                | Bedeutung                                                                               |
|------------------------|-----------------------------------------------------------------------------------------|
| Parameter, Gewichte    | die gelernten Zahlen des Netzes                                                         |
| Merkmal (Feature)      | eine Zahl der Eingabe                                                                   |
| MLP                    | Netz aus voll verbundenen Schichten; Information fließt nur vorwärts                    |
| ReLU                   | setzt negative Werte auf 0; erst dadurch kann ein Netz mehr als eine gewichtete Summe   |
| One-Hot                | ein Feld je möglichem Wert, genau eins ist 1                                            |
| Thermometer            | ein Feld je Stufe, alle bis zum Wert sind 1                                             |
| Bewertungsnetz (Value) | schätzt, wie gut eine Lage ist                                                          |
| Zug-Netz (Policy)      | schlägt direkt einen Zug vor                                                            |
| Vortraining            | Lernen aus vorhandenen Partien, hier von Menschen (überwachtes Lernen)                  |
| Selbstspiel            | Lernen aus Partien gegen sich selbst (verstärkendes Lernen)                             |
| Lernrate               | wie stark ein Lernschritt die Gewichte ändert                                           |
| Kreuzentropie          | Fehlermaß für eine Auswahl: hoch, wenn das Richtige für unwahrscheinlich gehalten wurde |
| Standardfehler         | wie weit ein Messwert durch Zufall typischerweise danebenliegt                          |
| MCTS                   | Suche, die vielversprechende Züge öfter durchspielt als andere                          |
| Transformer            | Netzart für Folgen, etwa den ganzen Verlauf einer Runde                                 |
