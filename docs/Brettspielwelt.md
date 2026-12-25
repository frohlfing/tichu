# Daten der Brettspielwelt

Tichu-Partien des Spiele-Portals "Brettspielwelt", die Grundlage für das Vortraining in `NNet.md`.

| Ort                          | Inhalt                                                                      | Größe   |
|------------------------------|-----------------------------------------------------------------------------|---------|
| `data/bsw/tichulog/JJJJ.zip` | Logdateien wie heruntergeladen, eine je Partie, 2007-01 bis 2025-07         | 7 GB    |
| `data/bsw/bsw.sqlite`        | daraus erzeugte Datenbank: 2,4 Mio. Partien, 22,5 Mio. Runden               | 24,6 GB |

## Skripte

Sie laufen in der Python-Umgebung `ai/.venv`. Einmalig einrichten, im Projektroot:

```
py -3.13 -m venv ai/.venv
ai\.venv\Scripts\python -m pip install -r ai/requirements.txt
```

Danach im Projektroot mit `ai\.venv\Scripts\python` aufrufen:

| Skript                                            | Aufgabe                                                                              |
|---------------------------------------------------|--------------------------------------------------------------------------------------|
| `ai/bsw/download.py --ym1 2025-08 --ym2 2025-12`  | Lädt Logdateien von `tichulog.brettspielwelt.de`; vorhandene werden übersprungen     |
| `ai/bsw/import.py --ym1 2025-08 --ym2 2025-12`    | Liest die Logdateien ein, prüft sie nach den Spielregeln und schreibt die Datenbank  |
| `ai/bsw/report.py`                                | Gibt alle Zahlen aus, auf die sich dieses Dokument bezieht; liest die Datenbank nur  |
| `ai/training/prepare.py`                          | Wählt Partien fürs Vortraining aus und wandelt sie um                                |

- Ohne Zeitraum gilt 2007-01 bis heute. Der vollständige Import dauerte rund 20 Stunden. Auch nach einem kleinen Zeitraum werden
  Erfahrung und Gewinnquote über **alle** Partien neu berechnet.
- Mit `--path` und `--database` lässt sich der Import gefahrlos an einem Ausschnitt und einer eigenen Datenbank ausprobieren.

Der Bericht hat fünf Teile, die sich einzeln aufrufen lassen, zum Beispiel `report.py bestand auswahl`. Alle zusammen dauern auf dem
Notebook einige Minuten:

| Teil       | Inhalt                                                                     |
|------------|----------------------------------------------------------------------------|
| `bestand`  | Partien, Runden, Stiche, Fehler, Partien je Jahr                           |
| `punkte`   | Punktdifferenz je Runde, Punktestand der Partie                            |
| `spieler`  | Erfahrung der Spieler, unsinnige Tichu-Ansagen                             |
| `auswahl`  | Was je nach verlangter Erfahrung und Gewinnquote übrig bleibt              |
| `training` | Was davon in der Stichprobe zum Lernen steckt (`data/training/human.npz`)  |

## Was in den Daten steckt

Teile `bestand` und `spieler`:

- 2.397.550 Partien, davon 2.317.858 fehlerfrei und 2.160.767 zusätzlich ohne Spielerwechsel
- 22.458.253 Runden, davon 22.000.148 in fehlerfreien Partien; dort im Mittel 9,5 Runden je Partie, 11 Stiche und 56 Spielzüge (samt
  Passen) je Runde
- 128.462 Spieler. Die Hälfte hatte bei ihrer letzten Partie höchstens eine gewertete Partie hinter sich, nur 9 % mindestens 100.
  Gespielt haben trotzdem vor allem die Erfahrenen: In 62 % der fehlerfreien Partien ohne Spielerwechsel hatten alle vier schon
  mindestens 50 Partien hinter sich.

**Fehlerhafte Partien:** 66.718 wurden nicht zu Ende gespielt, 11.015 enthalten eine fehlerhafte Runde, bei 1.959 ging es nach
dem Sieg noch weiter. Bei den Runden ist fast immer der notierte Punktestand falsch (19.622 von 20.495). Die Daten sind also sauber:
97 % der Partien sind fehlerfrei, man kann die übrigen einfach weglassen.

**Verteilung über die Jahre:** Die meisten Partien stammen aus 2011 bis 2013, seit 2022 sind es unter 20.000 im Jahr. Eine Stichprobe
geht deshalb über den ganzen Zeitraum, damit sie nicht nur eine Phase zeigt.

**Punktdifferenz je Runde** (Teil `punkte`), der Wert, den das Netz vorhersagt: Sie streut mit einer Standardabweichung von 214 Punkten.

| Anteil der Runden | Punktdifferenz    |
|-------------------|-------------------|
| 50 %              | −160 bis 180      |
| 90 %              | −310 bis 340      |
| 98 %              | −400 bis 400      |
| 99 %              | −480 bis 490      |
| alle              | −700 bis 700      |

- **Häufungen** gibt es bei ±300 (Doppelsieg mit Tichu, zusammen 11,5 % der Runden), ±200 (Doppelsieg, 8,6 %) und ±400 (Doppelsieg mit
  großem oder zwei Ansagen, 6,6 %). Ansagen und Doppelsiege entscheiden also mehr als die Punkte in den Stichen.
- **Eine einzelne Runde sagt wenig aus.** Das Netz braucht sehr viele davon.
- **Skalierung:** Für das Training werden die Punkte durch 100 geteilt, dann liegen 98 % der Werte zwischen −4 und 4.
- Der Mittelwert liegt bei +7, nicht bei null: Team 20 schneidet etwas besser ab. Den Grund kennen wir nicht. Beim Lernen wird jede Runde
  aus Sicht des jeweiligen Spielers betrachtet.

## Auswahl zum Lernen

Die Zahlen dazu liefern die Teile `auswahl` und `training`. Fürs Vortraining wird nur ein kleiner Teil genutzt: **1.066.041 von 22,5 Mio. Runden**, knapp 5 %. Die Auswahl läuft in drei
Schritten.

### 1. Welche Partien?

`ai/training/prepare.py` wählt sie aus der Datenbank aus und schreibt die Runden ohne Spielernamen nach
`data/training/human.npz`.

- **Stichprobe:** 80 zufällige Blöcke zu 2500 Partien (`--games 200000`), verteilt über den ganzen Zeitraum. Von 198.975
  durchgesehenen Partien passen 114.568. Die Reihenfolge der Blöcke ist fest; eine größere Zahl setzt die Auswahl fort.
- **Fehlerfrei** (`error_code = 0`): zu Ende gespielt, alle Züge regelgerecht, Punkte stimmen.
- **Erfahrung** (`games.min_experience >= 50`): Alle vier Spieler hatten vorher schon mindestens 50 Partien gespielt.
  Gezählt werden nur fehlerfreie Partien ohne Spielerwechsel, ebenso bei der Gewinnquote.
- **Phönix** (`rounds.is_phoenix_low = 0`): Einzelne Runden fallen weg, wenn der Phönix darin auf dem niedrigeren Rang liegt. Das
  kennen unsere Regeln nicht.

#### Warum mindestens 50 Partien?

Die Grenze ist ein Kompromiss, kein gemessenes Optimum. Ob das Netz mit 20 oder 200 besser lernt, ist nicht ausprobiert.

- **Dafür spricht:** Wir lernen nur von Spielern mit mehr als 50 % Gewinnquote, und nach wenigen Partien ist diese Quote vor allem
  Glück. Wer auf Dauer nur 40 % gewinnt, liegt nach 20 Partien trotzdem mit 13 % Wahrscheinlichkeit über der Hälfte, nach 50
  Partien mit 6 %, nach 100 mit 2 %.
- **Was es kostet:** Ab 20 Partien gäbe es rund 1,64 Mio. passende Partien, ab 50 sind es 1,34 Mio., ab 100 noch 1,06 Mio. (fehlerfrei
  und ohne Spielerwechsel, Teil `auswahl`). Da nur eine Stichprobe von rund 115.000 Partien benutzt wird, ist die Menge
  kein Engpass; auch eine strengere Grenze wäre möglich.
- **Was es bringt:** Die Spieler werden mit strengerer Grenze im Mittel etwas besser, aber nur langsam:

| Erfahrung aller vier ab | Partien ohne Spielerwechsel | mittlere Gewinnquote aller | Plätze über 50 % Gewinnquote |
|-------------------------|-----------------------------|----------------------------|------------------------------|
| 0                       | 2.160.767                   | 48,2 %                     | 45 %                         |
| 20                      | 1.635.398                   | 50,0 %                     | 49 %                         |
| **50**                  | **1.343.438**               | **50,5 %**                 | **51 %**                     |
| 100                     | 1.058.460                   | 51,1 %                     | 53 %                         |
| 500                     | 355.528                     | 52,3 %                     | 59 %                         |
| 1000                    | 141.718                     | 52,8 %                     | 62 %                         |

Die Gewinnquote hängt auch von Partner und Gegnern ab. Unter lauter starken Spielern gewinnt trotzdem immer nur ein Team.

### 2. Von welchen Spielern lernt das Netz?

- Nur von Spielern mit einer bisherigen Gewinnquote von über 50 % (`players_rounds.win_rate > 0.5`). Die anderen spielen in der
  Runde mit, ihre Entscheidungen werden aber nicht gelernt.
- Hat jemand in einer Runde unsinnig Tichu angesagt, zählen auch dessen Entscheidungen in dieser Runde nicht. Unsinnig heißt: Ein
  anderer war schon fertig (`is_tichu_suicidal`), oder die Ansage kam verfrüht, ohne direkt danach
  selbst Karten auszuspielen (`is_tichu_premature`). Das ist selten: 2.034 und 261.088 von 19,5 Mio. Ansagen, zusammen 1,3 %.
- Übrig bleibt rund die Hälfte der Plätze. In 89 % der Runden ist mindestens ein solcher Spieler dabei.

### 3. Welche Entscheidungen?

`ai/training/pretrain.py` spielt die Runden nach (`lib/human.py`) und lernt daraus.

- Großes und kleines Tichu, Schupfen, Ausspielen und Passen, Wunsch, Drache verschenken und Bomben außer der Reihe.
- Beim Ausspielen zählen nur Situationen mit mehr als einer Möglichkeit.
- Zu jeder Entscheidung lernt das Netz, wie die Runde ausging und was der Mensch gewählt hat.
- Rund 0,7 % der Runden fallen noch heraus, weil sie sich mit unseren Regeln nicht genau nachspielen lassen.
- Die letzten 1500 Runden dienen nur zur Kontrolle.

## Was noch möglich wäre

- **Mehr Daten:** Die Bedingungen erfüllen insgesamt 1.389.565 Partien, genutzt ist davon nur ein Bruchteil.
- **Spielstand der Partie:** Das Netz kennt nur die laufende Runde, nicht den Stand bis 1000 Punkte. Kurz vor Schluss kann das
  wichtig sein, etwa für ein riskantes Tichu bei großem Rückstand. Der Stand zu Beginn jeder Runde steht in `rounds.score_cum_20`
  und `score_cum_31`. Sinnvoll wäre der Abstand zum Ziel, logarithmisch: `log(1000 - score_cum)`. Dann zählen 50 Punkte kurz vor
  dem Ziel mehr als am Anfang. Zum Skalieren: Mittelwert 6,269, Standardabweichung 0,803 (Teil `punkte`).
- **Spielerwechsel:** Partien, in denen jemand unterwegs ausgetauscht wurde, sind nicht ausgeschlossen (46.127 der passenden
  Partien, 3.981 in der Stichprobe). Fürs Lernen stört das nicht: Jede Runde wird für sich betrachtet, und die
  Gewinnquote gehört zum Spieler, der in dieser Runde am Platz saß.
