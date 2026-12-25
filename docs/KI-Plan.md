# Plan für die lernende KI

Ziel: eine KI, die deutlich besser spielt als der heuristik-agent, auf dem eigenen Rechner trainiert wird und danach in
PHP auf dem Webspace läuft. Weg: AlphaZero, aber nicht von null, sondern vortrainiert mit den Partien der Brettspielwelt.

Zahlen mit (g) sind gemessen, Zahlen mit (a) sind Annahmen oder daraus gerechnet.

## 1. Was von AlphaZero bleibt und was sich ändert

| AlphaZero (z. B. Vier Gewinnt)          | Tichu                                                                                 |
|-----------------------------------------|---------------------------------------------------------------------------------------|
| Alle sehen das ganze Brett              | Die Karten der anderen sind verdeckt. Die Suche muss sie würfeln (Abschnitt 4)        |
| Zwei Spieler abwechselnd                | Vier Spieler, zwei Teams. Bewertet wird aus Sicht des Teams, das genügt für die Suche |
| Ergebnis: Sieg, Remis, Niederlage       | Ergebnis: Punktdifferenz der Runde inklusive Tichu                                    |
| Feste Liste von Zügen                   | Viele mögliche Kombinationen. Das Netz bewertet nur die gerade erlaubten              |
| Lernt nur aus Partien gegen sich selbst | Startet mit menschlichen Partien                                                      |

Gleich bleibt der Kern: Das Netz schlägt Züge vor und schätzt den Ausgang, die Suche verbessert den Vorschlag, und das Netz
lernt vom Ergebnis der Suche.

## 2. Das Netz

**Eingabe**, etwa 400 Zahlen, nur was der Spieler wirklich weiß:

- eigene Karten, gespielte Karten je Mitspieler, abgegebene und bekommene Schupfkarten
- Zahl der Handkarten, Ansagen, Wunsch, wer schon fertig ist
- aktueller Stich: Art, Länge, Rang, Punkte, Besitzer; wer worauf gepasst hat
- Punkte der Runde und Stand der Partie

**Rumpf:** drei Schichten mit 512, 256 und 128 Knoten, rund 0,4 Mio. Gewichte. Erst wenn die Kurven zeigen, dass das Netz zu
klein ist, wird es vergrößert.

**Ausgänge**

| Ausgang         | Frage                                         | Wofür                                                         |
|-----------------|-----------------------------------------------|---------------------------------------------------------------|
| Zug (Policy)    | Welcher der erlaubten Züge ist wie gut?       | Vorauswahl für die Suche; allein schon ein spielfähiger Agent |
| Ausgang (Value) | Mit welcher Punktdifferenz endet die Runde?   | ersetzt das Zuendespielen in der Suche                        |
| Karten (Belief) | Welche verdeckte Karte liegt bei wem?         | realistische Verteilungen für die Suche                       |
| Übrige          | Tichu, großes Tichu, Schupfen, Wunsch, Drache | ersetzt nach und nach die festen Regeln                       |

Für den Zug bekommt das Netz jeden erlaubten Zug als kleine Beschreibung (Art, Rang, Karten) und gibt ihm eine Note.

**Aufbau im Einzelnen** (Startwerte, werden anhand der Kurven angepasst)

| Teil            | Schichten (Knoten)                                              | Fehlermaß im Training                                         |
|-----------------|-----------------------------------------------------------------|---------------------------------------------------------------|
| Rumpf           | 400 → 512 → 256 → 128, nach jeder Schicht Normierung und ReLU   | –                                                             |
| Zugbeschreibung | 40 → 64, ReLU; einmal je erlaubtem Zug                          | –                                                             |
| Zug             | Rumpf und Zugbeschreibung: 192 → 64 → 1, Softmax über alle Züge | Kreuzentropie zum gespielten bzw. von der Suche gewählten Zug |
| Ausgang         | 128 → 64 → 1                                                    | quadratischer Fehler zur Punktdifferenz ÷ 100                 |
| Karten          | 128 → 56 × 3, Softmax je verdeckter Karte über die Mitspieler   | Kreuzentropie zur wahren Verteilung, Gewicht 0,2              |
| Übrige          | je ein kleiner Ausgang 128 → n                                  | Kreuzentropie                                                 |

Trainiert wird mit PyTorch und dem Verfahren AdamW. Stufe 3 benutzt PPO: Ein Zug wird wahrscheinlicher, wenn die Runde besser
lief, als das Netz erwartet hatte, je Durchlauf aber nur in kleinen Schritten.

Der Ausgang „Karten“ ist die Stelle, an der ein Netz Wahrscheinlichkeiten schätzt. Die reine Kartenstatistik braucht kein Netz:
Sie lässt sich exakt und ohne Tabellen berechnen (Abschnitt 8). Das Netz lernt, was die Statistik nicht weiß, z. B. was es
bedeutet, dass jemand auf ein Paar gepasst hat.

## 3. Das Training in vier Stufen

### Stufe 1: Von Menschen lernen

- **Daten:** 22,5 Mio. Runden der Brettspielwelt (g). Auswahl nach `Brettspielwelt.md`: Partien, in denen alle vier
  mindestens 50 Partien Erfahrung haben, daraus die Züge der Spieler mit mehr als 50 % Gewinnquote, ohne unsinnige Tichu-Ansagen
  und ohne Phönix auf dem niedrigeren Rang. Davon reichen zunächst 50 Mio. Entscheidungen.
- **Vergleich:** dasselbe mit strengerer Auswahl (ab 500 Partien und 55 %, rund 80 Mio. Entscheidungen (a)). Es gewinnt, was gegen
  die Referenz besser spielt.
- **Gelernt wird:** der Zug des Spielers, der Ausgang der Runde, die Verteilung der verdeckten Karten, Schupfen und Ansagen.
- **Aufteilung nach Partien:** 98 % Training, 1 % Kontrolle, 1 % bleibt bis zum Schluss unberührt.
- **Fertig, wenn** die Kontrollwerte nicht mehr besser werden und das Netz die Referenz schlägt.

### Stufe 2: Prüfen gegen den heuristik-agent

Das Netz spielt nur mit seinem Zug-Ausgang gegen die eingefrorene Referenz. Hier zeigen sich Fehler in den Daten oder in
der Darstellung, bevor teures Training beginnt. **Fertig, wenn** der Vorsprung über 4000 Kartenverteilungen klar über null liegt.

### Stufe 3: Selbstspiel ohne Suche

Das Netz spielt schnell viele Runden. Es lernt den Ausgang der eigenen Runden und verstärkt Züge, die besser liefen als
erwartet. Gegner sind gemischt:

| Anteil | Gegner          | Grund                                                           |
|--------|-----------------|-----------------------------------------------------------------|
| 60 %   | aktuelles Netz  | eigentliches Lernen                                             |
| 25 %   | ältere Netze    | es darf nicht vergessen, wie man schwächere Spielweisen schlägt |
| 15 %   | heuristik-agent | anderer Stil; mehr nicht, sonst lernt es nur dessen Schwächen   |

Zusätzlich bleibt ein kleiner, abnehmender Anteil menschlicher Züge im Training, damit es für Menschen ein brauchbarer
Partner bleibt. **Fertig, wenn** sich die Kurve gegen die Referenz über mehrere Messungen nicht mehr bewegt.

### Stufe 4: AlphaZero, Selbstspiel mit Suche

Wie Stufe 3, aber eine Suche verbessert einen Teil der Züge. Das Netz lernt, gleich so zu spielen, wie die Suche entschieden hätte.
**Fertig, wenn** auch diese Kurve flach wird.

### Kreislauf in Stufe 3 und 4

1. Das beste Netz spielt eine feste Zahl Runden.
2. Trainiert wird mit den Lagen der letzten Durchläufe.
3. Das neue Netz spielt gegen das beste und gegen die Referenz.
4. Ist es nachweislich besser, wird es das neue beste. Sonst geht es mit neuen Runden weiter.

## 4. Die Suche mit verdeckten Karten

1. Die verdeckten Karten werden passend zu allem Bekannten verteilt, gewichtet mit dem Ausgang „Karten“.
2. Auf dieser Verteilung sucht die KI wie bei AlphaZero einige Züge voraus.
3. Das wiederholt sich mit vielen Verteilungen. Alle benutzen denselben Baum aus Sicht des Spielers (Information Set MCTS).
4. Gespielt wird der am häufigsten gewählte Zug.

Der gemeinsame Baum ist wichtig: Sonst täte die KI so, als sähe sie die Karten der anderen. Startwerte: 100 Suchschritte je
Entscheidung, volle Suche nur bei jeder vierten Entscheidung; die übrigen spielt das Netz direkt.

## 5. Messen

- **Referenz** ist der heuristik-agent aus `public/api/lib/agent.php`, eingefroren als „H1“. Er ändert sich nie mehr, sonst sind
  die Kurven nicht vergleichbar. Gegen einen zufällig spielenden Gegner liegt sie um mehr als 200 Punkte je Runde vorn.
- **Jede Kartenverteilung wird zweimal gespielt**, mit vertauschten Teams. Das nimmt viel Glück heraus.
- **Genauigkeit:** Das Ergebnis je Verteilung streut um rund 80 Punkte (g). 1000 Verteilungen ergeben ± 2,5, 4000 ergeben ± 1,3.
  Kleinere Unterschiede gelten als unentschieden.

## 6. Umgebung mit Diagrammen

Python-Skripte unter `ai/training/`, dazu eine Seite im Browser, die sich während des Trainings aktualisiert:

| Diagramm                     | Woran man Fortschritt erkennt                                                  |
|------------------------------|--------------------------------------------------------------------------------|
| **Punkte je Runde gegen H1** | die wichtigste Kurve, mit Fehlerbereich; null = so gut wie der heuristik-agent |
| Punkte gegen das vorige Netz | über null = lernt noch                                                         |
| Übereinstimmung mit Menschen | steigt in Stufe 1; darf später sinken                                          |
| Fehler beim Ausgang          | Training und Kontrolle; laufen sie auseinander, lernt es auswendig             |
| Tichu: Zahl und Erfolgsquote | über 50 % geschafft lohnt sich                                                 |
| Runden je Sekunde, Restzeit  | ob das Tempo stimmt und wie lange es noch dauert                               |

Die Seite ist `public/dev/training.php`, auf dem eigenen Rechner http://tichu.test/dev/training.php. Sie zeigt nur an. Gestartet
und fortgesetzt wird das Training auf der Kommandozeile, im Projektroot:

```
ai\.venv\Scripts\python -X utf8 ai/training/train.py <Name> --minutes 120
```

Ein neuer Name beginnt einen neuen Lauf, ein vorhandener setzt ihn fort. Strg+C hält an. Nach jedem Durchlauf wird gespeichert,
das Training übersteht also auch einen Neustart.

```
ai/training/
 ├── train.py             # Selbstspiel-Training (Stufe 3)
 ├── compare.py           # vergleicht alle KIs miteinander (KI-Vergleich.md)
 ├── export.py            # schreibt ein Netz für PHP
 ├── measure.py           # misst ein Netz genau, auch gegen ein anderes
 ├── prepare.py           # wandelt Partien der Brettspielwelt zum Lernen um
 ├── pretrain.py          # Vortraining mit diesen Partien (lib/human.py)
 ├── test_chances.py      # prüft die Wahrscheinlichkeiten der statistik-agents
 ├── test_engine.py       # vergleicht die Engine mit PHP (test_engine.php)
 ├── agents/              # ein Agent je Datei: random, heuristic, statistic (v1, v2), net (v1 bis v5)
 ├── lib/
 │    ├── chances.py      # exakte Wahrscheinlichkeiten für die statistik-agents
 │    ├── hands.py        # zählt Hände einzeln auf, zur Kontrolle
 │    ├── engine.py       # Spielregeln, mit Numba in Maschinencode übersetzt
 │    ├── features.py     # Lage nach einem Zug als 400 Zahlen
 │    ├── net.py          # Netz (PyTorch)
 │    └── play.py         # Selbstspiel und Messen
 └── mini/                # Versuch aus Abschnitt 8
ai/bsw/                   # lädt Partien der Brettspielwelt und schreibt die Datenbank, siehe Brettspielwelt.md
data/bsw/                 # Partien der Brettspielwelt
data/training/<name>/     # je Lauf: Einstellungen, Messwerte, Netze
```

Noch zu bauen: `lib/search.py` (Suche aus Abschnitt 4), `worker.py` (Helfer) und `public/api/training.php` (Sammelstelle).

`ai/` und die großen Ordner unter `data/` werden nicht auf den Webspace geladen.

Numba bemerkt geänderte Funktionen aus einer anderen Datei nicht. Nach Änderungen an `agents/` oder `lib/` deshalb die Ordner
`__pycache__` darin löschen.

Die Engine ist mit PHP verglichen: 6325 Züge und alle übrigen Entscheidungen der KI sind gleich (`test_engine.py`). Ein Tausch der
verdeckten Karten ändert die Eingabe des Netzes nicht.

### Mehrere Rechner

Das Selbstspiel lässt sich gut verteilen, weil jede Runde für sich steht. Der Webspace dient als Sammelstelle, sodass jeder
mitmachen kann, ohne dass ein Rechner zu Hause von außen erreichbar sein muss:

| Rolle        | Wo                       | Aufgabe                                                                           |
|--------------|--------------------------|-----------------------------------------------------------------------------------|
| Sammelstelle | Webspace, `training.php` | gibt das neueste Netz aus, nimmt Runden an, zeigt Fortschritt und Mitwirkende     |
| Zentrale     | eigener Rechner          | holt die Runden ab, prüft sie, trainiert, misst, stellt neue Netze bereit         |
| Helfer       | beliebig viele           | holt das neueste Netz, spielt Runden, schickt sie in Paketen von etwa 1000 zurück |

Der Webspace rechnet nicht mit, er bewahrt nur Dateien auf. Läuft die Zentrale nicht, sammeln sich die Runden bis zu einer
Obergrenze, danach pausieren die Helfer.

**Mitmachen:** Paket herunterladen, entpacken, `start` aufrufen. Der Helfer läuft mit niedriger Priorität und einstellbarer Zahl
von Kernen, holt Updates der Netze selbst und lässt sich jederzeit beenden. Verloren gehen höchstens die gerade gespielten Runden.

**Schutz**, weil Fremde Daten liefern:

- **Eigener Schlüssel** je Mitwirkendem, einzeln sperrbar, gültig nur für `training.php`. Der Basic-Auth-Schutz des Spiels bleibt,
  nur diese eine Datei wird davon ausgenommen.
- **Alles wird nachgespielt:** Die Zentrale prüft jede Runde nach den Regeln und berechnet das Ergebnis selbst.
- **Stichproben:** Die Karten werden aus einer vorgegebenen Startzahl gemischt, und Zufallszüge ebenso. Mit demselben Netz muss die
  Zentrale dieselben Züge erhalten. Wer auffällt, wird gesperrt, seine Runden werden entfernt.
- **Netze nur als reine Zahlen**, nie in einem Format, das beim Laden Programmcode ausführen kann.
- **Grenzen** für Paketgröße, Häufigkeit und Speicherplatz.
- **Keine Partien der Brettspielwelt im Paket**, sie enthalten Spielernamen. Stufe 1 läuft nur auf der Zentrale.

**Datenmenge (a):** rund 300 Byte je Runde, also 3 GB für 10 Mio. Runden, die nach dem Abholen gelöscht werden. Ein Netz hat etwa 2 MB.

**Grenze:** Verteilt wird nur das Spielen. In Stufe 3 bremst ab einigen Hundert Runden je Sekunde das Training, weitere Helfer
nützen dann erst mit einer Grafikkarte in der Zentrale. In Stufe 4 lohnen sie sich am meisten.

## 7. Rechenaufwand

Rechner: Notebook mit i7-1255U, 16 GB RAM, keine Grafikkarte für das Training (g).

| Messwert                                      | Netz 0,4 Mio. Gewichte | Netz 3,6 Mio. Gewichte |
|-----------------------------------------------|------------------------|------------------------|
| Training, Lagen je Sekunde (g, kurzer Test)   | 28 000                 | 4 700                  |
| Auswertung, Lagen je Sekunde (g, kurzer Test) | 81 000                 | 17 000                 |

Tempo der neuen Engine (g), acht Threads, Netz mit eigenen Zügen für alle vier Plätze oder gegen H1:

| Was                                   | Runden je Sekunde |
|---------------------------------------|-------------------|
| H1 gegen H1                           | 3 200             |
| Selbstspiel, Netz 256-128-64          | 1 240             |
| Selbstspiel, Netz 512-256-128         | 540               |
| zum Vergleich: PHP mit zehn Prozessen | 40                |

Eine Runde hat rund 30 echte Entscheidungen (g, Runden der KI). Für Übersicht und Überhitzung im Dauerbetrieb ist unten Reserve
eingerechnet.

| Schritt                                   | Rechnung                                                     | Dauer auf dem Notebook (a) |
|-------------------------------------------|--------------------------------------------------------------|----------------------------|
| Stufe 1: 50 Mio. Entscheidungen umwandeln | hängt vom Tempo des Einlesens ab, noch nicht gemessen        | 1 bis 3 Stunden            |
| Stufe 1: Training, 3 Durchgänge           | 150 Mio. ÷ 28 000 = 1,5 h, mit Reserve das Dreifache         | etwa 5 Stunden             |
| Stufe 1 mit großem Netz                   | 150 Mio. ÷ 4 700 = 9 h, mit Reserve das Dreifache            | etwa 1 Tag                 |
| Stufe 3: 1 Mio. Runden                    | 200 bis 500 Runden je Sekunde plus Training                  | 1 bis 2,5 Stunden          |
| Stufe 3: 10 Mio. Runden                   |                                                              | 10 bis 25 Stunden          |
| Stufe 4: 1 Mio. Runden, jeder Zug gesucht | 30 × 100 = 3000 Auswertungen je Runde, real etwa 13 Runden/s | etwa 1 Tag                 |
| Stufe 4: 1 Mio. Runden, jeder vierte Zug  | rund ein Viertel davon                                       | 6 bis 8 Stunden            |
| Messung mit 4000 Verteilungen             | 8000 Runden                                                  | unter 1 Minute             |

- **Bis Stufe 3 reicht das Notebook** mit einigen Nächten.
- **Stufe 4** ist auf dem Notebook möglich, dauert für 10 Mio. Runden aber mehrere Tage bis Wochen. Eine gemietete Grafikkarte
  beschleunigt vor allem diese Stufe. Ob sich das lohnt, zeigt die Kurve am Ende von Stufe 3.
- Wie viele Runden nötig sind, weiß vorher niemand. Deshalb hat jede Stufe ein Abbruchkriterium und liefert für sich schon eine
  spielbare KI.
- Das Tempo der Engine liegt am oberen Rand der Annahme für Stufe 3. Offen ist das Tempo der Suche in Stufe 4.

## 8. Was schon ausprobiert ist

Machbarkeitstest: winziges Netz, das nur das Ausspielen bewertet, ohne menschliche Partien und ohne
Suche. Rund 19 000 Runden Selbstspiel in elf Minuten, dazu weniger als zwei Minuten Training.

**Aufbau:** 86 → 64 → 32 → 1, zwei verdeckte Schichten mit ReLU, linearer Ausgang, 7681 Gewichte. Das Netz schätzt die
Punktdifferenz am Rundenende ÷ 100, nachdem ein bestimmter Zug gespielt ist. Gespielt wird der Zug mit dem höchsten Wert.

| Eingaben | Bedeutung                                                                                                    |
|----------|--------------------------------------------------------------------------------------------------------------|
| 17       | eigene Karten nach dem Zug, Anzahl je Rang                                                                   |
| 17       | verdeckte Karten, Anzahl je Rang                                                                             |
| 16       | Handkarten der vier Spieler: Anzahl, dazu keine / genau eine / weniger als fünf                              |
| 5        | wer zuerst fertig war                                                                                        |
| 4        | Ansagen                                                                                                      |
| 11       | Stich: Besitzer (4) und Art (7)                                                                              |
| 10       | Stich: Rang, Länge, Chance zu halten (zweifach), Punkte; Hund, Passen, Drache, Wunsch; Punktdifferenz bisher |
| 6        | kürzeste Zerlegung der Resthand: Länge (dreifach), Summen von `lo` und `hi`; Zahl der fertigen Spieler       |

**Training**

- **Daten:** Selbstspiel in PHP mit der Spiellogik des Projekts, neun bis zehn Prozesse gleichzeitig. In Lernrunde 1 spielte der
  heuristik-agent mit 15 % zufälligen Zügen. Danach entschied je Zug zur Hälfte das vorige Netz, zur Hälfte der heuristik-agent, bei 10 %
  zufälligen Zügen. Verwendet wurden höchstens die letzten drei Lernrunden, 74 000 bis 400 000 Lagen.
- **Lernen:** in Python nur mit NumPy, jedes Mal von vorn. Adam, 14 Durchgänge, 512 Lagen je Schritt, Lernrate von 0,0015 fallend
  auf fast null, quadratischer Fehler. 8 % der Lagen dienten zur Kontrolle, behalten wurde der beste Stand.
- **Messen:** in PHP gegen den heuristik-agent. Ansagen, Schupfen, Wunsch, Drache und Bomben außer der Reihe kamen auf beiden Seiten vom
  heuristik-agent.
- Das Netz erklärt 21 bis 24 % der Schwankung im Rundenergebnis.

Alles dazu liegt in `ai/training/mini/`, die Netze in `data/training/mini-8k-v1/` (`n1.json` bis `n5.json`). Wiederholen lässt sich der
Versuch mit `python ai/training/mini/learn.py --php C:/xampp/php/php.exe`.

| Lernrunde | Punkte je Runde gegen den heuristik-agent vor der neuen Tichu-Ansage |
|-----------|----------------------------------------------------------------------|
| 1         | −24 ± 3                                                              |
| 2         | +12 ± 3                                                              |
| 3         | +12 ± 3, Wiederholung +15 ± 6                                        |
| 5         | +21 ± 3, Wiederholung +15 ± 4                                        |

Gegen den heutigen heuristik-agent mit der neuen Tichu-Ansage erreicht Netz `n5` noch +12 ± 3.

Die Wiederholungen sind verlässlicher: Die ersten Messungen liefen mit einem PHP-Beschleuniger, der gelegentlich abstürzte.

Weitere Ergebnisse:

- **Genaue Wahrscheinlichkeiten machen den heuristik-agent nicht stärker.** Mit denselben Regeln spielt er sogar 14 Punkte je Runde
  schlechter, mit angepassten gleich gut. Rechenweg und Messwerte: [Wahrscheinlichkeitsberechnung.md](Wahrscheinlichkeitsberechnung.md).
- **Tichu-Ansage:** Eine einfache Güte der Hand erreichte die Schwelle in 605 Runden kein einziges Mal. Mit der neuen Schätzung gelingen
  im Spiel unter KIs etwa drei von vier kleinen Tichus, das bringt +4,6 ± 2,4 Punkte je Runde.

### Erster Lauf mit der neuen Umgebung

Netz 381 → 256 → 128 → 64 → 1 (139 000 Gewichte), Aufgabe wie beim Mini-Netz: Punktdifferenz nach einem Zug schätzen, den besten
Zug spielen. Reines Selbstspiel, ohne menschliche Partien und ohne Suche. Ansagen, Schupfen, Wunsch, Drache und Bomben außer der
Reihe kommen weiter von H1.

| Rechenzeit | Runden    | Punkte je Runde gegen H1                                        |
|------------|-----------|-----------------------------------------------------------------|
| 1 min      | 40 000    | −10 ± 2                                                         |
| 3 min      | 120 000   | +18 ± 2                                                         |
| 10 min     | 440 000   | +24 ± 2                                                         |
| 25 min     | 1 080 000 | +33 ± 2, nachgemessen über 10 000 Verteilungen: **+31,1 ± 0,9** |

Die zweite Hälfte des Laufs brachte nur noch 2,8 ± 0,9 Punkte, die Kurve wird also flach. Mehr Rechenzeit allein hilft wenig;
gewinnen lässt sich eher bei den Entscheidungen, die noch H1 trifft, mit den menschlichen Partien und mit einem größeren Netz.

## 9. Einsatz in PHP

- `python ai/training/export.py <Lauf>` schreibt das Netz nach `public/api/lib/netweights.php` (2,5 MB). Danach nur diese Datei auf
  den Server laden.
- `net.php` trifft damit alle Entscheidungen. Fehlt `netweights.php`, spielt die KI nach den Regeln in `agent.php`.
- Geprüft: PHP entscheidet wie das Training (`test_engine.py`).
- Dauer (g, bei ausgelastetem Rechner): im Mittel 11 ms je Zug, höchstens 0,3 s, dazu rund 0,1 s zum Laden, wenn PHP die Datei nicht im Speicher hält.
- Auf dem Webspace spielt das Netz ohne Suche. Was die Suche kann, lernt es im Training.

Was welcher Umbau gebracht hat, steht in [KI-Protokoll.md](KI-Protokoll.md).

**Wie viel sind 31 Punkte je Runde?** Gemeint ist der mittlere Vorsprung des eigenen Teams je Runde, samt Tichu. Damit gewinnt
ein Netz 79 % der ganzen Partien bis 1000 Punkte gegen H1 (g, 3200 Partien), mit 62 Punkten 88 % (g, 600 Partien).

## 10. Reihenfolge

| Nr. | Schritt                                            | Ergebnis                                                |
|-----|----------------------------------------------------|---------------------------------------------------------|
| 1   | Engine, H1 und Messung in Python                   | gleiche Entscheidungen wie PHP; echtes Tempo bekannt    |
| 2   | Seite mit den Diagrammen                           | zeigt den kleinen Selbstspiel-Test aus Abschnitt 8 live |
| 3   | Stufe 1 und 2                                      | KI, die von guten Spielern gelernt hat                  |
| 4   | Export nach PHP                                    | erste Netz-KI am echten Tisch                           |
| 5   | Stufe 3                                            | stärkere KI; Entscheidung über Stufe 4 anhand der Kurve |
| 6   | Sammelstelle auf dem Webspace und Paket für Helfer | jeder kann mitmachen                                    |
| 7   | Stufe 4                                            | AlphaZero                                               |

## 11. Risiken

| Risiko                                                                                  | Gegenmaßnahme                                                    |
|-----------------------------------------------------------------------------------------|------------------------------------------------------------------|
| Regeln der Brettspielwelt weichen von unseren ab (z. B. kleines Tichu vor dem Schupfen) | beim Einlesen prüfen, betroffene Entscheidungen auslassen        |
| KI spielt gegen sich selbst gut, mit Menschen schlecht                                  | menschliche Züge bleiben im Training; Übereinstimmung beobachten |
| Netz lernt im Kreis und vergisst                                                        | ältere Netze als Gegner, feste Referenz H1                       |
| Eingabe enthält versehentlich verdeckte Karten                                          | Test: andere Verteilung der verdeckten Karten, gleiche Eingabe   |
