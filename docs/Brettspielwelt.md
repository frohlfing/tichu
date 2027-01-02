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
| `ai/bsw/report.py`                                | Wertet die Datenbank aus: alle Zahlen, auf die sich dieses Dokument bezieht          |
| `ai/training/prepare.py`                          | Wählt Partien fürs Vortraining aus und wandelt sie um                                |

- Ohne Zeitraum gilt 2007-01 bis heute. Der vollständige Import dauerte rund 20 Stunden. Auch nach einem kleinen Zeitraum werden
  Erfahrung und Gewinnquote über **alle** Partien neu berechnet.
- Mit `--path` und `--database` lässt sich der Import gefahrlos an einem Ausschnitt und einer eigenen Datenbank ausprobieren.

**Auswertung ansehen:** http://tichu.test/dev/report/bsw.php, auf dem eigenen Rechner. Die Seite rechnet nicht selbst, sie zeigt nur, was
`report.py` nach `data/bsw/report.json` geschrieben hat. Nach einem Import oder einer neuen Stichprobe deshalb `report.py` noch einmal
aufrufen, das dauert einige Minuten. Die sieben Teile lassen sich auch einzeln neu berechnen, zum Beispiel `report.py bestand auswahl`:

| Teil       | Inhalt                                                                     |
|------------|----------------------------------------------------------------------------|
| `bestand`  | Partien, Runden, Stiche, Fehler, Partien je Jahr                           |
| `punkte`   | Punktdifferenz je Runde, Punktestand der Partie                            |
| `spieler`  | Erfahrung der Spieler, unsinnige Tichu-Ansagen                             |
| `auswahl`  | Was je nach verlangter Erfahrung und Gewinnquote übrig bleibt              |
| `ziehung`  | Wie viele Runden je Vorbild nötig sind, um auf eine bestimmte Menge zu kommen |
| `training` | Was davon in der Stichprobe zum Lernen steckt (`data/training/bsw-sample-v3.npz`)  |
| `vergleich` | Ob die Stichprobe zur Gesamtheit passt (`ai/bsw/sample.py`)               |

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

## Die Stichproben zum Lernen

Die Netze lernen nicht aus allen Partien, sondern aus einer Stichprobe von rund einer Million Runden. Davon gab es bisher drei Versionen, sie liegen
in `data/training/`:

| Stichprobe                   | Gezogen wurden                          | Runden    | aus so vielen Partien | Vorbilder | Netze                                          |
|------------------------------|-----------------------------------------|-----------|-----------------------|-----------|------------------------------------------------|
| `bsw-sample-v1.npz`          | 80 zufällige Blöcke der Datenbank       | 1.066.041 | 114.568               | 5.639     | alle bis `nnet-290k-v6a` und `human-316k-v1`   |
| `bsw-sample-v2.npz`          | bis zu 22 ganze Partien je Vorbild      | 1.000.000 | 126.600               | 7.654     | `human-316k-v2` und `nnet-290k-v6b`            |
| **`bsw-sample-v3.npz`**      | bis zu 256 einzelne Runden je Vorbild   | 1.000.000 | 433.842               | 7.652     | alle ab `human-316k-v3` und `nnet-290k-v7a`    |

Aktuell ist v3. Aus v1 und v2 lernt kein Netz mehr. `prepare.py` braucht sie nur noch, damit in den Prüfpartien keine Runde steht, aus der schon ein
Netz gelernt hat.

### Gemeinsame Grundlagen

Kurz gefasst:

1. Infrage kommen Partien ohne Fehler und ohne Spielerwechsel, in denen **alle vier Spieler erfahren** sind.
2. **Vorbilder** sind die erfolgreichen unter ihnen. Mindestens eins muss am Tisch sitzen.
3. Aus diesen Partien wird die Stichprobe gezogen. Wie, unterscheidet die drei Versionen.
4. Runden, die gegen unsere Hausregeln verstoßen, fallen weg.
5. Alle übrigen Runden werden nachgespielt. Gelernt wird nur aus den Entscheidungen der Vorbilder.

#### Welche Partien?

`ai/training/prepare.py` wählt sie aus der Datenbank aus und schreibt die Runden ohne Spielernamen nach `data/training/`. v1 entstand noch ohne die
Prüfung auf Spielerwechsel und Hausregeln.

- **Fehlerfrei** (`error_code = 0`): zu Ende gespielt, alle Züge regelgerecht, Punkte stimmen.
- **Ohne Spielerwechsel** (`player_changed = 0`): Alle vier blieben bis zum Ende am Tisch.
- **Erfahrung** (`games.min_experience >= 50`): Alle vier Spieler hatten vorher schon mindestens 50 Partien gespielt.
  Gezählt werden nur fehlerfreie Partien ohne Spielerwechsel, ebenso bei der Gewinnquote.
- **Phönix** (`rounds.is_phoenix_low = 0`): Einzelne Runden fallen weg, wenn der Phönix darin auf dem niedrigeren Rang liegt. Das
  kennen unsere Regeln nicht. Erkennbar ist es nur, wenn danach jemand etwas spielt, das sonst nicht möglich wäre. Die übrigen Fälle
  bleiben und gelten als höherer Rang.
- **Hausregeln** (`breaks_house_rules()`): Ebenso fallen einzelne Runden weg, in denen etwas vorkommt, das es bei uns nicht gibt oder
  das kein gutes Vorbild ist: Mah Jong ohne Wunsch, ein kleines Tichu vor dem Ende des Schupfens, Tichu trotz Tichu des Partners,
  Tichu, obwohl schon jemand fertig ist (`is_tichu_suicidal`; in der Brettspielwelt möglich, bei uns gesperrt). Ganze
  Partien wegzulassen wäre zu streng, rund drei Viertel enthalten mindestens eine solche Runde.

#### Warum mindestens 50 Partien?

Je mehr Erfahrung alle vier Spieler haben müssen, desto besser sind sie im Mittel, aber desto weniger Partien und Spieler bleiben. Die
durchschnittliche Gewinnquote steigt anfangs steil, danach nur noch flach. Legt man je eine Gerade durch den Anfang (0 bis 30 Partien) und
das Ende (400 bis 1000), schneiden sie sich **bei 50 Partien** (Teil `auswahl`). Bis dahin lohnt sich eine strengere Grenze am meisten.
Ob das Netz mit 20 oder 200 besser lernt, ist nicht ausprobiert.

- **Dafür spricht:** Wir lernen nur von Spielern mit mehr als 50 % Gewinnquote, und nach wenigen Partien ist diese Quote vor allem
  Glück. Wer auf Dauer nur 40 % gewinnt, liegt nach 20 Partien trotzdem mit 13 % Wahrscheinlichkeit über der Hälfte, nach 50
  Partien mit 6 %, nach 100 mit 2 %.
- **Was es kostet:** Ab 20 Partien gäbe es rund 1,64 Mio. passende Partien, ab 50 sind es 1,34 Mio., ab 100 noch 1,06 Mio. (fehlerfrei
  und ohne Spielerwechsel, Teil `auswahl`). Da nur eine Stichprobe von einer Million Runden benutzt wird, ist die Menge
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

**Ändert sich das Spielverhalten?** Gemessen an den 26 Kriterien aus `ai/training/lib/criteria.py` (NNet.md, Spielverhalten) kaum. Ausgezählt
wurden 912.108 Runden aus `bsw-sample-v1`:

| Kriterium (Anteil in %)                                | ab 50 | ab 200 | ab 1000 | Quote bis 50 % | 50 bis 55 % | über 60 % |
|--------------------------------------------------------|-------|--------|---------|----------------|-------------|-----------|
| Gegner bekommt beim Schupfen den Hund                  | 19,1  | 17,0   | 14,5    | 27,1           | 20,9        | 17,6      |
| kein großes Tichu trotz mindestens drei Topkarten      | 21,3  | 20,4   | 21,0    | 39,4           | 22,8        | 19,3      |
| Partner bekommt eine Karte unter 10                    | 24,9  | 25,6   | 26,3    | 17,8           | 22,4        | 28,3      |
| mittlere Abweichung aller Kriterien zu „ab 50“         | –     | 0,4    | 0,7     |                |             |           |

- Die Spalten nach Erfahrung zählen nur Vorbilder (Gewinnquote über 50 %), die nach Gewinnquote alle Spieler ab 50 Partien.
- Der große Unterschied liegt bei der Gewinnquote von 50 %. Dort verläuft die Grenze für die Vorbilder.
- **Die Stichprobe reicht:** Ihre beiden Hälften weichen im Mittel nur um 0,12 Prozentpunkte voneinander ab. Alle Partien auszuwerten
  würde diese Werte kaum verschieben.

#### Von welchen Spielern lernt das Netz?

- Nur von Spielern mit einer bisherigen Gewinnquote von über 50 % (`players_rounds.win_rate > 0.5`). Die anderen spielen in der
  Runde mit, ihre Entscheidungen werden aber nicht gelernt.
- Hat jemand in einer Runde verfrüht Tichu angesagt, ohne direkt danach selbst Karten auszuspielen (`is_tichu_premature`), zählen auch
  dessen Entscheidungen in dieser Runde nicht. Das ist selten: 261.088 von 19,5 Mio. Ansagen, 1,3 %.

#### Welche Entscheidungen?

`ai/training/pretrain.py` spielt die Runden nach (`lib/human.py`) und lernt daraus.

- Großes und kleines Tichu, Schupfen, Ausspielen und Passen, Wunsch, Drache verschenken und Bomben außer der Reihe.
- Beim Ausspielen zählen nur Situationen mit mehr als einer Möglichkeit.
- Zu jeder Entscheidung lernt das Netz, wie die Runde ausging und was der Mensch gewählt hat.
- Rund 0,7 % der Runden fallen noch heraus, weil sie sich mit unseren Regeln nicht genau nachspielen lassen.
- Die letzten 1500 Runden dienen nur zur Kontrolle.

#### Prüfpartien

Was beim Ziehen von v3 nach der Million übrig bleibt, schreibt `prepare.py` nach `data/training/bsw-sample-check.npz`. Runden, deren Partie in der
Stichprobe vorkommt oder die in v1 oder v2 standen, fehlen darin. Es bleiben rund 2.600 Runden, aus denen kein Netz je
gelernt hat. Damit bewertet `ai/training/rate.py` die KI.

### bsw-sample-v1: zufällige Blöcke

Gezogen wurden 80 zufällige Blöcke der Datenbank, also jeweils viele aufeinanderfolgende Partien.

**Was daran nicht gut war:**

- **Vielspieler prägten das Bild:** Die 100 häufigsten Vorbilder lieferten 20 % aller Beispiele.
- **Falsche Vorbilder für unsere Regeln:** Rund 14 % der Runden verstießen gegen unsere Hausregeln. Auch Spielerwechsel waren nicht ausgeschlossen.

### bsw-sample-v2: gleich viele Partien je Vorbild

Für jedes der 7.654 Vorbilder wurden bis zu 22 ganze Partien gezogen, ohne Spielerwechsel und ohne Verstöße gegen die Hausregeln. Die 100
häufigsten Vorbilder lieferten damit nur noch 10 % der Beispiele.

- **Wirkung:** Das Netz wurde nicht stärker, im Mittel aber ein wenig menschlicher (`NNet.md`, Protokoll 21).
- **Was noch störte:** Die Million Runden stammte aus nur 126.600 Partien. Runden einer Partie ähneln sich aber. Deshalb zieht v3 einzelne Runden.

### bsw-sample-v3: gleich viele Runden je Vorbild (aktuell)

| Stichprobe                          | Anzahl    |
|-------------------------------------|-----------|
| Runden                              | 1.000.000 |
| aus so vielen Partien               | 433.842   |
| erfahrene Spieler                   | 16.282    |
| davon Vorbilder                     | 7.652     |
| Plätze, von denen gelernt wird      | 60 %      |

Die Zahlen liefern die Teile `auswahl`, `ziehung`, `training` und `vergleich` der Auswertung.

#### Wie viele Runden je Vorbild?

Infrage kommen 1.207.204 Partien mit 11,1 Mio. Runden und 7.654 Vorbildern. Manche haben darin nur eine Handvoll Runden, eines hat 234.296.
Zöge man einfach zufällige Runden, prägten die Vielspieler das Bild: Die 100 häufigsten Vorbilder lieferten dann 20 % aller Beispiele.
Deshalb werden **je Vorbild gleich viele Runden** gezogen. So lernt das Netz eher das, worin sich viele gute Spieler einig sind, als den
Stil einzelner. Teil `ziehung`:

| höchstens so viele Runden je Vorbild | Runden insgesamt | aus so vielen Partien | Beispiele der 100 häufigsten Vorbilder |
|--------------------------------------|------------------|-----------------------|----------------------------------------|
| 100                                  | 542.076          | 274.722               | 9,5 %                                  |
| 200                                  | 975.591          | 414.621               | 9,8 %                                  |
| **256**                              | 1.191.362        | 473.092               | 9,9 %                                  |
| 500                                  | 1.994.113        | 648.909               | 10,3 %                                 |
| alle                                 | 11.142.894       | 1.207.204             | 19,9 %                                 |

- **Einzelne Runden statt ganzer Partien:** Runden einer Partie ähneln sich, denn es sind dieselben Spieler und ein zusammenhängender
  Spielstand. Verteilt auf viele Partien sagen gleich viele Runden mehr aus. Im Mittel sind es 2,3 Runden je Partie.
- **Rein zufällig:** Jede Runde eines Vorbilds hat dieselbe Chance. Reihum eine Runde je Partie zu nehmen, ergäbe noch mehr Partien, würde
  aber Runden aus kurzen Partien bevorzugen und so die Spielstände verzerren.
- **Wer weniger hat, ist mit allen Runden dabei**, das betrifft rund ein Drittel der Vorbilder.
- **Gelernt wird von allen Vorbildern einer gezogenen Runde**, nicht nur von dem, für das sie gezogen wurde. Vielspieler kommen dadurch noch
  etwas häufiger vor, aber nur halb so stark wie ohne die Ziehung.
- **Reserve:** Gezogen werden 1.190.000 Runden, denn rund 15 % fallen danach noch weg (Hausregeln, Phönix). Der Rest über einer Million wird
  abgeschnitten. Zwei Vorbilder mit sehr wenigen Runden fehlen dadurch.
- **Kontrolle:** Runden derselben Partie stehen beieinander. So stammt keine der letzten 1500 Runden, die zur Kontrolle dienen, aus einer
  Partie, aus der auch gelernt wird.
- Der Zufall ist fest eingestellt: Derselbe Aufruf zieht dieselben Runden.

#### Passt die Stichprobe zur Gesamtheit?

Im Grunde muss jede Variable zur Gesamtheit passen, auch eine, an die niemand denkt. Dafür sorgt die reine Zufallsziehung. Teil `vergleich`
kontrolliert das an 66 Merkmalen: Ansagen und ihr Erfolg, Blatt, Schupfkarten, Handkarten, schon gespielte Karten der Runde, ausgespielte
Karten, Bomben, Wünsche, Drache, Doppelsiege, Ergebnis der Runde, Punktestand, Nummer der Runde, Gewinnquote, Erfahrung und Jahr. Ein Auszug:

| Merkmal                                   | Gesamtheit | alle Vorbilder zählen gleich | Stichprobe |
|-------------------------------------------|------------|------------------------------|------------|
| großes Tichu                              | 12,94 %    | 11,19 %                      | 11,16 %    |
| kleines Tichu                             | 13,17 %    | 13,43 %                      | 13,47 %    |
| Partner bekommt Ass, Drache oder Phönix   | 38,72 %    | 37,46 %                      | 37,46 %    |
| am Zug mit 11 bis 14 Handkarten           | 47,80 %    | 47,75 %                      | 47,78 %    |
| am Zug, 42 bis 55 Karten schon gespielt   | 13,65 %    | 13,98 %                      | 13,95 %    |
| Doppelsieg                                | 23,78 %    | 23,81 %                      | 23,60 %    |
| mittlere Nummer der Runde                 | 5,47       | 5,51                         | 5,51       |
| gepasst                                   | 52,43 %    | 52,57 %                      | 52,57 %    |
| Wunsch 2 bis 9                            | 77,65 %    | 79,89 %                      | 80,01 %    |
| ein Team ab 800 Punkten                   | 19,34 %    | 19,14 %                      | 19,40 %    |
| Erfahrung ab 1.000 Partien                | 52,49 %    | 28,28 %                      | 28,30 %    |
| Jahr ab 2016                              | 24,50 %    | 13,18 %                      | 13,12 %    |

- **Die Ziehung ist sauber:** Stichprobe und gleich gewichtete Gesamtheit weichen höchstens 0,3 Prozentpunkte voneinander ab. Bei 3 von 66 Merkmalen ist
  der Abstand größer als der doppelte Zufall; so viele wären auch bei einer perfekten Ziehung zu erwarten.
- **Gewollt anders** als die ungewichtete Gesamtheit sind Erfahrung, Jahr und damit etwas das große Tichu: Dort zählen Vielspieler
  entsprechend mehr. Sie sagen das große Tichu öfter an und spielten häufiger in den späteren Jahren.

## Was noch möglich wäre

- **Mehr Daten:** Die Bedingungen erfüllen insgesamt 11,1 Mio. Runden mit mindestens einem Vorbild, genutzt sind davon 9 %.
- **Anderer Maßstab für den Spielstand:** Der Stand vor jeder Runde (`rounds.score_cum_20`, `score_cum_31`) wird inzwischen mitgelernt.
  Denkbar wäre dazu der Abstand zum Ziel, logarithmisch: `log(1000 - score_cum)`. Dann zählen 50 Punkte kurz vor dem Ziel mehr als am
  Anfang. Zum Skalieren: Mittelwert 6,269, Standardabweichung 0,803 (Teil `punkte`).
