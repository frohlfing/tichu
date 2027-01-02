# Das neuronale Netz (NNet)

Aufbau, Training, Ergebnisse und Protokoll der lernenden KI.

- [Überblick](#überblick): wie das heutige Netz aufgebaut ist und womit es trainiert wird
- [Generation 1.1](#generation-11): Stand, Agenten, Architektur, Training, Messen, Ergebnisse, Erkenntnisse, Einsatz, Protokoll
- [Generation 1.2](#generation-12): Wahl der Referenz
- [Generation 2](#generation-2): neue Messverfahren, Verhalten, neue Eingaben, neues Lernziel, Protokoll
- [Generation 3](#generation-3): Auswahl des Ausgangsnetzes, TD-Lernen, Protokoll
- [Generation 4](#generation-4): Schupf-Wissen, längeres Üben, Mitteln, Protokoll
- [Endbewertung](#endbewertung): gemischte Tische mit Mitspielern voller Eigenarten
- [Generation 5](#generation-5): Verlauf der Runde, Ergebnisse, Pläne für Generation 6 und 7
- [Spätere Ideen](#spätere-ideen): Suche, andere Netzarten
- [Begriffe](#begriffe)

Verwandte Dokumente: [ML-Verfahren.md](ML-Verfahren.md) (wie die KI lernt, ohne ML-Vorkenntnisse),
[Brettspielwelt.md](Brettspielwelt.md) (menschliche Partien und ihre Auswahl),
[Wahrscheinlichkeitsberechnung.md](Wahrscheinlichkeitsberechnung.md) (statistik-v1 und -v2),
[Literatur.md](Literatur.md) (Studienarbeiten und Auswertungen anderer).

## Überblick

So ist das Netz aufgebaut, das heute am Tisch spielt, und so wird es trainiert. Die Kapitel danach erzählen der Reihe nach, wie es
dazu kam; „Architektur“ und „Training“ von Generation 1.1 beschreiben den damaligen Stand.

### Zwei Netze

|                    | KI am Tisch (`tichu-316k-v1`)                                     | Menschenkenner (`human-316k-v3`)                                      |
|--------------------|-------------------------------------------------------------------|-----------------------------------------------------------------------|
| Aufgabe            | entscheidet alles für die KI                                      | schätzt, was gute Menschen tun würden                                 |
| Einsatz            | am Tisch                                                          | rechnet beim Training mit, Gegner in Messungen; nie am echten Tisch         |
| Bedeutung der Note | Wie sehr verbessert die Runde die Chance, die Partie zu gewinnen? | nur im Vergleich: je höher, desto mehr Menschen würden so entscheiden |
| lernt aus          | Selbstspiel, Entscheidungen der Vorbilder, eigenen Fehlern        | Entscheidungen der Vorbilder                                          |

**Aufbau:** beide 472 Eingaben → 512 → 128 → 64 → **1 Ausgang**, zusammen 316.161 Parameter.

- **Eingaben:** die Spielsituation direkt nach einer möglichen Entscheidung, nur mit dem Wissen des Spielers: 400 wie in der
  Generation 1.1 ([Architektur](#architektur)), dazu drei für eigene Farbbomben, 18 für den Spielstand der Partie und 51 dafür,
  welche Schupfkarte von wem kam.
- **Ausgang:** eine Note für diese Situation.
- **Entscheiden:** Das Netz bewertet jede erlaubte Möglichkeit einzeln, die beste Note gewinnt. Bei fünf möglichen Zügen rechnet es
  also fünfmal.

### Womit trainiert wird

**Menschenkenner:** Er lernt aus der Stichprobe von 1.000.000 Runden ([Brettspielwelt.md](Brettspielwelt.md)). Je Entscheidung sieht er die
Wahl des Vorbilds und bis zu elf andere Möglichkeiten. Sollwert: 100 % für die Wahl des Vorbilds, 0 % für die übrigen.

**KI am Tisch:** Sie spielt 8000 Runden, macht damit viele Lernschritte, spielt wieder und so fort. In einem **Lernschritt** sieht sie drei
Stapel Beispiele, vergleicht ihre Noten mit den Sollwerten und verstellt alle Parameter ein kleines Stück. Alle drei Stapel wirken auf
denselben Ausgang:

| Stapel              | Beispiele                                                                                                      | Sollwert                                                                                     | Gewicht des Fehlers    |
|---------------------|----------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------|------------------------|
| **1. Selbstspiel**  | 2048 Situationen aus eigenen Runden                                                                            | Ergebnis der Runde, bei jeder früheren Entscheidung zur Hälfte mit den eigenen späteren Noten gemischt (`trace`) | 1                      |
| **2. Vorbilder**    | 256 Entscheidungen aus der Stichprobe, die Hälfte davon gezielt aus acht benannten Kriterien (`cases`)         | die Wahl des Vorbilds bekommt die höchste Note                                               | 0,1 (`humans`)         |
| **3. Eigene Fehler** | 128 Situationen aus eigenen Runden, in denen die KI anders wählt als vermutlich mindestens 90 % der Menschen   | die vermutete Wahl der Menschen bekommt die höchste Note                                     | 0,03 (`corrections`)   |

**Verfahren:** Adam. Der Fehler ist bei Stapel 1 der quadratische Abstand zum Sollwert, bei Stapel 2 und 3 und beim Menschenkenner die
Kreuzentropie.

### Der Menschenkenner

Der Menschenkenner ist ein eigenes Netz, der Lauf heißt `human-316k-v3`. Er schätzt, was gute Menschen in einer Spielsituation tun würden.

**Entstehung:** durch überwachtes Lernen, ohne Selbstspiel: Die richtige Antwort, die Wahl des Menschen, steht schon fest. Von Grund auf neu trainiert, mit zufälligen Startgewichten und nicht aus `behavior-279k-v1` weitergelernt. Dasselbe Programm
(`pretrain.py`, mit `--choice`) lief einmal durch die Stichprobe von 1 Mio. Runden, gut eine Stunde. Vor ihm gab es drei Fassungen mit derselben Aufgabe, jede ebenfalls neu
trainiert. Zum ersten Mal eingesetzt wurde ein Menschenkenner in Generation 3.4:

| Schritt        | Menschenkenner                       | neu daran                                                                 | Aufgabe                                             |
|----------------|--------------------------------------|---------------------------------------------------------------------------|-----------------------------------------------------|
| 3.4            | `human-290k-v1`                      | lernt nur noch die Wahl; vorher schätzte `behavior-279k-v1` die Einigkeit | gewichtet die Vorbilder nach Einigkeit              |
| 3.5            | derselbe                             |                                                                           | findet auch die eigenen Fehler der KI               |
| 3.6            | `human-316k-v1`                      | echter Spielstand und Herkunft der Schupfkarten                           | wie 3.5                                             |
| 3.7            | `human-316k-v2`                      | gleich viele Partien je Vorbild                                           | wie 3.5                                             |
| ab 3.8         | `human-316k-v3`                      | gleich viele Runden je Vorbild                                            | wie 3.5, bei 4.2 auch Übungspartner                 |

**Warum lernt er das Ergebnis der Runde nicht mit?** Er soll nur eine Frage beantworten: Wie viele gute Menschen würden so entscheiden?

- **Zwei verschiedene Fragen:** Wie gut ein Zug ist und wie viele Menschen ihn wählen, ist nicht dasselbe. Bringen zwei Züge fast gleich viele Punkte, können
  trotzdem 95 % der Menschen denselben wählen. Für das Ergebnis müssten ihre Noten dann fast gleich sein, für die Wahl weit auseinander liegen.
- **Ein Ausgang kann nur eine Frage sauber beantworten.** Bei `behavior-279k-v1` ist die Note ein Kompromiss aus beiden, das Nachahmen zählt dort nur mit
  Gewicht 0,1. Der Abstand zwischen zwei Noten sagt dann nicht mehr genau, wie einig sich Menschen sind.
- **Beobachtet wurde dazu:** Wo `behavior-279k-v1` 95 bis 99 % Einigkeit schätzte, wählten nur 88,7 % der Menschen so, bei über 99 % nur 95,0 %. Beim ersten
  Menschenkenner waren es 96,9 % (geschätzt 97,4 %) und 99,7 % (geschätzt 99,8 %). Ein Teil der Verbesserung kommt davon, dass gleichwertige Karten seither
  zusammengezählt werden (Protokoll 18). Getrennt gemessen wurde das nicht.
- **Das Ergebnis fehlt niemandem:** Wie gut eine Spielsituation ist, lernt die KI am Tisch selbst im Selbstspiel.

**Unterschied zu den `behavior`-Netzen:** Bis auf 72 zusätzliche Eingaben ist der Aufbau gleich, beide geben einer Spielsituation eine Note. **Verschieden ist das Lernziel**, und
deshalb bedeutet die Note etwas anderes.

|                | `behavior-279k-v1`                                              | Menschenkenner                                       |
|----------------|-----------------------------------------------------------------|------------------------------------------------------|
| lernt aus      | Partien der Brettspielwelt, ohne Selbstspiel                    | ebenso                                               |
| schätzt        | wie gut eine bestimmte Spielsituation ist                       | wie viele gute Menschen sich so entscheiden würden   |
| **Lernziel**   | das Ergebnis der Runde; dazu soll die Wahl des Menschen die höchste Note bekommen | nur die Wahl des Menschen          |
| wozu           | Startpunkt für das Selbstspiel                                  | Maßstab: Was ist üblich, und wie einig sind sich alle? |

**Wie er am Tisch sitzen kann:** Er gibt jeder erlaubten Möglichkeit eine Note. Daraus ergibt sich, welcher Anteil guter Menschen sie wohl wählen würde. Spielt er
mit, nimmt er immer die beliebteste Möglichkeit, bei Zügen ebenso wie beim Schupfen, Ansagen, Wünschen und bei Bomben. Er spielt also wie ein Durchschnitt guter Menschen, ohne
Ausrutscher und ohne eigenen Stil.

**Wo er mitspielt:**

- in Messungen als Gegner („gegen Menschenkenner“)
- bei `nnet-316k-v2b` und `nnet-316k-v2c` als Übungspartner (`share_human`): in 30 % der Partien als Gegner, in der Hälfte davon auch als Partner. Er selbst
  lernt dabei nichts dazu, seine Gewichte bleiben fest.
- in der [Endbewertung](#endbewertung) als Grundlage der menschlichen Typen

### Was der Menschenkenner beiträgt

- **Stapel 2:** Er schätzt, wie einig sich Menschen sind. Bis 50 % für die beliebteste Wahl zählt ein Beispiel gar nicht, bei 75 % halb,
  bei 100 % voll.
- **Stapel 3:** Er findet die Fehler. Hier gilt eine feste Grenze von 90 %.
- **Stapel 1:** Diesen Sollwert beeinflusst er nicht.

**Wie er entstand:**

1. **Generation 1.1, Protokoll 4:** `behavior-…` lernt aus menschlichen Runden, dient aber nur als Startpunkt des Selbstspiels. Es lernt
   die Wahl der Menschen und das Ergebnis der Runde zugleich, mit demselben Ausgang.
2. **Protokoll 17:** Das Selbstspiel hatte manches davon wieder verlernt. Seither bleiben die Vorbilder als Stapel 2 dabei.
3. **Protokoll 18:** Um zu schätzen, wie einig sich Menschen sind, diente zuerst `behavior-279k-v1`. Es war sich bei hohen Werten zu sicher.
   Daraus wurde der Menschenkenner, der nur noch die Wahl lernt.
4. **Protokoll 19:** Er sucht die Fehler für Stapel 3.

**Was bestätigt ist** (Kontrolle = gleich lange weitergelernt, aber ohne die Neuerung):

| Schritt                                      | Gewonnen gegen die Referenz | Kontrolle | Fehler (0 bis 1)     | Kontrolle | Urteil                                        |
|----------------------------------------------|-----------------------------|-----------|----------------------|-----------|-----------------------------------------------|
| Vorbilder im Selbstspiel (17)                | 69,2 %                      | 64,6 %    | 0,096                | 0,259     | stärker und menschlicher                      |
| Menschenkenner gewichtet die Vorbilder (18)  | 70,1 %                      | 70,1 %    | 0,098                | 0,087     | kein Gewinn nachgewiesen                      |
| Menschenkenner findet eigene Fehler (19)     | 72,9 %                      | 71,2 %    | 0,069                | 0,097     | menschlicher; stärker, aber nur ein Lauf      |

In Protokoll 19 sank der Anteil der Entscheidungen, in denen die KI trotz Einigkeit abweicht, von 4,4 auf 1,2 %.

### Wo fließen die Kriterien ein?

Ein **Kriterium** ist eine Prüfregel mit zwei Teilen: wann eine Spielsituation dazugehört („Partner hat großes Tichu, und eine Topkarte ist
da“) und welche Wahl dort üblich ist („Topkarte geben“). Die 35 benannten Kriterien stehen in `lib/criteria.py`. Dazu kommen
**automatisch gefundene Fälle** ohne Namen: Situationen, in denen laut Menschenkenner mindestens 90 % der Menschen dasselbe tun würden, die KI
aber etwas anderes tut.

| Stelle                              | Benannte Kriterien                                                   | Automatisch gefundene Fälle                                   |
|-------------------------------------|----------------------------------------------------------------------|---------------------------------------------------------------|
| Eingaben des Netzes                 | nein                                                                 | nein                                                          |
| Stapel 1 (Selbstspiel)              | nein                                                                 | nein                                                          |
| Stapel 2 (Vorbilder)                | acht von 35 (`cases`) wählen die Hälfte der Beispiele aus            | nein                                                          |
| Stapel 3 (eigene Fehler)            | nein                                                                 | ja, das ist der ganze Stapel                                  |
| Messen nach dem Training            | alle 35: Wie oft wählt die KI Unübliches, wie oft der Mensch?        | Anteil der Abweichungen, wo Menschen sich einig wären         |
| Entscheiden am Tisch                | nein                                                                 | nein                                                          |

Kein Kriterium schreibt der KI etwas vor. In Stapel 2 bestimmt es nur, **welche** Situationen häufiger geübt werden. Sollwert ist immer, was
das Vorbild dort wirklich getan hat, auch wenn das unüblich war.

**Wie die Fälle für Stapel 2 gefunden werden:** In der Stichprobe gibt es dafür kein Feld, denn sie enthält nur Karten und Züge. Vor jedem
Lernabschnitt werden 24 zufällige Teile zu je 250 Runden nachgespielt. Bei jeder Entscheidung prüft das Programm alle 37 Kriterien und merkt
sich die zutreffenden, nur im Arbeitsspeicher (`kinds` in `lib/human.py`, ein Bit je Kriterium). Alle Entscheidungen zu den acht
Kriterien bleiben, von den übrigen jede fünfte. Daraus wird je Lernschritt gezogen: 128 beliebige und je 16 aus den acht Kriterien. So kommen
auch seltene Fälle regelmäßig vor. Ein neues Kriterium braucht deshalb keine neue Stichprobe.

Geübt wird, was vorher beim Messen auffiel: Die ersten sechs kamen mit Generation 3.3 dazu, die letzten beiden mit 3.8. Ein neuntes (30, linker Gegner hat großes Tichu und der
Partner bekommt Drache oder Phönix) wurde von Generation 3.8 bis 4.1 geübt und fiel dann weg, weil es keine Schwäche ist ([Protokoll 23](#23--neue-kriterien-üben-und-die-gewichte-vergleichen)).

Die acht geübten Kriterien:

- Partner hat großes Tichu und bekommt keine Topkarte
- Phönix einzeln auf eine Karte bis 10
- Wunsch nach einem Rang, den man selbst noch hat
- Drachen-Stich an den Gegner, der Tichu angesagt hat
- Bombe auf den Stich des Partners
- Bombe auf unter 10 Punkte ohne Not
- auf einer Einzelkarte des Partners bis 8 keine lose Karte bis 10 loswerden
- Partner hat großes Tichu, ein Gegner bekommt den Hund

**Einigkeit, Schwelle oder genauer Wert?** Die Einigkeit ist der Anteil der Menschen, die vermutlich die beliebteste Wahl treffen würden.

| Verwendung                    | Schwelle                                    | Genauer Wert                                                                    |
|-------------------------------|---------------------------------------------|---------------------------------------------------------------------------------|
| Stapel 2                      | keine; bis 50 % ist das Gewicht aber 0      | bestimmt das Gewicht des Beispiels: 75 % zählt halb, 90 % zu 80 %, 100 % voll    |
| Stapel 3                      | 90 %, darunter gilt nichts als Fehler       | bestimmt ebenso das Gewicht, hier also zwischen 80 % und 100 %                  |
| Messen: Anteil der Abweichungen | 90 %                                      | wird nicht verwendet, gezählt wird nur ja oder nein                             |
| Messen: benannte Kriterien    | Einigkeit wird nicht verwendet              | –                                                                               |

**Wie menschlich spielt die KI? Eine Zahl: der Fehler von 0 bis 1.** 0 heißt, sie wählt immer, was gute Menschen üblicherweise tun, 1 heißt nie.
Je einiger sich Menschen bei einer Entscheidung sind, desto mehr zählt sie; wo sie geteilter Meinung sind, zählt sie nichts. Was üblich ist, sagt der
Menschenkenner. Gemessen wird an Partien, aus denen kein Netz gelernt hat (`rate.py`).

| Spieler                                 | Fehler |
|-----------------------------------------|--------|
| Netz am Tisch                           | 0,056  |
| `heuristik-v2`                          | 0,109  |
| `heuristik-v1`                          | 0,244  |
| Referenz, `behavior-selfplay-279k-v2`   | 0,337  |

Die Kriterien zeigen dazu, **wo** die KI anders spielt. Sie sind keine zweite Note.

**Leitgedanke: Einigkeit zeigt, was wichtig ist.** Je einiger sich Menschen bei einem Kriterium sind, desto plausibler ist die übliche Wahl für
sie, und desto mehr stört es, wenn die KI anders spielt. Umso wichtiger ist es, dass sie genau das lernt.

| Stelle                                   | Berücksichtigt? | Wie                                                                                        |
|------------------------------------------|-----------------|--------------------------------------------------------------------------------------------|
| Einzelne Entscheidung, Stapel 2 und 3    | ja              | Einigkeit bestimmt das Gewicht, bei Stapel 3 zusätzlich die Schwelle von 90 %              |
| Auswahl der geübten Kriterien (`cases`)  | von Hand        | nach der Dringlichkeit, siehe unten                                                        |
| Häufigkeit der geübten Kriterien         | möglich         | mehrfach genannte Nummern kommen öfter vor; hilft etwas (Protokoll 23)                     |
| Fehler von 0 bis 1                       | ja              | Einigkeit bestimmt das Gewicht jeder Entscheidung                                          |

Einigkeit allein genügt für die Auswahl nicht: Was die KI schon richtig macht, muss sie nicht üben. Ein brauchbares Maß ist deshalb die
**Dringlichkeit** = Gewicht der Einigkeit × wie viel öfter die KI das Unübliche tut. Das Gewicht ist wie in Stapel 2: 50 % Einigkeit zählt
nichts, 100 % voll. Für das heutige Netz ergibt das (Nummern wie in `cases`):

| Nr. | Kriterium                                                              | Einigkeit | KI unüblich | Mensch unüblich | Dringlichkeit |
|-----|------------------------------------------------------------------------|-----------|-------------|-----------------|---------------|
| 30  | Linker Gegner hat großes Tichu, der Partner bekommt Drache oder Phönix | 75,5 %    | 71,0 %      | 24,5 %          | 23,7          |
| 27  | Partner hat großes Tichu, ein Gegner bekommt den Hund                  | 97,7 %    | 22,7 %      | 2,3 %           | 19,4          |
| 26  | Lose Karte nicht auf der kleinen Einzelkarte des Partners abgelegt     | 76,6 %    | 32,8 %      | 23,4 %          | 5,0           |
| 21  | Wünscht sich einen Rang, den es selbst noch hat                        | 81,5 %    | 21,4 %      | 18,5 %          | 1,8           |

30 zählt seit Protokoll 23 nicht mehr als Schwäche. Alle übrigen liegen unter 1,5. `criteria.py` gibt die Dringlichkeit aus.

**Neue Kriterien finden:** Die automatisch gefundenen Fälle lassen sich zu Gruppen zusammenfassen und als Prüfregel formulieren. So
entstand Kriterium 26. Andere kommen aus eigener Spielerfahrung wie 27 bis 33 zum Schupfen (gezählt ab 0 wie in `cases`; [Protokoll 22](#22--neue-kriterien-aus-den-automatisch-gefundenen-abweichungen)). Neue Kriterien kommen immer ans
Ende der Liste, weil die Einstellungen der Läufe ihre Nummern enthalten.

### Das Verhältnis der drei Stapel

Wie viele Beispiele ein Stapel hat, ist geschätzt und nie verglichen worden. Wie stark er wirkt, bestimmt aber vor allem sein **Gewicht**, denn
aus jedem Stapel zählt der mittlere Fehler. Mehr Beispiele machen diesen Mittelwert nur ruhiger. Die Gewichte wurden grob verglichen, je Wert
mit einem einzigen Lauf:

| Gewicht                | Verglichen     | Am besten |
|------------------------|----------------|-----------|
| Vorbilder (`humans`)   | 0; 0,03; 0,1; 0,3 | 0,1       |
| eigene Fehler (`corrections`) | 0; 0,03; 0,1 | 0,03    |

Protokoll 23 hat Werte dazwischen geprüft (0,05 und 0,20 sowie 0,01 und 0,06): Mehr Gewicht macht die KI etwas menschlicher und eher
etwas schwächer. Die Unterschiede sind klein, und je Wert gab es nur einen Lauf. Gezieltes Üben der Kriterien wirkt deutlicher.

### heuristik-v2

**Idee:** Ein zweiter Agent mit festen Regeln, die beschreiben, wie gute Menschen spielen. Der `heuristik-v1` bleibt als v1 unverändert.

**Wofür:**

- **Stabile Referenz:** Er ändert sich nicht, auch wenn ein neuer Menschenkenner trainiert wird.
- **Erklärbar:** Zu jeder Entscheidung lässt sich sagen, welche Regeln sie begründen. Spielt die KI anders, sieht man schneller, ob sie einen
  Fehler macht oder ob die Regel zu grob ist.
- **Neue Kriterien:** Eine Regel, bei der sich Menschen sehr einig sind, kann ein Kriterium für die KI werden.

**Wofür nicht:** Er ist nur Gegner und Messlatte. Die KI am Tisch lernt weiter selbst und bekommt keine festen Verhaltensregeln daraus.

**So entscheidet er:** Jede Möglichkeit bekommt Punkte nach benannten Regeln, die meisten Punkte gewinnen. Zwei Regeln für das kleine Tichu
sind zum Beispiel „je Ass“ (Pluspunkte) und „je Zug, den die Hand braucht“ (Minuspunkte). Wie viele Züge eine Hand noch braucht, schätzt
`plan_hand()`. Alle Regeln mit ihren Punkten stehen lesbar in `agents/heuristic_v2_rules.py`.

**Woher die Punkte kommen:** `fit_rules.py` stellt sie so ein, dass die Wahl der Vorbilder aus der Brettspielwelt möglichst wahrscheinlich
wird. Die Regeln selbst sind von Hand formuliert.

**Erst passen oder spielen, dann welche Karte:** Anfangs verlor v2 gegen v1 mit 20 Punkten je Runde, denn er passte zu oft. Spielen von zehn
Menschen sechs eine Karte, aber drei verschiedene, und vier passen, dann ist Passen die häufigste einzelne Wahl, obwohl die Mehrheit spielt.
v2 zählt deshalb zuerst alle Karten zusammen und vergleicht sie mit dem Passen.

**Ergebnis** (28.12.2026):

| Gegner von v2                           | gewonnene Partien | Punkte je Runde |
|-----------------------------------------|-------------------|-----------------|
| `heuristik-v1` (v1)                     | **58,3 ± 1,2 %**  | **+6,0 ± 1,1**  |
| `behavior-selfplay-279k-v2` (Referenz)  | 8,8 ± 0,9 %       | −73,0 ± 1,5     |
| Menschenkenner                          | 5,2 ± 0,7 %       | −83,4 ± 1,4     |

Fehler von 0 (menschlich) bis 1, gemessen an Prüfpartien, die nicht zum Einstellen dienten (`fit_rules.py --check`):

| Entscheidung          | v1    | v2        |
|-----------------------|-------|-----------|
| großes Tichu          | 0,030 | 0,005     |
| Schupfen              | 0,431 | 0,159     |
| kleines Tichu         | 0,074 | 0,033     |
| Zug                   | 0,291 | 0,183     |
| Wunsch                | 0,406 | 0,162     |
| Drache verschenken    | 0,276 | 0,018     |
| Bombe außer der Reihe | 0,179 | 0,001     |
| **alle**              | 0,244 | **0,109** |

- v2 spielt bei jeder Art von Entscheidung menschlicher als v1 und ist etwas stärker.
- Bei Zügen, beim Schupfen und beim Wunsch bleibt der größte Rest. Einfache Punkte je Regel erfassen nicht, wie die Karten zusammenspielen.

**Messen mit den Referenzen** (`rate.py`):

| Frage          | Messwert                                                                                                                       |
|----------------|--------------------------------------------------------------------------------------------------------------------------------|
| Spielstärke    | gewonnene Partien gegen `behavior-selfplay-279k-v2`, den Menschenkenner, `heuristik-v2` und `heuristik-v1`                     |
| Menschlichkeit | Fehler von 0 bis 1: Anteil der Entscheidungen, die vom Üblichen laut Menschenkenner abweichen, gewichtet mit 2 × Einigkeit − 1 |

Der Menschenkenner ist der Ersatz für erfahrene Menschen am Tisch, `heuristik-v2` die erklärbare Vereinfachung davon.

## Generation 1.1

### Stand

Das stärkste Netz von Generation 1 ist `behavior-selfplay-279k-v2`, gleichauf mit `behavior-selfplay-144k-v2`. Es trifft alle Entscheidungen eines Spielers und gewinnt 96,7
% der Partien gegen den heuristik-v1. Am Tisch spielt inzwischen ein Netz aus [Generation 4](#generation-4),
`tichu-316k-v1`. Gegen `behavior-selfplay-279k-v2` gewinnt es 78,0 % der Partien. Gelernt hat es erst
aus rund einer Million menschlicher Runden, dann aus über 13 Millionen Runden Selbstspiel, zuletzt mit guten Menschen als Lehrern,
alles auf einem Notebook ohne Grafikkarte.

### Die Agenten

| Agent                    | Wie er entscheidet                                                      | Datei in `ai/training/agents/`               |
|--------------------------|-------------------------------------------------------------------------|----------------------------------------------|
| **random-v1**            | würfelt jede Entscheidung, auch die Ansagen                             | `random_agent.py`                            |
| **heuristik-v1**         | feste Regeln und eine grobe Schätzung der Chancen; Maßstab im Training  | `heuristic_agent.py`                         |
| **heuristik-v2**         | Punkte je Regel, eingestellt an Partien der Brettspielwelt              | `heuristic_v2_agent.py`, `heuristic_v2_rules.py` |
| **statistik-v1**         | dieselben Regeln, aber mit den genauen Wahrscheinlichkeiten             | `statistic_agent.py`                         |
| **statistik-v2**         | wie v1, rechnet aber mit dem Durchschnitt der drei Mitspieler           | `statistic_agent.py`                         |
| **Netze**                | gelernte neuronale Netze, eines davon spielt am Tisch                   | `net_agent.py`, Gewichte in `data/training/` |

Am Tisch spielt PHP. Dort gibt es nur zwei Agenten: das Netz (`net.php`, `netweights.php`) und, falls `netweights.php` fehlt, den
heuristik-v1 (`agent.php`, `chances.php`). Alle übrigen gibt es nur in der Trainingsumgebung. Der heuristik-v1 und die Netze
entscheiden dort genauso wie in PHP (`test_engine.py`).

**Namen der Netze:** Art, Zahl der Parameter (gelernte Werte), Besonderheiten und Version, z. B. `behavior-selfplay-281k-v1`.
Die Version zählt die aufeinander aufbauenden Trainingsläufe. Ändern sich Art oder Zahl der Parameter, beginnt sie wieder bei v1. Die gelernten Runden zählen
unabhängig davon weiter, wenn ein Netz ein anderes fortsetzt. Aus `behavior-selfplay-279k-v2` entstanden
`behavior-selfplay-279k-v3` ohne neue Eingaben und zwei erweiterte Netze. An der Zahl der Parameter erkennt man die Eingaben:

| Netz                        | Neu gegenüber `behavior-selfplay-279k-v2`                                |
|-----------------------------|--------------------------------------------------------------------------|
| `behavior-selfplay-281k-v1` | erkennt eigene Farbbomben                                                |
| `behavior-selfplay-290k-v1` | erkennt Farbbomben, kennt den Spielstand, lernt auf gewonnene Partien    |

| Art                 | Wie es lernt                                                                      |
|---------------------|-----------------------------------------------------------------------------------|
| `mini`              | Selbstspiel, wählt aber nur den Zug; alles übrige entscheidet der heuristik-v1    |
| `zero-selfplay`     | Selbstspiel von Anfang an, ohne menschliche Partien                               |
| `behavior`          | nur aus menschlichen Partien der Brettspielwelt                                   |
| `behavior-selfplay` | erst aus menschlichen Partien, danach Selbstspiel                                 |
| `human`             | aus menschlichen Partien, nur die Wahl der Menschen (Menschenkenner)              |

**Namen in Generation 3:** `nnet-290k-v<Trainingslauf><Zweig>`, z. B. `nnet-290k-v7b`. Die Nummer zählt hoch, wenn ein Netz weitertrainiert wird. Lernen
mehrere Netze vom selben Ausgangsnetz aus mit verschiedenen Einstellungen, unterscheidet sie der Buchstabe; nur eins davon wird weitertrainiert. Die Zweige von
v1 starten alle bei `behavior-selfplay-290k-v1`. `nnet-290k-v1a` ist ihr Vergleich ohne TD-Lernen. „–“ heißt: steht nicht auf der Diagrammseite.

| Netz            | Schritt | Einstellung                                                  |
|-----------------|---------|--------------------------------------------------------------|
| `nnet-290k-v1a` | 3.1     | ohne TD-Lernen (`trace=1`), Vergleich                        |
| `nnet-290k-v1b` | 3.1     | TD-Lernen, reicht 80 % zurück (`trace=0.8`)                  |
| `nnet-290k-v1c` | 3.1     | reicht 50 % zurück (`trace=0.5`), 5 % zufällige Züge         |
| `nnet-290k-v1d` | 3.1     | reicht 20 % zurück (`trace=0.2`)                             |
| `nnet-290k-v1e` | 3.2     | wie v1c, 2 % zufällige Züge (`epsilon=0.02`)                 |
| `nnet-290k-v1f` | 3.2     | wie v1c, 0,5 % zufällige Züge (`epsilon=0.005`)              |
| `nnet-290k-v2a` | 3.3     | v1e ohne Menschen als Lehrer (Kontrolle)                     |
| `nnet-290k-v2b` | 3.3     | Gewicht der Menschen 0,03 (`humans`)                         |
| `nnet-290k-v2c` | 3.3     | Gewicht 0,10                                                 |
| `nnet-290k-v2d` | 3.3     | Gewicht 0,30                                                 |
| `nnet-290k-v3a` | 3.4     | v2c unverändert (Kontrolle)                                  |
| `nnet-290k-v3b` | 3.4     | menschliche Vorbilder zählen nach Einigkeit (`judge`)        |
| `nnet-290k-v3c` | –       | wie v3b, Einigkeit noch falsch geschätzt                     |
| `nnet-290k-v3d` | –       | wie v3c, Gewicht der Menschen 0,30                           |
| `nnet-290k-v3e` | –       | wie v3b, Gewicht der Menschen 0,20                           |
| `nnet-290k-v4a` | 3.5     | v3b unverändert (Kontrolle)                                  |
| `nnet-290k-v4b` | 3.5     | lernt aus eigenen Abweichungen, Gewicht 0,03 (`corrections`) |
| `nnet-290k-v4c` | 3.5     | Gewicht 0,10                                                 |
| `nnet-290k-v5a` | 3.6     | v4b unverändert (Kontrolle)                                  |
| `nnet-290k-v5b` | 3.6     | lernt von Menschen mit dem echten Spielstand                 |
| `nnet-290k-v6a` | 3.7     | v5b unverändert (Kontrolle)                                  |
| `nnet-290k-v6b` | 3.7     | gleich viele Partien je Vorbild                              |
| `nnet-290k-v7a` | 3.8     | v6b ohne die neuen Kriterien (Kontrolle)                     |
| `nnet-290k-v7b` | 3.8     | übt die neuen Kriterien (`cases`); am Tisch bis 29.12.2026   |
| `nnet-290k-v7c` | 3.8     | übt die dringendsten viermal so oft                          |
| `nnet-290k-v7d` | –       | Wiederholung von v7a                                         |
| `nnet-290k-v7e` | –       | Wiederholung von v7b                                         |
| `nnet-290k-v7f` | –       | Wiederholung von v7c                                         |
| `nnet-290k-v7g` | –       | wie v7a, Gewicht der Menschen 0,05                           |
| `nnet-290k-v7h` | –       | wie v7a, Gewicht der Menschen 0,20                           |
| `nnet-290k-v7i` | –       | wie v7a, Gewicht der Abweichungen 0,01                       |
| `nnet-290k-v7j` | –       | wie v7a, Gewicht der Abweichungen 0,06                       |
| `nnet-290k-v7k` | –       | wie v7c, Gewicht der Menschen 0,20                           |
| `nnet-290k-v7l` | –       | Wiederholung von v7k                                         |

`human-…` sind die Fassungen des Menschenkenners, siehe [Der Menschenkenner](#der-menschenkenner).

**Name am Tisch:** Im Training behält jedes Netz seinen Trainingsnamen. Erst wer am Ende an den Tisch zieht, bekommt beim Schreiben für PHP den Namen
`tichu-<Parameter>k-v<Nummer>` (`export.py nnet-316k-v3-avg --table tichu-316k-v1`). Beide Namen stehen im Kopf von `netweights.php`.

**Frühere Namen** (bis 28.12.2026, beim Menschenkenner bis 29.12.2026; aufgezeichnete Partien in `data/online/` nennen sie noch):

| Früher                                                                           | Heute                       |
|----------------------------------------------------------------------------------|-----------------------------|
| `behavior-290k-wahl-v1`                                                          | `human-290k-v1`             |
| `behavior-290k-wahl-stand-v1`                                                    | `human-316k-v1`             |
| `behavior-290k-wahl-stand-gleich-v1`                                             | `human-316k-v2`             |
| `behavior-290k-wahl-stand-runden-v1`                                             | `human-316k-v3`             |
| `behavior-selfplay-281k-v3`                                                      | `behavior-selfplay-281k-v1` |
| `behavior-selfplay-290k-v3`                                                      | `behavior-selfplay-290k-v1` |
| `behavior-selfplay-290k-v4`                                                      | `nnet-290k-v1a`             |
| `nnet-290k-td80-v1`                                                              | `nnet-290k-v1b`             |
| `nnet-290k-td50-v1`                                                              | `nnet-290k-v1c`             |
| `nnet-290k-td20-v1`                                                              | `nnet-290k-v1d`             |
| `nnet-290k-td50-zufall2-v1`                                                      | `nnet-290k-v1e`             |
| `nnet-290k-td50-zufall05-v1`                                                     | `nnet-290k-v1f`             |
| `nnet-290k-td50-zufall2-v2` (Fortsetzung)                                        | `nnet-290k-v1e`             |
| `nnet-290k-td50-zufall2-v3`                                                      | `nnet-290k-v2a`             |
| `nnet-290k-td50-zufall2-bsw3-v1`                                                 | `nnet-290k-v2b`             |
| `nnet-290k-td50-zufall2-bsw10-v1`                                                | `nnet-290k-v2c`             |
| `nnet-290k-td50-zufall2-bsw30-v1`                                                | `nnet-290k-v2d`             |
| `nnet-290k-td50-zufall2-bsw10-v2`                                                | `nnet-290k-v3a`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-v1`                                         | `nnet-290k-v3b`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-v2`                                         | `nnet-290k-v4a`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-v1`                                   | `nnet-290k-v4b`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr10-v1`                                  | `nnet-290k-v4c`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-v2`                                   | `nnet-290k-v5a`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-stand-v1`                             | `nnet-290k-v5b`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-stand-v2`                             | `nnet-290k-v6a`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-stand-gleich-v1`                      | `nnet-290k-v6b`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-stand-runden-v1`                      | `nnet-290k-v7a`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-stand-runden-kriterien-v1`            | `nnet-290k-v7b`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-stand-runden-dringend-v1`             | `nnet-290k-v7c`             |
| `nnet-290k-td50-zufall2-bsw10-einig-v1`                                          | `nnet-290k-v3c`             |
| `nnet-290k-td50-zufall2-bsw30-einig-v1`                                          | `nnet-290k-v3d`             |
| `nnet-290k-td50-zufall2-bsw20-einig2-v1`                                         | `nnet-290k-v3e`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-stand-runden-wiederholt-v1`           | `nnet-290k-v7d`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-stand-runden-kriterien-wiederholt-v1` | `nnet-290k-v7e`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr3-stand-runden-dringend-wiederholt-v1`  | `nnet-290k-v7f`             |
| `nnet-290k-td50-zufall2-bsw5-einig2-korr3-stand-runden-v1`                       | `nnet-290k-v7g`             |
| `nnet-290k-td50-zufall2-bsw20-einig2-korr3-stand-runden-v1`                      | `nnet-290k-v7h`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr1-stand-runden-v1`                      | `nnet-290k-v7i`             |
| `nnet-290k-td50-zufall2-bsw10-einig2-korr6-stand-runden-v1`                      | `nnet-290k-v7j`             |
| `nnet-290k-td50-zufall2-bsw20-einig2-korr3-stand-runden-dringend-v1`             | `nnet-290k-v7k`             |
| `nnet-290k-td50-zufall2-bsw20-einig2-korr3-stand-runden-dringend-wiederholt-v1`  | `nnet-290k-v7l`             |

```
behavior-144k-v1  →  behavior-selfplay-144k-v1  →  behavior-selfplay-144k-v2
behavior-279k-v1  →  behavior-selfplay-279k-v1  →  behavior-selfplay-279k-v2  →  behavior-selfplay-290k-v1  →  Läufe von Generation 3  →  Läufe von Generation 4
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

**Eingabe:** die Spielsituation direkt nach der möglichen Entscheidung, nur mit dem Wissen des Spielers (`lib/features.py`). Plätze zählen
relativ: selbst, rechts, Partner, links.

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

**1. Vortraining mit Menschen** (`prepare.py`, `pretrain.py`): rund 1 Mio. Runden der Brettspielwelt, einmal durch. Gelernt wird nur von
Spielern mit mindestens 50 Partien und über 50 % Gewinnquote. Das Netz lernt zweierlei zugleich:

- das Rundenergebnis vorherzusagen (mittlerer quadratischer Fehler),
- die Wahl des Menschen höher zu bewerten als bis zu elf andere Möglichkeiten (Kreuzentropie, Gewicht 0,1).

Die letzten 1500 Runden dienen nur zur Kontrolle.

**2. Selbstspiel** (`train.py`): ein Kreislauf aus Spielen, Lernen und Messen.

1. Das Netz spielt 8000 Runden, 5 % der Züge zufällig, damit es Neues ausprobiert.
2. Es lernt aus den letzten sechs Durchläufen: Jede Spielsituation bekommt als Ziel das Ergebnis, mit dem ihre Runde wirklich endete.
3. Gespielt wird mit gemittelten Gewichten, das glättet Schwankungen.
4. Nach jedem fünften Durchlauf wird gemessen und der Stand aufgehoben.

| Anteil | Gegner          | Grund                                                         |
|--------|-----------------|---------------------------------------------------------------|
| 60 %   | aktuelles Netz  | eigentliches Lernen                                           |
| 25 %   | ältere Stände   | es darf nicht vergessen, wie man andere Spielweisen schlägt   |
| 15 %   | heuristik-v1    | anderer Stil; mehr nicht, sonst lernt es nur dessen Schwächen |

**Lernrate:** 0,0007, halbiert je 2 Mio. Runden; bei den Fortsetzungen 0,0003, halbiert je 1 Mio. Verfahren: Adam, 2048 Spielsituationen
je Schritt.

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

Ein neuer Name beginnt einen neuen Lauf, ein vorhandener setzt ihn fort. Strg+C hält an, verloren geht höchstens der laufende
Durchlauf. `--rounds` begrenzt den Lauf nach gespielten Runden. Einstellungen ändert `--set`, zum Beispiel `--set
start=behavior-selfplay-279k-v2 rate=0.0003 sizes=[512,128,64]`.

Die Kurven zeigen `public/dev/report/training.php` (Teil 1, Generation 1 bis 4) und `training2.php` (Teil 2, Generation 5), auf dem eigenen Rechner http://tichu.test/dev/report/training.php. Die Übersicht
http://tichu.test/dev/report/ bewertet das Netz am Tisch. Nach einem Wechsel des Netzes `rate.py <Lauf>` aufrufen, das dauert einige Minuten.

Generation 1.1 zeigt die Seite nur bis 1 Mio. Runden, damit der Vergleich fair ist. `measure.py` und `decisions.py` messen einen älteren Stand mit
`--rounds 1000000`; die Ergebnisse stehen unter `early` in `versions.json` und in `decisions.json`.

### Mit mehreren Rechnern

**Ergebnis der Versuche:** Das Training *eines* Netzes auf mehrere Rechner zu verteilen, ist nicht effektiv: Vier Rechner sind höchstens 1,7-mal so schnell
([Messung](#lohnt-es-sich-gemeinsam-an-einem-netz-zu-lernen)). Nützlich ist es, *unabhängige* Trainingsläufe zu verteilen, etwa verschiedene Generationen,
Einstellungen oder Kontrollläufe: Fünf Rechner schaffen fünf Läufe gleichzeitig, ohne aufeinander zu warten.

Mehrere Rechner im Heimnetz arbeiten eine Liste von Jobs ab. Ein Job ist ein Trainingslauf oder ein Versuch. Wer frei ist, nimmt den ersten offenen.
Die Rechner heißen Nodes, alle zusammen sind der Cluster.

- **Server:** Ein Rechner im Heimnetz verteilt Programm und Jobs und sammelt die Ergebnisse ein (`public/dev/cluster/`, Daten in `data/cluster/`). Er
  rechnet nichts. Es gibt keine Anmeldung, er gehört deshalb nicht ins Internet.
- **Ausfälle:** Alle zehn Minuten sichert ein Node seinen Stand auf dem Server. Meldet er sich eine Stunde lang nicht, setzt ein anderer den Job fort.
  Ist der Server nicht erreichbar, rechnet der Node weiter und versucht es später wieder.

**Neue Jobs:** in `data/cluster/jobs.json` hinten anhängen (Aufbau in `pack.py`) und das Paket neu bauen:

```
ai\.venv\Scripts\python -X utf8 ai/training/pack.py http://192.168.178.74/dev/cluster/api.php
```

Danach `run.zip`, `node.py` und zuletzt `package.json` auf den Server kopieren, `program.zip` und `data.zip` nur, wenn sie sich geändert haben:

```
scp data/cluster/run.zip data/cluster/node.py data/cluster/package.json root@192.168.178.74:/srv/tichu/data/cluster/
```

**Eingreifen, ohne zu den Rechnern zu gehen:** Jede Minute fragt ein Node nach, ob er weitermachen soll. Fehlt sein Job in der neuen `package.json`, bricht er ab
und nimmt den nächsten. Vor jedem Job holt er sich die neuesten Skripte, auch sein eigenes Programm `node.py`, und startet sich dann selbst neu.

**Ein Node:** `http://<Server>/dev/cluster/` öffnen, die Startdatei für Windows (64 Bit) oder Ubuntu herunterladen und starten. Sie lädt gut 400 MB, der Rechner
sollte 8 GB Arbeitsspeicher haben, für Versuche mit 4 Nodes 16 GB. Alles liegt im Ordner `tichu-node` neben der Startdatei.

**Grafikkarte:** Findet `start.sh` eine von NVIDIA, installiert es PyTorch mit Cuda, dann lernt das Netz auf der Karte. Gespielt wird immer auf dem Prozessor. Das Paket für
Windows enthält PyTorch bisher nur für den Prozessor. Auf der Seite des Clusters steht je Node, womit er lernt.

**Ergebnisse holen:** `collect.py http://<Server>/dev/cluster/api.php` kopiert sie nach `data/training/`, auch halbfertige.

#### Aufbau im Heimnetz

Der Proxmox-Server `proxmox01` (https://192.168.178.60:8006/, Ryzen 5 3400G mit 8 Threads, 31 GB Speicher) trägt zwei Container und eine virtuelle Maschine:

| Container          | Adresse          | System       | Ausstattung                  | Aufgabe                                      |
|--------------------|------------------|--------------|------------------------------|----------------------------------------------|
| 102 `tichu-server` | `192.168.178.74` | Ubuntu 26.04 | 2 Kerne, 1 GB, 12 GB Platte  | verteilt Programm und Jobs, PHP 8.5          |
| 101 `tichu-node`   | `192.168.178.73` | Ubuntu 24.04 | 8 Kerne, 24 GB, 20 GB Platte | Node ohne Grafikkarte, zur Zeit angehalten   |
| VM 100 `vm01`      | per DHCP         | Ubuntu 26.04 | 6 Kerne, 16 GB, RTX 2070     | Node mit Grafikkarte, in `/opt/tichu/`       |

Dazu kommen beliebige Windows-PCs im Heimnetz. Die Adressen vergibt der Router (DHCP). Ändert sich die von `tichu-server`, muss `pack.py` mit der neuen
laufen, und jeder Node braucht eine neue Startdatei. Eine feste Zuordnung im Router erspart das.

- **Anmelden:** `ssh root@<Adresse>` vom Entwicklungsrechner, sein öffentlicher Schlüssel ist hinterlegt. Oder in der Shell von `proxmox01`: `pct enter 101`.
- **`tichu-server`:** Alles liegt in `/srv/tichu/`: `public/dev/cluster/`, `public/api/lib/http.php`, `data/cluster/` und eine `config.php`, die nur
  `DATA_DIR` festlegt. Der Dienst `tichu` startet den in PHP eingebauten Webserver mit 8 Prozessen und `post_max_size=32M`, denn ein Stand ist fast 7 MB groß.
  `data/` muss dem Benutzer `www-data` gehören.
- **`tichu-node`:** Die Startdatei liegt in `/root/tichu/`. Starten: `cd /root/tichu; nohup sh start.sh > node.txt 2>&1 &`, zusehen: `tail -f node.txt`.
- **Nach einem Neustart** von `proxmox01` den Server starten (`pct start 102`), dann einen der beiden Nodes. Der Dienst auf `tichu-server` läuft dann von selbst,
  den Node startet man von Hand.
- **Entweder `vm01` oder `tichu-node`:** Beide teilen sich Prozessor und Speicher des Servers, deshalb rechnet immer nur einer. `vm01` hat keinen SSH-Zugang, Befehle
  gehen über `qm guest exec 100` auf `proxmox01`. Dort liegen auch Dinge, die nicht zu Tichu gehören, die Maschine also nicht löschen.
- **Aufräumen:** Beide Container enthalten nichts Eigenes. Sind die Ergebnisse geholt, kann man sie löschen.

#### Über das Internet

Nicht geplant, das Heimnetz genügt. Sollen einmal Rechner von außerhalb mitrechnen, kann der Webspace bei Hetzner den Server ersetzen, denn er verteilt nur
Dateien. Zu tun wäre:

1. **Schlüssel einbauen.** Ohne Anmeldung könnte jeder Partien und Netze herunterladen und falsche Ergebnisse einschleusen. `api.php` prüft bei jedem Aufruf
   einen eigenen Schlüssel aus einem Header, nicht das `API_TOKEN` des Spiels. Er steht auf dem Server außerhalb von `public/`. Die Startdateien fragen einmal
   danach, `node.py` und `collect.py` schicken ihn mit. Am besten bekommt jeder Mitwirkende einen eigenen, dann lässt sich einer sperren.
2. **Zugang durch das Passwort der Domain.** Basic Auth schützt die ganze Seite, die Nodes kennen das Passwort aber nicht. In `public/.htaccess` braucht
   `api.php` deshalb eine Ausnahme (`<Files "api.php">` mit `Require all granted`), aber erst, wenn der Schlüssel geprüft wird.
3. **Hochladen:** `public/dev/cluster/` und `data/cluster/`, gut 400 MB. `config.php` und `http.php` sind schon dort. Es muss PHP 8.5 oder neuer sein.
4. **Grenzen des Webspace prüfen:** Uploads von 16 MB (`post_max_size`), Laufzeit eines Downloads von 240 MB, Speicherplatz je Trainingslauf (etwa 2 MB je
   aufgehobenem Stand).
5. **Neues Paket** mit `pack.py https://<Domain>/dev/cluster/api.php`. Nur `https`, sonst ist der Schlüssel unterwegs lesbar.
6. **Rechner fremder Leute:** Das Paket enthält Partien der Brettspielwelt, zwar ohne Spielernamen, trotzdem gehört es nicht in fremde Hände. Und ein Ergebnis
   lässt sich nicht prüfen, ohne es nachzurechnen: vor dem Weiterverwenden jedes Netz selbst messen.

Umgekehrt gilt: `dev/cluster/` darf ohne den Schlüssel nicht auf den Webspace. Auch das Passwort der Domain ersetzt ihn nicht, das kennen alle Mitspieler.

#### Lohnt es sich, gemeinsam an einem Netz zu lernen?

Nein, bei vier Rechnern nicht. Geprüft am 29.12.2026 mit `cluster_test.py`: Ein Rechner spielt nach, wie mehrere Nodes gemeinsam lernen. Alle beginnen mit
einem ungelernten Netz, gemessen werden die Punkte je Runde gegen `nnet-316k-v3-avg`. Die Referenz endet bei etwa −33.

| Versuch                                       | bis zur −33 | Runden zusammen | nach 40 Durchläufen |
|-----------------------------------------------|-------------|-----------------|---------------------|
| Referenz: ein Rechner wie bisher, zwei Läufe  | 34 Min.     | 280.000         | −33 und −31         |
| 4 Nodes, nach jedem Durchlauf gemittelt       | 20 Min.     | 640.000         | abgebrochen bei 21  |
| Einer lernt, 3 Helfer spielen nur             | 27 Min.     | 704.000         | **−15**             |

- Die Zeit ist umgerechnet auf gleich schnelle Rechner, samt Übertragung bei 100 Mbit/s. „Bis zur −33“ heißt: im Schnitt zweier Messungen hintereinander;
  „nach 40 Durchläufen“ ist der Schnitt der letzten vier Messungen.
- **Vier Rechner sind höchstens 1,7-mal so schnell.** Dafür lohnt sich der Austausch nicht. Jeder Node rechnet deshalb einen eigenen Trainingslauf.
- **Mehr neue Runden machen das Netz besser.** Der letzte Versuch lief in Wirklichkeit auf einem einzigen Rechner, der viermal so viel spielte und gleich viele
  Lernschritte machte. Ein Durchlauf dauert so etwa anderthalbmal so lange. Ob das auch einem schon guten Netz hilft, prüfen `nnet-426k-v1b` und der
  Kontrolllauf ohne Notizzettel `nnet-316k-v4`.
- Größere Lernschritte brachten beim Mitteln keinen erkennbaren Vorteil. Zwei gleiche Läufe liegen zwischendurch bis zu 14 Punkte auseinander.

```
ai/training/
 ├── train.py             # Selbstspiel-Training
 ├── prepare.py           # wandelt Partien der Brettspielwelt zum Lernen um
 ├── pretrain.py          # Vortraining mit diesen Partien (lib/human.py)
 ├── measure.py           # misst ein Netz genau, auch gegen ein anderes
 ├── compare.py           # vergleicht alle Agenten miteinander
 ├── decisions.py         # misst jede Art von Entscheidung einzeln
 ├── missed.py            # zählt versäumte Tichus, auch bei guten Menschen
 ├── criteria.py          # misst das Spielverhalten an Kriterien und prüft, ob Abweichungen schaden
 ├── rate.py              # bewertet ein Netz für die Übersicht: Fehler von 0 bis 1 und Partien gegen vier Gegner
 ├── fit_rules.py         # bestimmt die Punkte der Regeln des heuristik-v2
 ├── win_chances.py       # berechnet die Gewinnchance je Spielstand (Lernziel von Generation 2)
 ├── average.py           # mittelt die Gewichte mehrerer Läufe
 ├── pack.py              # baut das Paket für die Nodes (start.cmd, start.sh, node.py)
 ├── collect.py           # holt die Ergebnisse der Nodes
 ├── cluster_test.py      # Versuch: mehrere Nodes lernen gemeinsam an einem Netz
 ├── export.py            # schreibt ein Netz für PHP
 ├── arena/               # Endbewertung an gemischten Tischen
 ├── test_chances.py      # prüft die Wahrscheinlichkeiten von statistik-v1 und -v2
 ├── test_engine.py       # vergleicht die Engine mit PHP (test_engine.php)
 ├── agents/              # die Agenten: random, heuristic (v1, v2), statistic (v1, v2), net
 ├── lib/
 │    ├── chances.py      # exakte Wahrscheinlichkeiten für statistik-v1 und -v2
 │    ├── deviations.py   # sucht Entscheidungen, bei denen Menschen sich einig wären und das Netz abweicht
 │    ├── engine.py       # Spielregeln, mit Numba in Maschinencode übersetzt
 │    ├── features.py     # Spielsituation nach einer Entscheidung als Zahlen (Generation 1.1: die ersten 400)
 │    ├── hands.py        # zählt Hände einzeln auf, zur Kontrolle
 │    ├── human.py        # spielt Partien der Brettspielwelt nach
 │    ├── memory.py       # Gedächtnis (GRU): liest die Züge der Runde, beim Spielen und beim Lernen
 │    ├── net.py          # Netz (PyTorch)
 │    ├── play.py         # Selbstspiel und Messen
 │    └── criteria.py     # Kriterien: wann sie zutreffen und was dann üblich ist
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
- **Maßstab** von Generation 1 ist der heuristik-v1; er bleibt unverändert. Seit Generation 2 ist es `behavior-selfplay-279k-v2`.
- **Genauigkeit:** Je Verteilung streut das Ergebnis um rund 80 Punkte. 1000 Verteilungen ergeben ± 2,5, 4000 ergeben ± 1,3.
- **±** ist hier der Standardfehler. Die Diagrammseite zeigt den 95-%-Bereich, also etwa das Doppelte.

Zur Einordnung: +31 Punkte je Runde entsprechen 79 % gewonnenen Partien, +62 rund 90 % und +89 rund 97 %.

### Ergebnisse

Punkte je Runde gegen den heuristik-v1:

| Netz                        | Schichten      | Trainiert mit                                 | Entscheidet | Was daran neu war                             | Punkte je Runde |
|-----------------------------|----------------|-----------------------------------------------|-------------|-----------------------------------------------|-----------------|
| `mini-8k-v1`                | 64 → 32        | Selbstspiel in PHP                            | nur den Zug | erster Versuch (`ai/training/mini/`)          | +12 ± 3         |
| `mini-139k-v1`              | 256 → 128 → 64 | Selbstspiel                                   | nur den Zug | schnelle Engine, größeres Netz                | +31,1 ± 0,9     |
| `zero-selfplay-144k-v1`     | 256 → 128 → 64 | Selbstspiel                                   | alles       | trifft alle Entscheidungen                    | +62,4 ± 1,5     |
| `behavior-144k-v1`          | 256 → 128 → 64 | Brettspielwelt                                | alles       | Vortraining                                   | +34,2 ± 1,4     |
| `behavior-279k-v1`          | 512 → 128 → 64 | Brettspielwelt                                | alles       | Vortraining des größeren Netzes               | +31,3 ± 1,4     |
| `behavior-selfplay-144k-v1` | 256 → 128 → 64 | `behavior-144k-v1`, dann Selbstspiel          | alles       | beginnt mit Vortraining                       | +66,8 ± 1,3     |
| `behavior-selfplay-279k-v1` | 512 → 128 → 64 | `behavior-279k-v1`, dann Selbstspiel          | alles       | breitere erste Schicht, zunächst kein Gewinn  | +60,2 ± 1,3     |
| `behavior-selfplay-144k-v2` | 256 → 128 → 64 | `behavior-selfplay-144k-v1`, dann Selbstspiel | alles       | länger gelernt, mit kleineren Schritten       | +80,6 ± 1,3     |
| `behavior-selfplay-279k-v2` | 512 → 128 → 64 | `behavior-selfplay-279k-v1`, dann Selbstspiel | alles       | wie zuvor, größeres Netz; **Referenz**        | +88,6 ± 1,3     |

Jeder Agent gegen jeden, 9999 Kartenverteilungen je Paarung. Angegeben ist der Vorsprung in Punkten je Runde für den Agenten links in
der Zeile:

|                               | random-v1    | statistik-v1       | statistik-v2       | heuristik-v1    | behavior-selfplay-279k-v2 |
|-------------------------------|--------------|--------------------|--------------------|-----------------|---------------------------|
| **random-v1**                 |              | −441,1 ± 0,9       | −443,3 ± 0,9       | −444,1 ± 0,9    | −524,6 ± 0,9              |
| **statistik-v1**              | +441,1 ± 0,9 |                    | −14,7 ± 0,9        | −13,9 ± 0,9     | −107,2 ± 1,2              |
| **statistik-v2**              | +443,3 ± 0,9 | +14,7 ± 0,9        |                    | −1,3 ± 0,9      | −93,0 ± 1,1               |
| **heuristik-v1**              | +444,1 ± 0,9 | +13,9 ± 0,9        | +1,3 ± 0,9         |                 | −86,8 ± 1,2               |
| **behavior-selfplay-279k-v2** | +524,6 ± 0,9 | +107,2 ± 1,2       | +93,0 ± 1,1        | +86,8 ± 1,2     |                           |

Wiederholen lässt sich der Vergleich in rund zehn Minuten:

```
ai\.venv\Scripts\python -X utf8 ai/training/compare.py behavior-selfplay-279k-v2 --deals 9999 --workers 9
```

### Erkenntnisse

- **Ein Netz für alles** brachte den größten Sprung: von +31 auf +62 Punkte. Solange der heuristik-v1 Ansagen, Schupfen und Wunsch
  entschied, wurde die Kurve flach.
- **Vortraining mit Menschen hilft**, vor allem am Anfang: nach 40.000 Runden +44 statt −18 Punkte. Am Ende blieben davon 6,6 Punkte
  im direkten Vergleich.
- **Das Selbstspiel überholt die Menschen:** Nur mit menschlichen Partien gewinnt das Netz rund 75 % gegen den heuristik-v1, nach dem
  Selbstspiel 96,7 %. Kleine Tichus gelingen ihm dann zu rund 80 % statt 55 %.
- **Länger lernen mit kleineren Schritten** brachte 26 Punkte im direkten Vergleich.
- **Größer ist kaum besser:** Bei gleich vielen Runden sind 144k und 279k fast gleich stark. Der Vorsprung von 4,4 Punkten kann auch an
  der längeren Rechenzeit liegen.
- **Die Kurve wird flach.** Mehr Rechenzeit allein bringt wenig, deshalb ändert Generation 2 Eingaben und Lernziel.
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
- Ein Zug dauert im Mittel 11 ms, im Test höchstens 0,3 s.
- `test_engine.py` prüft, dass PHP und Python gleich entscheiden.
- Auf dem Webspace wird nur gespielt, nicht trainiert.

### Protokoll

Jede Entscheidung zu Aufbau und Training mit Grund und Messwert, die neueste zuerst. Punkte sind der mittlere Vorsprung je Runde gegen
den heuristik-v1.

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
+3,2 ± 1,4). Gegen den heuristik-v1 sind es **+88,6 ± 1,3** und 96,1 %. Seit dem 25.12.2026 spielt es am Tisch, in PHP im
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
**+26,3 ± 1,4** und gewinnt 65 % der Partien. Gegen den heuristik-v1 sind es **+80,6 ± 1,3** und 95 %. Dazu kamen 2,45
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
und gewinnt nur 43 % der Partien. Gegen den heuristik-v1 sind es +60,2 ± 1,3 statt +66,8 ± 1,3.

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
Vortraining direkt um **+6,6 ± 1,4** und gewinnt 56 % der Partien. Gegen den heuristik-v1 sind es **+66,8 ± 1,3** und 93 %.
Der Vorsprung ist am Anfang am größten: nach 40000 Runden +44 statt −18. Seit dem 24.12.2026 spielt `behavior-selfplay-144k-v1`
am Tisch.

#### 3 · Ein Netz für alle Entscheidungen

**Entscheidung:** Das Netz bekommt auch großes und kleines Tichu, Schupfen, Wunsch, Drache und Bomben außer der Reihe.

**Grund:** Der Lauf `mini-139k-v1` wurde flach. Er durfte nur den Zug wählen, den Rest entschied weiter der heuristik-v1.

**Wie:** Kein eigener Ausgang je Entscheidung, sondern dieselbe Frage wie bisher: „Mit welcher Punktdifferenz endet die Runde,
wenn ich das tue?“ Bewertet wird jede Möglichkeit, die beste gewinnt. 19 neue Merkmale sagen dem Netz, um welche Art
Entscheidung es geht. Beim Schupfen wählt es Karte für Karte: zuerst für den Partner, dann rechts, dann links.

**Verworfen:** getrennte Netze je Entscheidung. Das wären mehr Teile, und jedes müsste allein lernen, was eine starke Hand ist.

**Ergebnis:** `zero-selfplay-144k-v1` erreicht nach 45 Minuten **+62,4 ± 1,5** und gewinnt 88 % der ganzen Partien gegen den
heuristik-v1. Gegen das vorige Netz sind es +39,5 ± 2,1 und 80 % der Partien. Seit dem 24.12.2026 spielt es am Tisch.

**Beobachtet:** Kleine Tichus gelingen zu rund 72 %, große ebenso. Die Kurve steigt am Ende noch leicht.

**Dabei geändert:** Vor dem ersten Zug sieht das Netz für die anderen immer 14 Karten. Sonst hinge seine Entscheidung davon ab,
wer am Tisch schneller geschupft hat.

#### 2 · Eigene schnelle Engine und größeres Netz

**Entscheidung:** Spielregeln und heuristik-v1 in Python mit Numba nachgebaut, Netz 381 → 256 → 128 → 64 → 1.

**Grund:** PHP schaffte rund 40 Runden je Sekunde, die neue Engine rund 1.240.

**Ergebnis:** `mini-139k-v1` erreichte nach 25 Minuten **+31,1 ± 0,9** und gewinnt 79 % der ganzen Partien.

#### 1 · Bewertungsnetz statt Zug-Netz

**Entscheidung:** Das Netz schätzt den Wert der Spielsituation nach einem Zug, statt Züge direkt vorzuschlagen.

**Grund:** Die Zahl der möglichen Züge schwankt stark. So genügt ein einziger Ausgang, und gelernt wird direkt aus dem
Rundenergebnis.

**Ergebnis:** Das Mini-Netz (86 → 64 → 32 → 1) erreichte **+12 ± 3**.

## Generation 1.2

### Wahl der Referenz

Ziel ist, das stärkste Netz auszuwählen: `behavior-selfplay-144k` und `behavior-selfplay-279k` lernen weiter und werden verglichen. Das ausgewählte
Netz wird die Referenz und in Generation 2 erweitert. Wie beide Läufe entstanden, steht im [Protokoll von Generation 1.1](#generation-11). Am 28.12.2026 lernte `behavior-selfplay-144k-v2` nachträglich von 3,69 bis 4,51 Mio. Runden
weiter, mit unveränderten Einstellungen. Damit haben beide gleich viele Runden im Selbstspiel gelernt:

| Netz                        | Partien gegen heuristik-v1 | Punkte je Runde gegen heuristik-v1 | Partien direkt gegeneinander |
|-----------------------------|----------------------------|------------------------------------|------------------------------|
| `behavior-selfplay-144k-v2` | 96,4 ± 0,3 %               | +88,8 ± 1,1                        | 50,4 ± 0,6 %                 |
| `behavior-selfplay-279k-v2` | 96,7 ± 0,3 %               | +88,6 ± 1,3                        | 49,6 ± 0,6 %                 |

Beide sind gleich stark. Der frühere Vorsprung von `behavior-selfplay-279k-v2` lag an den zusätzlichen Runden, nicht an der Größe des Netzes. Es bleibt
trotzdem die Referenz, denn alle späteren Netze gehen von ihm aus. Messungen von `behavior-selfplay-144k-v2` in den Protokollen gelten
für den Stand mit 3,69 Mio. Runden.

## Generation 2

Ziel ist ein Netz, das die beste KI von Generation 1.2 schlägt und dabei keine Fehler macht, die einen menschlichen Partner ärgern.

### Vorgehen

Jeder Schritt wird einzeln gebaut und gemessen, damit seine Wirkung sichtbar ist:

| Nr. | Schritt                                                        | Neues Training | Stand                                             |
|-----|----------------------------------------------------------------|----------------|---------------------------------------------------|
| 1   | neue Referenz und Messverfahren für die übrigen Entscheidungen | nein           | fertig                                            |
| 2   | Verhalten untersuchen                                          | nein           | fertig, dabei Bombenregel gefunden (Protokoll 10) |
| 3   | Farbbomben erkennen                                            | ja             | fertig, kein messbarer Gewinn (Protokoll 11)      |
| 4   | Spielstand als Eingabe, Lernen auf gewonnene Partien           | ja             | fertig, kein messbarer Gewinn (Protokoll 11)      |

Der Lauf zu Schritt 4 enthält auch die Änderung aus Schritt 3.

**Fairer Vergleich:** Die Läufe zu den Schritten 3 und 4 beginnen mit `behavior-selfplay-279k-v2` und lernen 1 Million Runden.
Dazu kommt der Kontrolllauf `behavior-selfplay-279k-v3` ohne Änderung, denn auch Weiterlernen allein kann etwas bringen.
Übernommen wird ein Netz nur, wenn es im direkten Vergleich gewinnt.

**Referenz** ist `behavior-selfplay-279k-v2`, eingefroren und gegen Fortsetzen gesperrt. Gegen den heuristik-v1 gewinnen starke
Netze fast immer, Fortschritte sind dort kaum noch zu sehen.

### Entscheidungen einzeln

`decisions.py` lässt das Netz gegen sich selbst spielen, bei einem Team trifft aber der heuristik-v1 genau eine Art von
Entscheidung. Der Vorsprung des unveränderten Teams zeigt, wie viel besser das Netz sie trifft. Für die Referenz (12 000
Verteilungen):

| Entscheidung          | Punkte je Runde |
|-----------------------|-----------------|
| Zug                   | +67,2 ± 1,1     |
| Schupfen              | +30,4 ± 1,2     |
| kleines Tichu         | +6,9 ± 0,6      |
| großes Tichu          | +1,8 ± 0,7      |
| Wunsch                | +0,9 ± 0,8      |
| Drache verschenken    | +0,2 ± 0,3      |
| Bombe außer der Reihe | **−3,3 ± 0,4**  |

Beim Wunsch und beim Drachen ist kein Unterschied nachweisbar. Bomben außer der Reihe wirft das Netz schlechter als die feste Regel.

### Spielverhalten

`criteria.py` prüft das Netz an **Kriterien** (zuerst 26, seit [Protokoll 22](#22--neue-kriterien-aus-den-automatisch-gefundenen-abweichungen) 34, jetzt 37):
Spielsituationen, in denen Menschen meist dasselbe tun (`lib/criteria.py`). Es beantwortet drei Fragen:

1. **Wie oft** wählt das Netz etwas Unübliches?
2. **Was tun gute Menschen** in derselben Spielsituation (Partien der Brettspielwelt)?
3. **Schadet es?** Die Runde wird ab dieser Stelle zweimal zu Ende gespielt, mit der Wahl des Netzes und mit der besten
   üblichen. Der mittlere Unterschied ist die **Wirkung** in Punkten: Minus heißt, die übliche Wahl wäre besser gewesen.

Die Referenz in 60 000 Runden:

| Unüblich                                                                                    | Netz   | Mensch | Wirkung          |
|---------------------------------------------------------------------------------------------|--------|--------|------------------|
| Großes Tichu mit höchstens einer Topkarte (Drache, Phönix, Asse) in acht Karten             | 0,3 %  | 4,1 %  | −2,3 ± 13,2      |
| Kein großes Tichu trotz mindestens drei Topkarten in acht Karten                            | 16,4 % | 23,8 % | +58,4 ± 9,4      |
| Großes Tichu, obwohl der Partner es schon angesagt hat                                      | 0,0 %  | 0,0 %  | –                |
| Partner hat großes Tichu und bekommt keine Topkarte, obwohl eine da ist                     | 5,1 %  | 3,5 %  | **−23,0 ± 11,2** |
| Partner bekommt eine Karte unter 10                                                         | 37,4 % | 24,6 % | +4,4 ± 0,8       |
| Gegner bekommt eine Karte über 10                                                           | 0,9 %  | 1,8 %  | +8,9 ± 4,0       |
| Gegner bekommt den Hund                                                                     | 18,3 % | 18,2 % | +9,5 ± 1,8       |
| Kleines Tichu, obwohl der Partner schon angesagt hat                                        | 0,3 %  | 0,2 %  | +2,5 ± 25,4      |
| Kleines Tichu, obwohl ein Gegner schon angesagt hat                                         | 7,7 %  | 8,1 %  | +19,9 ± 3,4      |
| Kleines Tichu mit höchstens einer Topkarte                                                  | 4,9 %  | 4,2 %  | +22,9 ± 2,5      |
| Kein kleines Tichu trotz mindestens vier Topkarten                                          | 18,9 % | 18,3 % | +19,7 ± 6,8      |
| Übersticht den Partner, der Tichu angesagt hat                                              | 2,8 %  | 11,3 % | +10,4 ± 4,0      |
| Übersticht den Partner mit Ass, Drache oder Bombe                                           | 6,9 %  | 8,9 %  | +33,4 ± 1,6      |
| Partner hat Tichu, der Hund bleibt aber auf der Hand                                        | 27,3 % | 36,6 % | −6,6 ± 3,8       |
| Gegner mit Tichu und höchstens drei Karten hat den Stich und wird nicht überstochen         | 21,9 % | 33,6 % | +8,5 ± 1,3       |
| Spielt eine Einzelkarte unter dem Ass aus, obwohl ein Gegner nur noch eine Karte hat        | 26,2 % | 21,0 % | +11,4 ± 0,8      |
| Könnte fertig werden und tut es nicht                                                       | 19,0 % | 10,2 % | +13,0 ± 0,7      |
| Zerreißt seine letzte Bombe                                                                 | 14,1 % | 1,8 %  | +38,2 ± 5,0      |
| Lässt einem Gegner einen Stich mit mindestens 20 Punkten, obwohl es stechen könnte          | 29,6 % | 38,6 % | +4,3 ± 1,4       |
| Spielt den Drachen auf eine Karte bis 10                                                    | 7,2 %  | 6,2 %  | +26,1 ± 2,0      |
| Spielt den Phönix einzeln auf eine Karte bis 10                                             | 1,2 %  | 0,4 %  | −3,0 ± 3,8       |
| Wünscht sich einen Rang, den es selbst noch hat                                             | 28,9 % | 18,1 % | −2,5 ± 1,6       |
| Schenkt den Drachen-Stich dem Gegner, der Tichu angesagt hat                                | 38,7 % | 9,9 %  | −1,3 ± 1,7       |
| Schenkt den Drachen-Stich dem Gegner mit weniger Karten                                     | 38,1 % | 34,2 % | +0,2 ± 0,6       |
| Wirft eine Bombe auf den Stich des Partners                                                 | 5,6 %  | –      | **−23,5 ± 5,2**  |
| Wirft eine Bombe auf unter 10 Punkte, ohne dass ein Gegner Tichu oder nur wenige Karten hat | 22,9 % | –      | **−6,1 ± 2,3**   |

- **Vieles, was überrascht, ist richtig.** Den Partner mit einem Ass überstechen, noch nicht fertig werden, die letzte Bombe
  zerreißen: Das Netz tut es nur, wenn es sich lohnt. „Unüblich“ heißt nicht „falsch“.
- **Fehler sind die Bomben** auf den Stich des Partners und auf fast wertlose Stiche.
- **Wahrscheinlich ein Fehler:** Der Partner hat großes Tichu angesagt und bekommt keine Topkarte. Der Nachweis ist knapp, und bei 26
  geprüften Kriterien kann eines auch durch Zufall auffallen.
- **Grenze des Verfahrens:** Zu Ende gespielt wird mit vier Netzen. Ein menschlicher Partner könnte die ungewohnte Wahl
  missverstehen, das misst dieses Verfahren nicht.

### Neue Eingaben und neues Lernziel

#### Farbbomben

- **Eingabe:** drei neue Zahlen für die Restkarten: Farbbombe ja oder nein, ihre Länge, ihr höchster Rang. Das Netz bekommt sie
  für jeden möglichen Zug und kann so selbst wählen, welche Farbe es ausspielt, oder bei Ansagen mit der Bombe rechnen.
- **Anfangs dazu eine feste Regel:** Waren zwei Züge bis auf die Farben gleich, nahm der Code den, der die bessere Farbbombe übrig
  lässt. Seit dem 26.12.2026 ist sie entfernt (Protokoll 16).

#### Spielstand und gewonnene Partien

Beides gehört zusammen: Wer auf Punkte lernt, dem nützt der Spielstand nichts.

- **Eingabe:** der Stand beider Teams als Zahl und dazu, ob höchstens 50, 100, 150, 200, 300, 400, 500 oder 700 Punkte bis 1000 fehlen.
- **Lernziel:** Eine Tabelle gibt für jeden Spielstand die Chance an, die Partie zu gewinnen, wenn beide Teams gleich gut spielen. Berechnet
  wird sie aus den Rundenergebnissen im Selbstspiel. Gelernt wird, wie sehr eine Runde diese Chance verändert.
- **Warum nicht einfach Sieg oder Niederlage?** Eine Partie dauert viele Runden. Eine einzelne Entscheidung ginge im Glück der
  übrigen unter.
- **Maßstab je Stand:** Die Änderung wird so gestreckt, dass sie bei jedem Stand etwa so stark schwankt wie bisher die Punkte. So kann
  das neue Netz mit dem alten beginnen, und die Wahl bei einem Stand ändert sich dadurch nicht.

#### Technik

- **Neue Eingaben kommen hinten dazu**, nicht in die Reserve. Deren Gewichte sind bei den alten Netzen nie trainiert worden, sie würden
  die Referenz stören. Alte Netze bekommen für neue Eingaben das Gewicht 0 und rechnen unverändert.
- **Name:** Neue Eingaben ändern die Zahl der Parameter und damit den Namen, z. B. von 279k auf 290k.

### Protokoll von Generation 2

Neueste Entscheidung zuerst. Punkte sind hier der Vorsprung je Runde gegen die Referenz `behavior-selfplay-279k-v2`.

#### 11 · Weiterlernen mit fallender Lernrate

**Anlass:** Die Schritte 3 und 4 und der Kontrolllauf haben je 400 000 Runden gelernt. Alle drei sind schwächer als die Referenz, mit der
sie begonnen haben (24 000 Verteilungen, 9600 Partien):

| Lauf                                          | Punkte je Runde | Gewonnene Partien |
|-----------------------------------------------|-----------------|-------------------|
| `behavior-selfplay-279k-v3` (nichts geändert) | −10,1 ± 0,8     | 44,2 ± 0,5 %      |
| `behavior-selfplay-281k-v1`                   | −9,6 ± 0,8      | 42,9 ± 0,5 %      |
| `behavior-selfplay-290k-v1`                   | −17,9 ± 0,9     | 42,2 ± 0,5 %      |

**Vermutete Ursache:** die Lernrate. Die Referenz hat zuletzt mit 0,00004 gelernt. Die neuen Läufe begannen wieder mit 0,0003 und lagen am
Ende noch bei 0,00023. So große Schritte machen den Feinschliff zunichte. Über die neuen Eingaben sagt der Vergleich deshalb noch wenig.

**Entscheidung:** Alle drei Läufe lernen bis 1 Million Runden weiter. Die Lernrate fällt dabei von 0,0002 auf 0,000012 (`rate=0.00127
halving=150000`). Über Bomben außer der Reihe entscheidet jetzt bei allen die Regel aus Punkt 10.

**Maßstab:** Stimmt die Vermutung, holt der Kontrolllauf den Rückstand auf. Ein Schritt hat geholfen, wenn er mehr Partien gewinnt als
der Lauf davor.

**Ergebnis** nach 1 Million Runden, gegen die Referenz:

| Lauf                                          | Punkte je Runde | Gewonnene Partien |
|-----------------------------------------------|-----------------|-------------------|
| `behavior-selfplay-279k-v3` (nichts geändert) | +3,8 ± 0,8      | 52,8 ± 0,5 %      |
| `behavior-selfplay-281k-v1`                   | +4,5 ± 0,8      | 53,0 ± 0,5 %      |
| `behavior-selfplay-290k-v1`                   | +0,7 ± 0,9      | 53,1 ± 0,5 %      |

**Folgerungen:**

- Die Vermutung stimmt: Mit fallender Lernrate ist der Rückstand weg. Neue Läufe enden deshalb immer mit kleinen Schritten.
- Der Vorsprung aller drei Läufe entspricht dem, was die Bombenregel allein bringt (+3,3 und 52,6 %). Das Weiterlernen und die
  neuen Eingaben haben die Spielstärke nicht messbar erhöht.
- `behavior-selfplay-290k-v1` holt weniger Punkte als `behavior-selfplay-281k-v1` (direkt −5,2 ± 0,9) und
  gewinnt trotzdem gleich viele Partien (50,4 ± 0,5 %). Das passt zum Lernziel, ist aber noch kein Gewinn.
- **Weiter geht es mit `behavior-selfplay-290k-v1`**, Begründung siehe [Auswahl des
  Ausgangsnetzes](#auswahl-des-ausgangsnetzes).

#### 10 · Bomben außer der Reihe nach fester Regel

**Entscheidung:** Über Bomben außer der Reihe entscheidet die Regel des heuristik-v1, am Tisch und in neuen Läufen
(`bombs=rule`). Bomben, wenn man selbst am Zug ist, wählt weiter das Netz.

**Grund:** Punkt 8 und 9 zeigen, dass das Netz hier Fehler macht. Vermutete Ursache: Es wird nach jedem Zug neu gefragt. Es genügt,
dass es den Wert der Bombe einmal zu hoch schätzt, dann ist sie weg.

**Verglichen** (8000 Verteilungen, das Netz sonst unverändert):

| Bombe außer der Reihe                  | Punkte je Runde | Gewonnene Partien |
|----------------------------------------|-----------------|-------------------|
| nur bei mindestens 10 Punkten Vorteil  | +0,3 ± 0,3      | 50,6 ± 0,4 %      |
| nur bei mindestens 40 Punkten Vorteil  | +1,6 ± 0,4      | 50,9 ± 0,8 %      |
| nur bei mindestens 80 Punkten Vorteil  | +2,8 ± 0,5      | 51,1 ± 0,9 %      |
| nur bei mindestens 200 Punkten Vorteil | +2,9 ± 0,5      | 51,6 ± 0,8 %      |
| nie                                    | +3,0 ± 0,5      | 52,0 ± 0,8 %      |
| **Regel des heuristik-v1**             | **+3,3 ± 0,5**  | **52,6 ± 0,9 %**  |

**Folgerung:** Je seltener das Netz so bombt, desto besser. Zwischen „nie“ und der Regel ist kein Unterschied nachweisbar. Die Regel
bekommt den Vorzug, weil sie Bomben noch wirft, mit denen man fertig wird oder einen Gegner aufhält. Seit Punkt 17 entscheidet wieder
das Netz, nachdem die Ursache gefunden ist.

#### 9 · Spielverhalten messen

**Entscheidung:** 26 Kriterien, jedess mit dem Vergleich zu guten Menschen und einer Gegenprobe durch zweimaliges Zuendespielen.

**Prüfung:** Ersetzt man in der Gegenprobe die übliche Wahl durch die des Netzes, muss der Unterschied überall 0 sein. Er ist es.

**Ergebnis:** siehe [Spielverhalten](#spielverhalten).

#### 8 · Neue Referenz, Entscheidungen einzeln messen

**Entscheidung:** Gemessen wird gegen `behavior-selfplay-279k-v2` statt gegen den heuristik-v1. Dazu kommt `decisions.py`.

**Prüfung:** Nach dem Umbau spielen alle Agenten bis auf die letzte Karte wie vorher.

**Ergebnis:** siehe [Entscheidungen einzeln](#entscheidungen-einzeln). Gegen die Referenz gewinnt der heuristik-v1 3,3 ± 0,3 % der
Partien, `behavior-selfplay-144k-v2` 47,3 ± 0,8 %.

## Generation 3

Generation 2 hat neue Eingaben und ein neues Lernziel geprüft. Stärker wurde das Netz dadurch nicht messbar. Generation 3
ändert deshalb das Lernverfahren selbst: Das Netz lernt mit TD-Lernen weiter.

### Auswahl des Ausgangsnetzes

**Nachgemessen am 28.12.2026:** Bei den drei Netzen entscheidet die Regel des heuristik-v1 über Bomben außer der Reihe, bei der Referenz das Netz
selbst. Damit nur die neuen Eingaben zählen, entscheidet hier bei allen `behavior-selfplay-279k-v2` über diese Bomben. Der Vorsprung ist dann weg:

| Netz                        | Gewonnene Partien | Punkte je Runde |
|-----------------------------|-------------------|-----------------|
| `behavior-selfplay-279k-v3` | 50,2 ± 0,6 %      | +0,5 ± 1,0      |
| `behavior-selfplay-281k-v1` | 50,0 ± 0,6 %      | −0,8 ± 1,0      |
| `behavior-selfplay-290k-v1` | 49,3 ± 0,6 %      | −4,6 ± 1,1      |

`training.php` zeigt diese Werte. Die folgenden Überlegungen stammen von der ersten Messung mit der Bombenregel.

Alle drei Netze von Generation 2 haben von `behavior-selfplay-279k-v2` aus 1 Million Runden gelernt. Gegen diese Referenz:

| Netz                            | Kennt zusätzlich                     | Lernt auf         | Gewonnene Partien | Punkte je Runde |
|---------------------------------|--------------------------------------|-------------------|-------------------|-----------------|
| `behavior-selfplay-279k-v3`     | –                                    | Punkte            | 52,8 ± 0,5 %      | +3,8 ± 0,8      |
| `behavior-selfplay-281k-v1`     | Farbbomben                           | Punkte            | 53,0 ± 0,5 %      | +4,5 ± 0,8      |
| **`behavior-selfplay-290k-v1`** | Farbbomben, Spielstand               | gewonnene Partien | 53,1 ± 0,5 %      | +0,7 ± 0,9      |

**Die Messwerte allein entscheiden nicht:** Bei den gewonnenen Partien liegen alle drei innerhalb der Messgenauigkeit gleichauf.
Für `behavior-selfplay-290k-v1` sprechen andere Gründe:

- **Es lernt das Richtige.** Am Tisch zählt die gewonnene Partie, nicht die Punktzahl. Nur dieses Lernziel kann den Spielstand
  nutzen, zum Beispiel mehr wagen, wenn man weit zurückliegt.
- **Es ist nicht schwächer.** Direkt gewinnt es 50,4 ± 0,5 % der Partien gegen `behavior-selfplay-279k-v3` und ebenso viele gegen
  `behavior-selfplay-281k-v1`, obwohl es dabei gut 5 Punkte je Runde weniger holt.

### Vorgehen

| Nr. | Schritt                                                | Neues Training | Stand                                                        |
|-----|--------------------------------------------------------|----------------|--------------------------------------------------------------|
| 6   | Lernziel mit weniger Zufall (TD-Lernen)                | ja             | fertig, erster klarer Gewinn (Protokoll 12)                  |
| 7   | weniger zufällige Züge                                 | ja             | fertig, weiterer Gewinn (Protokoll 13)                       |
| 8   | feste Regeln für den Umgang mit Tichu                  | nein           | verworfen, das Netz soll es selbst lernen (Protokoll 14)     |
| 9   | langer Lauf mit der besten Einstellung                 | ja             | fertig, größter Gewinn seit Generation 1.2 (Protokoll 15) |
| 10  | Farbbomben ohne feste Regel                            | nein           | fertig, kein Unterschied (Protokoll 16)                      |
| 11  | Menschen als Lehrer beim Selbstspiel, auch bei Bomben  | ja             | fertig, stärker und menschlicher (Protokoll 17)              |
| 12  | Menschen nach Einigkeit gewichten                      | ja             | fertig, kaum Unterschied (Protokoll 18)                      |
| 13  | Abweichungen bei Einigkeit suchen und daraus lernen    | ja             | fertig, menschlicher und stärker (Protokoll 19)              |
| 14  | von Menschen mit dem echten Spielstand lernen          | ja             | fertig, gleich stark, etwas menschlicher (Protokoll 20)      |
| 15  | neue Auswahl der Menschenpartien                       | ja             | fertig, gleich stark, kaum Unterschied (Protokoll 21)        |
| 16  | neue Kriterien üben, Gewichte der Stapel vergleichen   | ja             | fertig, gleich stark, bei den Kriterien klar menschlicher (Protokoll 23) |

**Fairer Vergleich:** Die Läufe zu den Schritten 6 und 7 beginnen mit `behavior-selfplay-290k-v1` und lernen 400 000
Runden. Kontrolllauf ist `nnet-290k-v1a`: dasselbe Netz, ohne TD-Lernen weitertrainiert. Referenz bleibt
`behavior-selfplay-279k-v2`, damit sich Generation 2 und 3 vergleichen lassen.

### Protokoll von Generation 3

Neueste Entscheidung zuerst. Punkte sind hier der Vorsprung je Runde gegen die Referenz `behavior-selfplay-279k-v2`.

#### 23 · Neue Kriterien üben und die Gewichte vergleichen

**Frage:** Lernt das Netz die neuen Kriterien 26, 27 und 30, wenn es sie gezielt übt? Und passen die Gewichte der Stapel 2 und 3?

**Vorgehen:** Alle Läufe beginnen mit dem damaligen Netz am Tisch (`nnet-290k-v6b`) und lernen 400.000 Runden, mit einem neuen Menschenkenner
(`human-316k-v3`). „Dringend“ heißt: 27 und 30 kommen beim Üben viermal so oft vor. Die drei wichtigsten Einstellungen liefen
zweimal, denn ein einzelner Lauf enthält viel Zufall.

**Ergebnis** (Spalten 26 und 27: Anteil des Unüblichen; Partien ± 0,4; beim zweiten Wert endet der Name auf `-wdh`):

| Lauf                                              | Fehler (0 bis 1)  | gegen Referenz | 26            | 27              |
|---------------------------------------------------|-------------------|----------------|---------------|-----------------|
| Ausgangspunkt                                     | 0,061             | 73,6 %         | 33,8 %        | 22,0 %          |
| `nnet-290k-v7a` (Kontrolle)                       | 0,057 / 0,056     | 73,5 / 74,6 %  | 32,1 / 32,5 % | 34,5 / 19,6 %   |
| **`nnet-290k-v7b`**                               | 0,056 / 0,055     | 74,2 / 74,5 %  | 32,4 / 30,9 % | **0,8 / 0,9 %** |
| `nnet-290k-v7c`                                   | 0,055 / 0,055     | 74,2 / 73,9 %  | 32,3 / 31,5 % | **0,8 / 0,8 %** |
| **Vorbilder 0,20 und dringend** (`nnet-290k-v7k`) | **0,049 / 0,049** | 73,1 / 73,5 %  | 31,3 / 31,2 % | **0,7 / 0,6 %** |
| Vorbilder 0,05 (`nnet-290k-v7g`)                  | 0,060             | 74,3 %         | 31,6 %        | 24,9 %          |
| Vorbilder 0,20 (`nnet-290k-v7h`)                  | 0,052             | 72,7 %         | 33,0 %        | 9,2 %           |
| eigene Fehler 0,01 (`nnet-290k-v7i`)              | 0,062             | 74,6 %         | 33,7 %        | 40,2 %          |
| eigene Fehler 0,06 (`nnet-290k-v7j`)              | 0,054             | 73,3 %         | 30,7 %        | 18,2 %          |
| Mensch                                            |                   |                | 23,2 %        | 2,2 %           |

- **Gezieltes Üben wirkt, in beiden Läufen:** Den Hund bekommt ein Gegner bei großem Tichu des Partners fast nie mehr (27).
- **Kriterium 26 bewegt sich kaum.** Üben allein reicht dort offenbar nicht.
- **Kein nachweisbarer Verlust an Spielstärke** durch das Üben. Gegen den Ausgangspunkt gewinnen diese Läufe 49,7 bis 50,4 %.
- **Mehr Gewicht für die Vorbilder macht menschlicher,** kostet aber eher Spielstärke: `nnet-290k-v7k` gewinnt direkt gegen das Netz am Tisch
  48,9 ± 0,6 und 49,5 ± 0,5 %. Diese beiden Läufe lernten schon aus der Stichprobe ohne späte Ansagen.

**Zwei Kriterien berichtigt** (ausgezählt an 160.000 menschlichen Runden, Netz und Mensch mit denselben Karten):

- **33, Partner hat großes Tichu:** Es verlangte den Drachen. Wer beide Karten hat, gibt aber meist den Phönix (78 %, den Drachen 20 %). Jetzt zählt beides
  als üblich. Der Mensch weicht damit nur noch in 4,2 % der Fälle ab, das Netz nie.
- **30 und 31, ein Gegner hat großes Tichu und der Partner bekommt Drache oder Phönix:** Das ist keine Schwäche. Das Netz achtet auf die Sitzordnung: Die starke
  Karte bekommt meist, wer direkt vor dem Ansager dran ist, links der Partner (57 %), rechts es selbst (gibt nur 13 % ab). Menschen unterscheiden kaum (26 und
  29 %). Im Selbstspiel ist die Wahl des Netzes bei 30 in allen Läufen besser, um 13 bis 34 Punkte je Fall. Beide werden nur noch beobachtet (`WATCHED` in
  `lib/criteria.py`) und nicht mehr geübt.

**Entscheidung:** `nnet-290k-v7b` spielt am Tisch (27. bis 29.12.2026).

#### 22 · Neue Kriterien aus den automatisch gefundenen Abweichungen

**Frage:** Stecken in den automatisch gefundenen Abweichungen Muster, die einen Namen verdienen? Und wie verhält sich das Netz bei Dingen, auf
die gute Spieler achten: Hund, Drache und Einzelkarten beim Schupfen, Wunsch, verschenkter Drache?

**Vorgehen:** Das Netz am Tisch spielt 69.520 Runden gegen sich selbst. Bei 32,5 % der 2,66 Millionen Züge, Wünsche und Drachen-Stiche wären
sich mindestens 90 % der Menschen einig. In 0,76 % davon weicht das Netz ab, bei Menschen wären 3,5 % zu erwarten. Die Abweichungen schaden im
Mittel: −16,8 ± 1,8 Punkte je Fall. Aus den auffälligen Gruppen entstanden Prüfregeln. Jede wurde dann in **allen** passenden Situationen
gezählt, beim Netz im Selbstspiel, bei Menschen in der Stichprobe.

**Aufgenommen** (Nummern wie in `cases`, gezählt ab 0; Wirkung: Minus heißt, die übliche Wahl wäre besser gewesen):

| Nr. | Unüblich                                                                                    | Netz   | Mensch | Wirkung      |
|-----|---------------------------------------------------------------------------------------------|--------|--------|--------------|
| 26  | Wird auf einer Einzelkarte des Partners bis 8 keine lose Karte bis 10 los, obwohl es könnte | 32,8 % | 23,4 % | −2,1 ± 1,2   |
| 27  | Partner hat großes Tichu, ein Gegner bekommt den Hund                                       | 22,7 % | 2,3 %  | +1,7 ± 7,3   |
| 28  | Gegner hat großes Tichu und bekommt den Hund nicht                                          | 26,7 % | 34,1 % | +2,9 ± 6,1   |
| 29  | Hat selbst großes Tichu, der Partner bekommt den Hund nicht                                 | 20,9 % | 23,7 % | +22,0 ± 10,1 |
| 30  | Linker Gegner hat großes Tichu, der Partner bekommt Drache oder Phönix                      | 71,0 % | 24,5 % | +20,6 ± 6,0  |
| 31  | Rechter Gegner hat großes Tichu, der Partner bekommt Drache oder Phönix                     | 17,6 % | 25,8 % | +10,8 ± 12,2 |
| 32  | Hat selbst großes Tichu und gibt dem Partner Drache oder Phönix                             | 0,7 %  | 6,6 %  | +32,5 ± 20,7 |
| 33  | Partner hat großes Tichu und bekommt den Drachen nicht (berichtigt in Protokoll 23)                                      | 2,4 %  | 10,6 % | +9,3 ± 29,8  |

Deutlich anders als Menschen spielt das Netz bei 27 und 30, etwas anders bei 26. Verloren gehen dadurch im Selbstspiel keine nachweisbaren Punkte,
bei 30 ist seine Wahl dort sogar besser. Ein menschlicher Partner versteht sie trotzdem nicht. Bei 26 ist ein laufendes Tichu des Partners schon
ausgenommen. „Lose“ heißt: Von diesem Rang ist nur eine Karte auf der Hand.

**Wohin gehen Hund, Drache und Phönix beim Schupfen?** Aufgeteilt danach, wer großes Tichu angesagt hat (Anteile in %, Netz / Mensch):

| Großes Tichu   | Hund rechts | Hund Partner | Hund links | Hund behalten | Drache Partner | Phönix Partner | einsames Ass Partner |
|----------------|-------------|--------------|------------|---------------|----------------|----------------|----------------------|
| niemand        | 4 / 18      | 5 / 12       | 16 / 17    | 75 / 54       | 44 / 46        | 42 / 26        | 52 / 35              |
| selbst         | 5 / 6       | 79 / 77      | 9 / 6      | 7 / 11        | 1 / 10         | 0 / 2          | 0 / 3                |
| Partner        | **32 / 1**  | 1 / 1        | 4 / 2      | 63 / 96       | 98 / 90        | 100 / 94       | 77 / 71              |
| linker Gegner  | 0 / 2       | 2 / 7        | 62 / 62    | 36 / 29       | **78 / 31**    | **72 / 18**    | **74 / 30**          |
| rechter Gegner | 76 / 62     | 12 / 8       | 2 / 1      | 11 / 29       | 17 / 35        | 18 / 20        | 44 / 39              |

- **Drache, Phönix und einsames Ass** gehen nie an einen Gegner, sonst bleiben sie auf der Hand.
- **Mah Jong:** Hat der linke Gegner großes Tichu, geben ihn 51 % der Menschen dem Partner, das Netz nur 11 %. Der Partner sitzt vor diesem Gegner
  und kann ihm mit dem Wunsch eine hohe Karte abnehmen. Eine Prüfregel lohnt nicht, weil sich Menschen selbst uneinig sind.
- **Pärchen trennen:** Haben Menschen ein Paar bis 10, geben sie es in 16 % der Fälle auseinandergerissen an beide Gegner, das Netz in 13 %. Hat der
  Partner großes Tichu, sind es 30 und 20 %.
- **Übrige Einzelkarten:** ähnlich wie Menschen. Kleine bis 6 gibt das Netz öfter ab (51 statt 40 %).
- **Gerade und ungerade:** Menschen geben rechts öfter gerade und links öfter ungerade Karten (40 %, umgekehrt 14 %). Das Netz hat diese Gewohnheit
  übernommen und übertreibt sie (56 und 3 %).

**Wunsch** (Anteile in %):

| Gewünschter Rang                          | Netz | Mensch | Mensch, Partner hat Tichu | Mensch, rechter Gegner hat Tichu |
|-------------------------------------------|------|--------|---------------------------|----------------------------------|
| an den rechten Gegner geschupft           | 44   | 35     | 76                        | 10                               |
| nie einen davon gehabt (Bombe möglich)    | 40   | 47     | 15                        | 59                               |
| noch auf der eigenen Hand                 | 6    | 8      | 4                         | 17                               |
| anderer                                   | 10   | 10     | 5                         | 14                               |

Beide Überlegungen erklären also vier von fünf Wünschen, bei Menschen wie beim Netz. Ein neues Kriterium ist dafür nicht nötig.

**Drachen-Stich verschenken:** Hat ein Gegner Tichu angesagt, bekommt ihn der andere, beim Netz in über 99 %, bei Menschen in rund 90 % der Fälle. Sonst
bekommt ihn meist der Gegner mit mehr Karten, je größer der Unterschied, desto öfter (Netz 54 bis 70 %, Menschen 58 bis 73 %). Das messen schon die
Kriterien 22 und 23.

**Bombe gegen einen fast fertigen Gegner:** Passen heißt hier noch nicht verzichten, denn die Bombe geht auch später, solange der Stich liegt.
Entscheidend ist, wem der Stich am Ende gehört:

| Gegner hat noch | sitzt  | Stich ohne Bombe überlassen, Netz | Mensch | Gegner danach sofort fertig | Wirkung des Überlassens |
|-----------------|--------|-----------------------------------|--------|-----------------------------|-------------------------|
| 1 Karte         | links  | 14 %                              | 14 %   | immer                       | −3,6 ± 5,4              |
| 1 Karte         | rechts | 14 %                              | 13 %   | immer                       | **−20,2 ± 5,8**         |
| 2 Karten        | links  | 50 %                              | 46 %   | 39 %                        | −2,5 ± 4,7              |
| 2 Karten        | rechts | 51 %                              | 41 %   | 38 %                        | −2,9 ± 5,3              |

Das Netz passt am Zug zwar öfter, überlässt den Stich aber fast so selten wie Menschen. Deshalb gibt es dafür kein Kriterium. Ein Fehler bleibt es, dem rechten
Gegner mit der letzten Karte den Stich zu lassen; den machen Menschen genauso oft.

**Geprüft und nicht aufgenommen**, weil das Netz es etwa so oft tut wie Menschen: höher stechen als nötig, auf ein Paar oder eine kleine Einzelkarte des Gegners
passen, trotz eigenem Tichu passen, nicht die niedrigste lose Karte ausspielen.

#### 21 · Gleich viele Partien je Vorbild

**Anlass:** Die bisherige Auswahl bestand aus zufälligen Blöcken der Datenbank. Die 100 häufigsten Vorbilder lieferten 20 % aller Beispiele,
außerdem waren Runden dabei, die gegen unsere Hausregeln verstoßen (rund 14 %).

**Neue Auswahl:** Für jedes der 7.654 Vorbilder werden bis zu 22 Partien gezogen, ohne Spielerwechsel und ohne Hausregel-Verstöße: 126.600
Partien, 1.000.000 Runden. Die 100 häufigsten Vorbilder liefern noch 10 %. Inzwischen ersetzt durch
eine Ziehung einzelner Runden, siehe `Brettspielwelt.md`, bsw-sample-v3.

**Lernen daraus:** Ein neuer Schätzer lernt aus der neuen Auswahl (`human-316k-v2`), danach lernt `nnet-290k-v5b` damit
weiter. Kontrolllauf ist `nnet-290k-v6a`: dasselbe Netz, bisherige Auswahl, bisheriger Schätzer, je 400 000 Runden. In beiden Läufen sagt
niemand mehr nach dem Partner Tichu an. Gemessen wird bei allen an der neuen Auswahl. Nur der Fehler ist mit
anderen Protokollen vergleichbar.

**Ergebnis**:

| Messwert                                  | `nnet-290k-v5b` (Ausgangspunkt) | `nnet-290k-v6a` (Kontrolle) | **`nnet-290k-v6b`** | Mensch |
|-------------------------------------------|---------------------------------|-----------------------------|---------------------|--------|
| gewonnene Partien gegen die Referenz      | 73,2 ± 0,4 %                    | 75,2 ± 0,4 %                | 74,1 ± 0,4 %        |        |
| Punkte je Runde gegen die Referenz        | +36,9 ± 1,1                     | +37,9 ± 1,1                 | +37,1 ± 1,1         |        |
| gewonnene Partien gegen den Ausgangspunkt | –                               | 50,8 ± 0,4 %                | 50,0 ± 0,4 %        |        |
| Fehler (0 bis 1)                          | 0,063                           | 0,062                       | 0,061               |        |
| kleines Tichu, alle Spielstände           | 17,3                            | 17,5                        | 16,3                | 16,0   |
| groß, Gegner ab 900, 400 oder mehr zurück | 44,6                            | 41,9                        | 48,7                | 31,4   |

- **Stärke:** kein Gewinn. Gegen die Referenz liegt die Kontrolle sogar etwas vorn, direkt gewinnt sie 50,5 ± 0,4 % gegen `nnet-290k-v6b`. Beides ist
  kaum mehr als Zufall.
- **Verhalten:** im Mittel ein wenig menschlicher, vor allem beim kleinen Tichu. Beim großen Tichu mit hohem Rückstand ist es dagegen mutiger.
- **Folgerung:** Welche Partien erfahrener Spieler gezogen werden, spielt kaum eine Rolle. Die alte Auswahl war schon vielfältig genug.

**Entscheidung:** `nnet-290k-v6b` spielt am Tisch (bis 27.12.2026). Es ist nicht schwächer als sein Vorgänger, etwas
menschlicher und lernt nichts mehr, was gegen unsere Hausregeln verstößt.

#### 20 · Echter Spielstand in den menschlichen Partien

**Anlass:** Kurz vor dem Aus riskiert man beim großen Tichu häufig alles. Das Netz kennt den Spielstand zwar, in den menschlichen
Beispielen war er aber ausgewürfelt. Von Menschen lernte es also, dass er keine Rolle spielt.

**Behoben:** Der Stand vor jeder Runde steht in der Datenbank (`score_cum_20`, `score_cum_31`) und ist jetzt in `bsw-sample-v3.npz` enthalten
(Feld `totals`, `prepare.py`).

**Messung:** Ansagen je 100 Entscheidungen, gute Menschen und Netze mit denselben Händen, 200 000 Runden. `k3` steht für
`nnet-290k-v4b`, der Schätzer ist `human-290k-v1`:

| Spielstand                       | groß: Mensch | `k3` | Schätzer | klein: Mensch | `k3` | Schätzer |
|----------------------------------|--------------|---------|----------|---------------|---------|----------|
| alle                             | 12,4         | 13,9    | 14,0     | 16,8          | 17,5    | 17,0     |
| beide unter 500                  | 11,6         | 11,9    | 14,0     | 17,3          | 17,8    | 17,3     |
| Gegner ab 800, 200 oder mehr zurück | 27,8      | 42,8    | 13,3     | 13,8          | 24,8    | 11,9     |
| Gegner ab 900, 400 oder mehr zurück | 32,7      | 45,7    | 13,5     | 12,1          | 26,6    | 10,2     |
| selbst ab 900, 400 oder mehr vorn   | 2,4       | 0,0     | 13,4     | 14,5          | 4,3     | 18,2     |

- **Großes Tichu:** Menschen sagen bei hohem Rückstand fast dreimal so oft an wie zu Beginn, bei hoher Führung kaum noch.
- **Kleines Tichu:** Für sich allein täuscht die Zahl, denn wer schon groß angesagt hat, sagt nicht mehr klein an. Aussagekräftig ist die
  Summe (gute Spieler, 342 313 Fälle direkt aus der Datenbank):

  | Spielstand                          | groß | klein | zusammen | klein geschafft |
  |-------------------------------------|------|-------|----------|-----------------|
  | beide unter 500                     | 11,9 | 14,6  | 26,5     | 73,6 %          |
  | selbst ab 900, 400 oder mehr vorn   | 2,5  | 13,3  | 15,8     | 78,4 %          |
  | selbst ab 950, 400 oder mehr vorn   | 2,1  | 12,0  | 14,2     | 79,4 %          |
  | Gegner ab 950, 400 oder mehr zurück | 34,5 | 6,8   | 41,3     | 65,5 %          |

  Menschen werden bei Führung also vorsichtiger, aber weniger, als es sich lohnt: Bei 950:500 braucht man das Tichu kaum noch, ein
  gescheitertes kostet dagegen rund zehn Prozentpunkte Gewinnchance. Das Netz sagt dort nur noch in 2,5 % der Fälle klein an.
- **Das Netz** hat den Einfluss des Stands im Selbstspiel gelernt, übertreibt ihn gegenüber Menschen aber, vor allem beim kleinen Tichu.
- **Der Schätzer** kennt den Stand nicht und kann hier kein guter Lehrer sein.

**Lernen daraus:** Ein neuer Schätzer lernt mit echten Ständen (`human-316k-v1`), danach lernt `k3` damit weiter.
Kontrolllauf ist `k3` mit dem alten Schätzer und ausgewürfelten Ständen, je 400 000 Runden.

**Ergebnis**:

| Messwert                                   | `nnet-290k-v4b` (Ausgangspunkt) | `nnet-290k-v5a` (Kontrolle) | **`nnet-290k-v5b`** | Mensch |
|--------------------------------------------|---------------------------------|-----------------------------|---------------------|--------|
| gewonnene Partien gegen die Referenz       | 72,9 ± 0,4 %                    | 72,8 ± 0,4 %                | 73,2 ± 0,4 %        |        |
| Punkte je Runde gegen die Referenz         | +35,5 ± 1,1                     | +35,4 ± 1,1                 | +36,9 ± 1,1         |        |
| gewonnene Partien gegen den Ausgangspunkt  | –                               | 51,0 ± 0,4 %                | 50,6 ± 0,4 %        |        |
| Fehler (0 bis 1)                           | 0,069                           | 0,065                       | 0,063               |        |
| groß, Gegner ab 900, 400 oder mehr zurück  | 46,7                            | 51,6                        | 43,2                | 32,3   |
| klein, Gegner ab 900, 400 oder mehr zurück | 27,9                            | 29,4                        | 24,5                | 11,6   |
| klein, selbst ab 900, 400 oder mehr vorn   | 4,3                             | 4,3                         | 4,4                 | 14,6   |

- **Gleich stark:** Direkt gewinnt `nnet-290k-v5b` 50,4 ± 0,4 % gegen die Kontrolle.
- **Etwas menschlicher bei Rückstand:** Es sagt seltener an als die Kontrolle, bleibt aber mutiger als Menschen.
- **Bei Führung weiter vorsichtig.** Die Sorge, es könnte sich von Menschen unnötige Tichus abschauen, hat sich nicht bestätigt.

**Entscheidung:** `nnet-290k-v5b` spielt am Tisch (bis Protokoll 21). Tichu nach einer Ansage des Partners ist der KI
inzwischen verboten, damit sie auch zu einer Hausregel passt, die es allen verbietet.

#### 19 · Wo weicht das Netz ab, obwohl Menschen sich einig sind?

**Vorgehen:** `nnet-290k-v3b` spielt 16 252 Runden gegen sich selbst. Bei jedem Zug, Wunsch und Drachen-Stich schätzt
`human-290k-v1`, was gute Menschen tun würden. Würden vermutlich mindestens 90 % dasselbe wählen und wählt das Netz etwas
anderes, wird die Runde mit beiden Möglichkeiten zu Ende gespielt. Schupfen, großes Tichu und Bomben außer der Reihe sind noch nicht dabei.

**Ergebnis:** Bei 31,6 % der Entscheidungen sind sich Menschen so einig. Das Netz weicht dort in 4,4 % der Fälle ab, bei Menschen wären 3,5 % zu
erwarten. **Diese Abweichungen schaden: −15,8 ± 1,4 Punkte.** Je einiger die Menschen, desto mehr:

| Wählen Menschen gleich | Abweichungen | Wirkung      |
|------------------------|--------------|--------------|
| 90 bis 95 %            | 5984         | −12,5 ± 1,8  |
| 95 bis 99 %            | 2822         | −20,8 ± 2,6  |
| ab 99 %                | 389          | −31,0 ± 7,0  |

Auffällige Gruppen:

| Das Netz …                                                                | Fälle | Wirkung       |
|---------------------------------------------------------------------------|-------|---------------|
| passt auf eine Einzelkarte des Gegners, Menschen stechen mit einer Karte  | 1935  | −13,8 ± 3,2   |
| passt auf den Gegner, Menschen werfen am Zug eine Bombe                   | 683   | −53,1 ± 5,2   |
| passt, obwohl ein Gegner Tichu hat und noch niemand fertig ist            | 738   | −33,9 ± 7,8   |
| hat selbst Tichu angesagt, könnte sofort fertig werden und tut es nicht   | 102   | −44,4 ± 12,6  |

**Einschränkung:** Der Schätzer kennt Spielsituationen menschlicher Runden, im Selbstspiel können andere entstehen. Dass die Wirkung mit der
Einigkeit wächst, spricht aber dafür, dass er auch hier taugt.

**Folgerung:** Als Gewicht für die menschlichen Beispiele brachte die Einigkeit wenig (Punkt 18), als Suchgerät für Fehler viel. Nächster Schritt:
Genau diese Spielsituationen werden zu Lernbeispielen.

**Lernen daraus:** Jeder Durchlauf sucht in 4000 Runden Selbstspiel nach Abweichungen (`lib/deviations.py`). Zu jedem Lernschritt
kommen 128 davon hinzu, das Netz soll die vermutete Wahl der Menschen höher bewerten als seine eigene. Bisher stammten die menschlichen
Beispiele nur aus menschlichen Runden, jetzt auch aus Spielsituationen, in die das Netz selbst gerät. Verglichen werden zwei Gewichte
(`corrections` 0,03 und 0,1) mit einem Kontrolllauf ohne Korrekturen, je 400 000 Runden ab `nnet-290k-v3b`.

**Maßstab:** Das Netz soll seltener abweichen und dabei nicht schwächer werden. Weil derselbe Schätzer lehrt und die Abweichungen zählt,
entscheiden die gewonnenen Partien und der Fehler.

**Ergebnis** (16 000 Verteilungen, 9600 Partien):

| Messwert                                             | `nnet-290k-v3b` (Ausgangspunkt) | `nnet-290k-v4a` (Kontrolle) | **`nnet-290k-v4b`** | `nnet-290k-v4c` |
|------------------------------------------------------|---------------------------------|-----------------------------|---------------------|-----------------|
| gewonnene Partien gegen die Referenz                 | 70,1 ± 0,4 %                    | 71,2 ± 0,4 %                | 72,9 ± 0,4 %        | 71,5 ± 0,4 %    |
| Punkte je Runde gegen die Referenz                   | +30,8 ± 1,1                     | +33,1 ± 1,1                 | +35,5 ± 1,1         | +31,3 ± 1,1     |
| gewonnene Partien gegen den Ausgangspunkt            | –                               | 50,8 ± 0,4 %                | 54,4 ± 0,4 %        | 51,3 ± 0,5 %    |
| Fehler (0 bis 1)                                     | 0,098                           | 0,097                       | 0,069               | 0,064           |
| weicht ab, obwohl Menschen sich einig wären          | 4,4 %                           | 4,4 %                       | 1,2 %               | 0,8 %           |
| könnte fertig werden und tut es nicht (Mensch 9,4 %) | 19,6 %                          | 20,4 %                      | 8,4 %               | 7,4 %           |
| zerreißt seine letzte Bombe (Mensch 1,8 %)           | 4,8 %                           | 4,8 %                       | 2,5 %               | 2,1 %           |

Direkt gewinnt `k3` 52,7 ± 0,4 % der Partien gegen die Kontrolle und 53,0 ± 0,4 % gegen `k10`.

- **Menschlicher** wird das Netz eindeutig durch die Korrekturen. Bloßes Weiterlernen ändert daran nichts.
- **Stärker** ist `k3` ebenfalls. Weil `k10` kaum besser abschneidet als die Kontrolle, kann ein Teil davon Zufall dieses einen Laufs
  sein. Geschadet haben die Korrekturen nicht.
- **Was bleibt:** Die restlichen Abweichungen kosten je Fall noch genauso viel (−16,8 ± 3,0 Punkte), sind aber viel seltener.

**Entscheidung:** `nnet-290k-v4b` spielt am Tisch.

#### 18 · Einigkeit der Menschen als Maßstab

**Idee:** Je einiger sich gute Menschen in einer Spielsituation sind, desto wichtiger ist sie als Maßstab. Entscheiden sie halb so, halb
so, ist die Wahl entweder egal, oder die Spielsituation ist zu grob beschrieben und es fehlt eine Bedingung. Mit diesem Blick lassen sich
Spielsituationen auch automatisch finden, statt sie wie in `lib/criteria.py` von Hand festzulegen.

**Vorversuch:** Als Schätzer für die Menschen diente `behavior-279k-v1`, geprüft an 40 743 Entscheidungen aus zurückgehaltenen Runden:

| Geschätzte Einigkeit | Fälle | Mensch wählt wie geschätzt | `nnet-290k-v1e` | `nnet-290k-v2c` |
|----------------------|-------|----------------------------|-----------------|-----------------|
| 30 bis 50 %          | 9534  | 57,3 %                     | 55,3 %          | 66,3 %          |
| 95 bis 99 %          | 3115  | 88,7 %                     | 90,1 %          | 94,2 %          |
| über 99 %            | 5589  | 95,0 %                     | 95,3 %          | 97,3 %          |

Die Einigkeit lässt sich also für jede einzelne Spielsituation schätzen, nur ist der Schätzer bei hohen Werten zu sicher.

**Lernen nach Einigkeit:** Ein eigenes Netz (`human-290k-v1`) lernt nur, was Menschen wählen. Beim Nachahmen zählt eine
Entscheidung dann umso mehr, je einiger sie sich sind: bei Einstimmigkeit voll, ab 50 % und darunter gar nicht (Einigkeit = Anteil der beliebtesten Wahl − Anteil aller anderen). Die
Prozentzahlen in den Tabellen dieses und des nächsten Protokolls sind dagegen der Anteil der beliebtesten Wahl selbst. Wo Menschen uneins sind,
entscheidet weiter das Selbstspiel. Verglichen werden zwei Gewichte (`nnet-290k-v3c`, `nnet-290k-v3d`) mit einem Kontrolllauf ohne
Einigkeit (`nnet-290k-v3a`), je 400 000 Runden ab `nnet-290k-v2c`.

**Ergebnis des ersten Vergleichs** (16 000 Verteilungen, 9600 Partien):

| Netz                            | Gegen die Referenz | Punkte je Runde | Gegen `nnet-290k-v2c` | Fehler (0 bis 1) |
|---------------------------------|--------------------|-----------------|-----------------------|------------------|
| `nnet-290k-v2c` (Ausgangspunkt) | 69,2 ± 0,4 %       | +27,3 ± 1,0     | –                     | 0,096            |
| `nnet-290k-v3a` (Kontrolle)     | 70,1 ± 0,4 %       | +27,0 ± 1,1     | 52,0 ± 0,4 %          | 0,087            |
| `nnet-290k-v3c`                 | 69,8 ± 0,4 %       | +30,8 ± 1,1     | 52,2 ± 0,5 %          | 0,100            |
| `nnet-290k-v3d`                 | 68,2 ± 0,4 %       | +26,0 ± 1,1     | 50,1 ± 0,4 %          | 0,084            |

Die Einigkeit bringt so keinen klaren Vorteil. Direkt gewinnt `nnet-290k-v3c` 51,2 ± 0,4 % gegen die Kontrolle, folgt den Menschen
aber etwas seltener, auch dort, wo sie sich einig sind.

**Fehler gefunden:** Zwei gleichwertige Möglichkeiten, etwa zwei Karten desselben Rangs beim Schupfen, teilten sich die
Wahrscheinlichkeit. Das sah wie Uneinigkeit aus, bei 9 % der Entscheidungen zählte der Mensch deshalb gar nicht. Jetzt zählen
gleichwertige Möglichkeiten zusammen (`unity()`), und die Schätzung stimmt:

| Geschätzt    | Entscheidungen | Schätzung im Mittel | Mensch wählt wie geschätzt |
|--------------|----------------|---------------------|----------------------------|
| unter 50 %   | 4429           | 41,6 %              | 41,5 %                     |
| 50 bis 70 %  | 9328           | 59,9 %              | 59,2 %                     |
| 70 bis 90 %  | 10 950         | 80,6 %              | 80,2 %                     |
| 90 bis 95 %  | 3873           | 92,7 %              | 92,1 %                     |
| 95 bis 99 %  | 6654           | 97,4 %              | 96,9 %                     |
| ab 99 %      | 12 504         | 99,8 %              | 99,7 %                     |

**Wiederholung mit richtig geschätzter Einigkeit:**

| Netz                        | Gegen die Referenz | Punkte je Runde | Gegen `nnet-290k-v3a` | Fehler (0 bis 1) |
|-----------------------------|--------------------|-----------------|-----------------------|------------------|
| `nnet-290k-v3a` (Kontrolle) | 70,1 ± 0,4 %       | +27,0 ± 1,1     | –                     | 0,087            |
| **`nnet-290k-v3b`**         | 70,1 ± 0,4 %       | +30,8 ± 1,1     | 50,5 ± 0,4 %          | 0,098            |
| `nnet-290k-v3e`             | 70,0 ± 0,4 %       | +30,6 ± 1,1     | 49,2 ± 0,4 %          | 0,087            |

**Folgerung:** Nach Einigkeit zu gewichten ändert wenig. Alle drei Netze gewinnen gleich oft und spielen fast gleich menschlich, ein
Unterschied von 0,01 kann schon von Lauf zu Lauf entstehen. Übernommen wird `nnet-290k-v3b`. Es holt direkt gegen die
Kontrolle 2,8 ± 0,9 Punkte je Runde mehr, und wo es zu oft passt, schadet das nicht mehr messbar:

| Unüblich                                                           | Mensch | `nnet-290k-v2c` | Wirkung    | `nnet-290k-v3b` | Wirkung    |
|--------------------------------------------------------------------|--------|-----------------|------------|-----------------|------------|
| Lässt einem Gegner einen Stich mit mindestens 20 Punkten           | 38,6 % | 50,4 %          | −4,2 ± 1,3 | 49,5 %          | +0,3 ± 1,4 |
| Überlässt dem Gegner mit Tichu und höchstens drei Karten den Stich | 33,6 % | 41,7 %          | −2,5 ± 1,6 | 40,4 %          | +4,9 ± 1,6 |
| Könnte fertig werden und tut es nicht                              | 9,4 %  | 19,7 %          | +4,0 ± 0,7 | 19,6 %          | +5,8 ± 0,8 |
| Wünscht sich einen Rang, den es selbst noch hat                    | 18,1 % | 22,0 %          | −1,7 ± 2,3 | 23,9 %          | −6,6 ± 2,1 |

Das Netz passt also weiter öfter als Menschen. Seit dem 26.12.2026 spielt es am Tisch.

#### 17 · Menschen bleiben Lehrer, auch während des Selbstspiels

**Anlass:** Das Netz macht in seltenen Spielsituationen Fehler, die einem guten Menschen nicht passieren. Dabei hat es schon einmal von
Menschen gelernt. `criteria.py` zeigt, wo das Wissen geblieben ist:

| Unüblich                                                                | Mensch | `behavior-279k-v1` | `nnet-290k-v1e` |
|-------------------------------------------------------------------------|--------|--------------------|-----------------|
| Partner hat großes Tichu und bekommt keine Topkarte, obwohl eine da ist | 3,5 %  | 0,6 %              | 6,4 %           |
| Schenkt den Drachen-Stich dem Gegner, der Tichu angesagt hat            | 9,9 %  | 12,4 %             | 32,4 %          |

Direkt nach dem Vortraining konnte es das also. **Das Selbstspiel hat es wieder verlernt:** Solche Spielsituationen sind selten, der
Unterschied in Punkten ist klein gegen das Kartenglück, und seit dem Vortraining kam kein Mensch mehr vor.

**Entscheidung:** Das Selbstspiel läuft weiter, zu jedem Lernschritt kommen aber 256 Entscheidungen guter Spieler dazu. Das Netz soll
die Wahl des Menschen höher bewerten als die anderen Möglichkeiten, wie im Vortraining. Die Hälfte sind beliebige Entscheidungen, die
andere Hälfte stammt zu gleichen Teilen aus sechs Kriterien, bei denen das Netz öfter Unübliches tut als Menschen, ohne dass es ihm
nützt (`cases`): keine Topkarte für den Partner mit großem Tichu, Phönix einzeln auf niedrige Karten, Wunsch nach einem eigenen Rang,
Drachen-Stich an den Gegner mit Tichu, Bombe auf den Partner, Bombe auf wenige Punkte. Wie stark die Menschen zählen, bestimmt `humans`.

**Verworfen:** Die Runde mit beiden Möglichkeiten zu Ende spielen und aus dem Unterschied lernen. In den Spielsituationen mit Tichu war das
Ergebnis nach 3000 Runden zu verrauscht (zum Beispiel −0,04 ± 0,12). Zur Kontrolle, ob etwas ein Fehler ist, bleibt das Nachspielen.

**Bomben ohne feste Regel:** Die Netze von Generation 1 warfen fast jede Bombe sofort (Punkt 10). Die Ursache lag in den Lernbeispielen:
Im Vortraining kamen nur geworfene Bomben vor, nie der Normalfall, dass jemand seine Bombe behält. Beides ist jetzt dabei, und
das Netz entscheidet wieder selbst (`bombs=net`).

**Maßstab:** Drei Gewichte (0,03, 0,1 und 0,3) und ein Kontrolllauf ohne Menschen, je 400 000 Runden ab `nnet-290k-v1e`.
Die Fehler sollen seltener werden, und das Netz soll öfter wählen wie gute Menschen. Dafür darf es etwas Stärke kosten: Mindestens
60 % der Partien gegen die Referenz muss es gewinnen, denn am Tisch zählt auch, dass Mitspieler das Spiel der KI nachvollziehen können.

**Ergebnis** (16 000 Verteilungen, 9600 Partien):

| Netz                                      | Gegen die Referenz | Punkte je Runde | Gegen `nnet-290k-v1e` | Fehler (0 bis 1) |
|-------------------------------------------|--------------------|-----------------|-----------------------|------------------|
| `nnet-290k-v1e` (Ausgangspunkt)           | 64,5 ± 0,5 %       | +22,7 ± 0,9     | –                     | 0,256            |
| `nnet-290k-v2a` (Kontrolle ohne Menschen) | 64,6 ± 0,4 %       | +22,8 ± 1,1     | 49,8 ± 0,4 %          | 0,259            |
| `nnet-290k-v2b`                           | 66,7 ± 0,4 %       | +25,7 ± 1,1     | 53,8 ± 0,5 %          | 0,124            |
| **`nnet-290k-v2c`**                       | **69,2 ± 0,4 %**   | **+27,3 ± 1,0** | 54,1 ± 0,5 %          | 0,096            |
| `nnet-290k-v2d`                           | 65,8 ± 0,4 %       | +22,7 ± 1,1     | 51,8 ± 0,5 %          | 0,079            |

**Nachgemessen am 28.12.2026:** Entscheidet wie bei der Kontrolle der heuristik-v1 über Bomben außer der Reihe, gewinnen die Netze gegen die Referenz 65,7 ± 0,6 %
(`nnet-290k-v2b`), 66,4 ± 0,6 % (`nnet-290k-v2c`) und 64,0 ± 0,6 % (`nnet-290k-v2d`). Mehr als die Hälfte des Gewinns kommt also davon, dass das Netz
wieder selbst über Bomben entscheidet.

Menschen als Lehrer machen das Netz also vor allem menschlicher und etwas stärker. Zu viel davon kostet wieder Stärke. Weitere
Runden allein bringen nichts mehr. Seit dem 26.12.2026 spielt `nnet-290k-v2c` am Tisch.

| Unüblich                                                                | Mensch | `nnet-290k-v1e` | `nnet-290k-v2c` | Wirkung jetzt |
|-------------------------------------------------------------------------|--------|-----------------|-----------------|---------------|
| Partner hat großes Tichu und bekommt keine Topkarte, obwohl eine da ist | 3,5 %  | 6,5 %           | 0,0 %           | –             |
| Schenkt den Drachen-Stich dem Gegner, der Tichu angesagt hat            | 9,9 %  | 31,9 %          | 1,1 %           | +0,8 ± 9,7    |
| Wünscht sich einen Rang, den es selbst noch hat                         | 18,1 % | 35,7 %          | 22,0 %          | −1,7 ± 2,3    |
| Lässt einem Gegner einen Stich mit mindestens 20 Punkten                | 38,6 % | 36,2 %          | 50,4 %          | −4,2 ± 1,3    |
| Überlässt dem Gegner mit Tichu und höchstens drei Karten den Stich      | 33,6 % | 36,6 %          | 41,7 %          | −2,5 ± 1,6    |

**Neue Schwäche:** Das Netz passt zu oft. Vermutete Ursache: Beim Nachahmen zählt jeder Zug einzeln. Stechen 60 % der Menschen, aber mit
verschiedenen Karten, und passen 40 %, dann ist Passen die häufigste einzelne Wahl, und das Netz nimmt immer die am höchsten bewertete.
Dagegen richtet sich Punkt 18.

#### 16 · Farbbomben ohne feste Regel

**Entscheidung:** Die Regel, die Farbbomben schont, ist entfernt. Das Netz kennt Farbbomben seit Generation 2 als Eingabe und
entscheidet selbst.

**Ergebnis:** Kein Unterschied. Bei 6367 Entscheidungen mit einer Farbbombe auf der Hand hätte die Regel 73-mal eingegriffen (1,1
%). Ohne sie holt dasselbe Netz −0,02 ± 0,02 Punkte je Runde (24 000 Verteilungen).

#### 15 · Langer Lauf mit der besten Einstellung

**Entscheidung:** `nnet-290k-v1e` lernt nach den 400 000 Runden aus Punkt 13 noch 3 Millionen Runden weiter, mit
`trace=0.5`, 2 % zufälligen Zügen und der Bombenregel aus Punkt 10. Die Lernrate fällt von 0,0003 auf 0,000012. In den ersten 1,07
Millionen Runden galten noch die beiden Regeln aus Punkt 14, in den ersten 1,24 Millionen die Farbbomben-Regel aus Punkt 16.

**Grund:** Die Vergleichsläufe waren mit 400 000 Runden kurz. Offen ist, ob mehr Runden mit dem besseren Lernziel wieder etwas bringen.

**Maßstab:** Übernommen wird das Netz, wenn es seinen kürzer trainierten Stand aus Punkt 13 im direkten Vergleich schlägt.

**Ergebnis** (24 000 Verteilungen, 9600 Partien):

| Gegner                               | Gewonnene Partien | Punkte je Runde |
|--------------------------------------|-------------------|-----------------|
| Referenz `behavior-selfplay-279k-v2` | 64,5 ± 0,5 %      | +22,7 ± 0,9     |
| derselbe Lauf nach 400 000 Runden    | 58,3 ± 0,5 %      | +15,8 ± 0,9     |

**Nachgeholt am 28.12.2026:** Auch `nnet-290k-v1f` (0,5 % zufällige Züge) hat 3 Millionen Runden weitergelernt, mit denselben Lernraten, aber
von Anfang an ohne die Regeln aus Punkt 14 und 16:

| Gegner                               | Gewonnene Partien | Punkte je Runde |
|--------------------------------------|-------------------|-----------------|
| Referenz `behavior-selfplay-279k-v2` | 64,6 ± 0,4 %      | +21,7 ± 0,9     |
| `nnet-290k-v1e` (2 %)                | 51,7 ± 0,5 %      | −0,6 ± 0,9      |

Der Fehler ist mit 0,259 so groß wie bei `nnet-290k-v1e` (0,256). Gegen die Referenz sind beide gleich stark, direkt gewinnt `nnet-290k-v1f` etwas öfter. Es
bleibt bei 2 %, weil das Netz damit mehr Neues ausprobiert und alle späteren Netze darauf aufbauen.

Mehr Runden lohnen sich mit dem neuen Lernziel also wieder. Seit dem 26.12.2026 spielt das Netz am Tisch, zusammen mit der
Bombenregel aus Punkt 10.

**Verhalten:** Zwei Fehler sind seltener geworden, aber noch da. Ein Partner mit großem Tichu bekommt in 6,4 % der Fälle keine
Topkarte (`nnet-290k-v1c`: 11,0 %, Mensch: 3,5 %). Der Drachen-Stich geht in 32,4 % der Fälle an den Gegner mit Tichu (38,1 %,
Mensch: 9,9 %) und kostet dann 6,9 ± 1,9 Punkte.

#### 14 · Zwei feste Regeln für den Umgang mit Tichu (verworfen)

**Anlass:** `criteria.py` zeigt bei `nnet-290k-v1c` zwei Fehler, die Menschen am Tisch ärgern:

| Unüblich                                                                | Referenz | `nnet-290k-v1c` | Mensch | Wirkung     |
|-------------------------------------------------------------------------|----------|-----------------|--------|-------------|
| Partner hat großes Tichu und bekommt keine Topkarte, obwohl eine da ist | 5,1 %    | 11,0 %          | 3,5 %  | −13,4 ± 6,6 |
| Schenkt den Drachen-Stich dem Gegner, der Tichu angesagt hat            | 38,7 %   | 38,1 %          | 9,9 %  | −5,3 ± 1,8  |

**Versuch:** Zwei feste Regeln im Code: Ein Partner mit großem Tichu bekommt immer eine Topkarte (Ass, Drache oder Phönix), und
hat nur ein Gegner Tichu angesagt, bekommt der andere den Drachen-Stich.

**Ergebnis:** Dasselbe Netz mit und ohne die Regeln: **+0,3 ± 0,25** Punkte je Runde (24 000 Verteilungen), also kein
nachweisbarer Gewinn.

**Entscheidung:** Die Regeln sind wieder entfernt. Ziel ist eine KI, die das selbst lernt, nicht eine, der man es vorschreibt.

#### 13 · Noch weniger Zufall?

**Frage:** Hilft es, dem Ergebnis noch weniger Gewicht zu geben (`nnet-290k-v1d`, `trace=0.2`)? Und stören die zufälligen
Züge, mit denen das Netz Neues ausprobiert (`nnet-290k-v1e`, 2 % statt 5 %)?

**Vergleich:** Alle Läufe sind sonst gleich wie `nnet-290k-v1c`. Die beste Einstellung bekommt danach einen langen Lauf.

**Ergebnis** gegen die Referenz, jeweils nach 400 000 Runden:

| Lauf            | `trace` | Zufällige Züge | Punkte je Runde | Gewonnene Partien |
|-----------------|---------|----------------|-----------------|-------------------|
| `nnet-290k-v1c` | 0,5     | 5 %            | +5,8 ± 0,8      | 56,9 ± 0,5 %      |
| `nnet-290k-v1d` | 0,2     | 5 %            | +6,2 ± 0,9      | 57,1 ± 0,5 %      |
| `nnet-290k-v1e` | 0,5     | 2 %            | +8,2 ± 0,9      | 58,6 ± 0,5 %      |
| `nnet-290k-v1f` | 0,5     | 0,5 %          | +8,4 ± 0,9      | 57,9 ± 0,5 %      |

**Folgerung:** Weniger zufällige Züge helfen. Vermutlich lernt das Netz sonst, mit Patzern der anderen zu rechnen. Zwischen `trace` 0,5 und
0,2 ist kein Unterschied nachweisbar, es bleibt bei 0,5. 0,5 % und 2 % zufällige
Züge sind gleichauf. Es bleibt bei 2 %, damit das Netz weiter Neues ausprobiert.

#### 12 · Lernziel mit weniger Zufall (TD-Lernen)

**Grund:** Mehr Runden und mehr Eingaben bringen nichts mehr (Punkt 11). Bisher bekommt jede Entscheidung das Ergebnis der ganzen Runde als
Lernziel. Das hängt stark vom Kartenglück ab und davon, was danach noch geschieht.

**Entscheidung:** Das Lernziel mischt das Ergebnis mit den Bewertungen, die das Netz bei den späteren Entscheidungen desselben Spielers
abgibt. Bei `trace=0.8` reicht jede Entscheidung 80 % an die vorige zurück, 20 % ersetzt das Netz durch seine eigene Bewertung. Bei 1
zählt wie bisher nur das Ergebnis.

**Prüfung:** Mit `trace=1` spielt und lernt das Programm genau wie vorher. Mit 0,8 schwankt das Lernziel um die Bewertung des Netzes
nur noch knapp ein Drittel so stark (mittleres Fehlerquadrat 1,1 statt 3,6).

**Vergleich:** `nnet-290k-v1b`, `nnet-290k-v1c` und `nnet-290k-v1a` (`trace=1`) beginnen mit
`behavior-selfplay-290k-v1` und lernen je 400 000 Runden, die Lernrate fällt von 0,0002 auf 0,000012.

**Ergebnis** gegen die Referenz (24 000 Verteilungen, 9600 Partien):

| Lauf                                    | Punkte je Runde | Gewonnene Partien |
|-----------------------------------------|-----------------|-------------------|
| `nnet-290k-v1a` (`trace=1`) | +2,9 ± 0,8      | 54,1 ± 0,5 %      |
| `nnet-290k-v1b`                         | +5,5 ± 0,9      | 56,6 ± 0,5 %      |
| `nnet-290k-v1c`                         | +5,8 ± 0,8      | 56,9 ± 0,5 %      |

Direkt gegeneinander gewinnt `nnet-290k-v1c` 50,9 ± 0,5 % der Partien gegen `nnet-290k-v1b` und +2,3 ± 0,9 Punkte je
Runde.

**Folgerung:** TD-Lernen ist der erste klare Gewinn seit Generation 1.2, und `trace=0.5` ist mindestens so gut wie 0,8. Seit
dem 25.12.2026 spielt `nnet-290k-v1c` am Tisch, zusammen mit der Bombenregel aus Punkt 10.

## Generation 4

Generation 4 beginnt mit dem ausgewählten Netz von Generation 3, `nnet-290k-v7b`. Das Netz erfährt zusätzlich, welche Schupfkarte von wem kam, und übt länger.
Mit 316.161 statt 290.049 Parametern beginnt die Version wieder bei v1. Neu ist das **Mitteln**: Für jeden Parameter wird der Durchschnitt aus Netzen genommen,
die vom selben Netz aus weitergelernt haben. Zufällig Gelerntes hebt sich dabei teilweise auf. Das kostet kein Training (`average.py`). Seine Kurve auf der
Diagrammseite entsteht nachträglich: Zu jedem Messzeitpunkt werden die gespeicherten Gewichte der Geschwister gemittelt und gemessen.

| Netz            | Schritt | Einstellung                                                  |
|-----------------|---------|--------------------------------------------------------------|
| `nnet-290k-v8`  | 4.1    | v7b, 1,5 Mio. Runden weiter (Kontrolle)                      |
| `nnet-316k-v1`  | 4.1    | wie v8, weiß auch, welche Schupfkarte von wem kam            |
| `nnet-316k-v1-avg` | 4.1 | Mittelwert der Gewichte von nnet-316k-v1 und nnet-290k-v8   |
| `nnet-316k-v2a` | 4.2 | v1-avg unverändert (Kontrolle)                            |
| `nnet-316k-v2b` | 4.2 | Menschenkenner in 30 % der Partien am Tisch (`share_human`)  |
| `nnet-316k-v2c` | 4.2 | wie v2b, Gewicht der Menschen 0,20                           |
| `nnet-316k-v2-avg` | 4.2 | Mittelwert der Gewichte von v2a, v2b und v2c           |
| `nnet-316k-v3a` | 4.3 | v2-avg, 440.000 Runden weiter                             |
| `nnet-316k-v3b` | 4.3 | ebenso, Gewicht der Menschen 0,15                            |
| `nnet-316k-v3-avg` | 4.3 | Mittelwert der Gewichte von v3a und v3b                |

### Protokoll von Generation 4

Neueste Entscheidung zuerst.

#### 26 · Weiter üben und mitteln

**Frage:** Bringen weiteres Training und Mitteln noch etwas?

**Vorgehen:** Zwei Läufe zu 440.000 Runden ab `nnet-316k-v2-avg`, bei `nnet-316k-v3b` haben die Vorbilder das Gewicht 0,15 statt 0,1. Danach der Mittelwert.

| Netz                          | gegen Referenz | Punkte | gegen Menschenkenner | Fehler |
|-------------------------------|----------------|--------|----------------------|--------|
| `nnet-316k-v2-avg` (Start) | 77,9 ± 0,4 %   | +42,7  | 61,8 ± 0,4 %         | 0,043  |
| `nnet-316k-v3a`               | 76,6 ± 0,4 %   | +43,2  | 61,9 ± 0,4 %         | 0,045  |
| `nnet-316k-v3b`               | 76,9 ± 0,4 %   | +42,5  | 61,0 ± 0,4 %         | 0,044  |
| `nnet-316k-v3-avg`         | 78,0 ± 0,4 %   | +45,9  | 61,3 ± 0,4 %         | 0,042  |

- **Kein nachweisbarer Fortschritt mehr:** Direkt gewinnt der neue Mittelwert gegen den alten 49,8 ± 0,4 %.
- **Gegen `nnet-290k-v7b`** gewinnt er direkt 53,9 ± 0,4 % und 8,0 ± 0,8 Punkte je Runde.

**Entscheidung:** `nnet-316k-v3-avg` ist der Endgewinner und spielt am Tisch, siehe [Endbewertung](#endbewertung).

#### 25 · Mit dem Menschenkenner am Übungstisch

**Frage:** Wird die KI besser, wenn sie nicht nur mit sich selbst übt? Am echten Tisch sitzen Menschen, die anders spielen.

**Vorgehen:** Drei Läufe zu 400.000 Runden ab `nnet-316k-v1-avg`. Bei `nnet-316k-v2b` spielt der Menschenkenner in 30 % der Partien mit
(`share_human`, siehe [Der Menschenkenner](#der-menschenkenner)), immer als Gegner und in der Hälfte dieser Partien auch als Partner. Er ersetzt den heuristik-v1. Gelernt wird nur von den eigenen Plätzen.

| Netz                               | gegen Referenz | Punkte | gegen Menschenkenner | Fehler |
|------------------------------------|----------------|--------|----------------------|--------|
| `nnet-316k-v1-avg` (Start)      | 77,1 ± 0,4 %   | +42,9  | 61,1 ± 0,4 %         | 0,045  |
| `nnet-316k-v2a` (Kontrolle)        | 76,7 ± 0,4 %   | +43,8  | 62,0 ± 0,4 %         | 0,047  |
| `nnet-316k-v2b` (Menschenkenner)   | 77,1 ± 0,4 %   | +43,5  | 62,1 ± 0,4 %         | 0,047  |
| `nnet-316k-v2c` (dazu `humans=0.2`) | 76,4 ± 0,4 %  | +38,9  | 59,0 ± 0,4 %         | 0,043  |
| `nnet-316k-v2-avg`              | 77,9 ± 0,4 %   | +42,7  | 61,8 ± 0,4 %         | 0,043  |

- **Der Menschenkenner am Tisch hilft nicht messbar.** Direkt gewinnt v2b gegen v2a 49,5 ± 0,4 %.
- **Mehr Gewicht für die Vorbilder** macht wieder menschlicher und schwächer, wie schon in Schritt 23.
- **Der Mittelwert der drei Netze** ist so stark wie die besten und hat fast den kleinsten Fehler.

**Entscheidung:** Weiter mit dem Mittelwert, wieder ohne Menschenkenner am Tisch.

#### 24 · Wissen, welche Schupfkarte von wem kam

**Frage:** Entscheidet die KI besser oder menschlicher, wenn sie weiß, welche der drei erhaltenen Karten vom Partner und welche von den Gegnern kam?

**Vorgehen:** Das Netz bekam 51 Eingaben mehr (`nnet-316k-v1`, 316.161 Parameter), kodiert wie die abgegebenen Karten. Sie begannen mit dem Gewicht 0. Die Kontrolle `nnet-290k-v8` lernte
ohne sie genauso lange, 1,5 Mio. Runden ab `nnet-290k-v7b`. `nnet-316k-v1-avg` ist der Mittelwert der Gewichte beider Netze, ohne weiteres Training.

| Netz                  | gegen Referenz | Punkte | gegen Menschenkenner | Fehler |
|-----------------------|----------------|--------|----------------------|--------|
| `nnet-290k-v7b`       | 74,3 ± 0,4 %   | +36,7  | 58,3 ± 0,5 %         | 0,056  |
| `nnet-290k-v8`        | 76,3 ± 0,4 %   | +41,9  | 60,9 ± 0,5 %         | 0,048  |
| `nnet-316k-v1`        | 76,3 ± 0,4 %   | +41,3  | 60,7 ± 0,4 %         | 0,047  |
| `nnet-316k-v1-avg` | 77,1 ± 0,4 %   | +42,9  | 61,1 ± 0,4 %         | 0,045  |

- **Das längere Training hilft,** das Schupf-Wissen nicht messbar: Direkt gewinnt `nnet-316k-v1` gegen `nnet-290k-v8` 49,6 ± 0,4 %.
- **Menschen nutzen das Wissen, aber selten.** Der Menschenkenner kannte die Geber schon. Vertauscht man sie, wählt er beim Wunsch in 9,3 % der Fälle
  anders, beim großen Tichu in 4,3 %, beim Stechen eines Gegners in 4,1 %, beim Ausspielen in 3,5 %, beim kleinen Tichu in 1,6 %. Wo mindestens 90 %
  der Menschen dasselbe täten, ändert sich praktisch nie etwas.
- **Neues Kriterium 34:** kleines Tichu, obwohl der Partner den Hund geschupft hat. Menschen sagen dann in 4,1 % der Fälle an, `nnet-290k-v7b` in 4,2 %,
  `nnet-316k-v1` in 2,5 %. Das ist keine Schwäche und wird nicht geübt.

**Entscheidung:** Weiter mit dem Mittelwert. Er ist nirgends schlechter und behält das Schupf-Wissen.

### Hund und Mah Jong beim Schupfen

Gemessen am 29.12.2026, angeregt durch die Auswertung der [Topspieler](Literatur.md#schupfen-der-topspieler-2024). Netz und Menschen bekommen dieselben
Hände aus 30.000 Runden der Brettspielwelt; „Mensch“ sind unsere Vorbilder. Anteil in %, der zum Partner geht:

| Situation                                              | Fälle | Mensch | `nnet-316k-v3-avg` |
|--------------------------------------------------------|-------|--------|--------------------|
| Hund, niemand hat angesagt, keine Topkarte             | 1.863 | 5      | 5                  |
| Hund, niemand hat angesagt, 1 Topkarte                 | 4.540 | 6      | 4                  |
| Hund, niemand hat angesagt, 2 Topkarten                | 3.394 | 15     | 8                  |
| **Hund, niemand hat angesagt, mindestens 3 Topkarten** | 1.329 | **28** | **3**              |
| **Mah Jong, linker Gegner hat großes Tichu**           | 1.595 | **50** | **30**             |
| Mah Jong, rechter Gegner hat großes Tichu              | 1.665 | 1      | 2                  |

Topkarten sind Drache, Phönix und Asse. Statt zum Partner geht der Hund bei mindestens drei Topkarten meist nirgendwohin (72 %) oder zum linken Gegner (22 %).

**Kostet das Punkte?** Nein. Je 6.000 Runden, in denen das Netz anders schupft, wurden mit denselben Karten zweimal gespielt, an allen Plätzen
`nnet-316k-v3-avg`. Geht die Karte doch zum Partner, holt das Team weniger:

| Zum Partner statt nach Wahl des Netzes          | Punkte je Runde |
|-------------------------------------------------|-----------------|
| Hund mit mindestens 3 Topkarten                 | −19,2 ± 2,3     |
| Mah Jong, linker Gegner hat großes Tichu        | −23,3 ± 3,9     |

- **Das Netz spielt hier anders als Menschen, aber nicht schlechter.** Das gilt nur unter seinesgleichen: Ein menschlicher Partner spielt mit dem Hund anders weiter.
- **Der Unterschied stört deshalb vor allem das menschliche Spiel.** Beides sind jetzt Kriterien (35 und 36). Sie werden nur beobachtet (`WATCHED`), auch bei den Netzen
  aus Generation 5. Ob sie gezielt geübt werden, ist noch nicht entschieden.

## Endbewertung

Alle bisherigen Messungen lassen zwei gleiche Partner gegen zwei gleiche Gegner antreten. Am Tisch sitzt die KI aber neben Fremden, und jeder spielt
anders. Die Endbewertung (`ai/training/arena/arena.py`) setzt sie deshalb **allein an gemischte Tische**: Partner und beide Gegner werden für jede Partie
ausgelost. Jeder Agent spielt dieselben Tische mit denselben Karten, so zählt nur sein eigener Beitrag. Das Spielprogramm bleibt unverändert, und keiner der
menschlichen Typen kam je im Training vor. Der Menschenkenner, aus dem sie entstehen, half dort aber beim Nachahmen der Menschen und saß bei `nnet-316k-v2b` und `-v2c` mit am Übungstisch.

### So verschieden spielen Menschen

Ausgezählt am 28.12.2026 an 454 zufälligen Spielern der Brettspielwelt mit mindestens 50 Partien Erfahrung, je bis zu 300 Runden. „Selten“ und „oft“: Nur jeder
zwanzigste liegt noch darunter oder darüber, Zufallsschwankungen sind herausgerechnet.

| Gewohnheit                                       | selten | mittel | oft  |
|--------------------------------------------------|--------|--------|------|
| gibt einem Gegner den Hund                       | 6 %    | 41 %   | 91 % |
| gibt dem Partner den Hund                        | 1 %    | 10 %   | 34 % |
| gibt dem Partner eine Topkarte, wenn er eine hat | 19 %   | 45 %   | 67 % |
| sagt großes Tichu an                             | 0,2 %  | 5 %    | 18 % |
| sagt kleines Tichu an                            | 9 %    | 19 %   | 28 % |
| spielt eine Straße an, wenn er eine hat          | 37 %   | 46 %   | 56 % |
| übersticht den Partner, wenn es geht             | 25 %   | 32 %   | 39 % |
| sticht den Gegner, wenn es geht                  | 63 %   | 70 %   | 77 % |
| wirft eine Bombe bei der ersten Gelegenheit      | 4 %    | 7 %    | 12 % |

### Die Mitspieler

| Gruppe            | Anteil | Wer                                                                                                                |
|-------------------|--------|--------------------------------------------------------------------------------------------------------------------|
| menschliche Typen | 80 %   | Durchschnitt, Draufgänger, Vorsichtiger, Großzügiger, Geiziger, Hund zum Gegner, Hund behalten, Anfänger           |
| Computerspieler   | 20 %   | `heuristik-v2`, `zero-selfplay-144k-v1`, `behavior-selfplay-144k-v2`, `behavior-selfplay-279k-v2`, `nnet-290k-v1e` |

**Auslosung:** für jeden der drei Plätze zuerst die Gruppe, dann darin jeder gleich wahrscheinlich: jeder menschliche Typ mit 10 %, jeder Computerspieler mit 4 %.
Die KI soll vor allem mit Menschen gut spielen, deshalb zählen die menschlichen Typen am meisten. Die Computerspieler sind dabei, damit sie auch auf ganz andere
Spielweisen trifft. Die genaue Zahl 80 ist eine Setzung, keine Messung.

**So entstehen die menschlichen Typen** (`ai/training/arena/characters.py`): Jeder ist eine Kopie des Menschenkenners `human-316k-v3`. Umtrainiert wurde nichts, die Eigenart
kommt durch einen direkten Eingriff in die Gewichte dazu.

| Typ             | Eingriff                                                                    |
|-----------------|-----------------------------------------------------------------------------|
| Durchschnitt    | kleine Abzüge auf „Tichu ansagen“ und „Partner bekommt eine Topkarte“       |
| Draufgänger     | Zuschlag auf „Tichu ansagen“                                                |
| Vorsichtiger    | größerer Abzug auf „Tichu ansagen“                                          |
| Großzügiger     | kein Abzug auf „Partner bekommt eine Topkarte“                              |
| Geiziger        | größerer Abzug auf „Partner bekommt eine Topkarte“                          |
| Hund zum Gegner | Zuschlag auf „ein Gegner bekommt den Hund“, Abzug auf „der Partner bekommt ihn“ |
| Hund behalten   | Abzug auf „irgendwer bekommt den Hund“                                      |
| Anfänger        | alle Gewichte zufällig um etwa 30 % verfälscht, immer gleich                |

Topkarten sind hier Drache, Phönix und Ass. Alle übrigen Abzüge und Zuschläge des Durchschnitts gelten auch für die anderen Typen.

- **Was ein Zuschlag bewirkt:** Einen festen Schwellenwert gibt es nicht, das Netz vergleicht Noten. Vor einem Zug bewertet es die Spielsituation einmal mit und einmal
  ohne Ansage, die höhere Note gewinnt. Beim Draufgänger kommt auf die Note mit Ansage ein fester Betrag dazu. Ein knappes „lieber nicht“ wird so zum „doch“, ein
  aussichtsloses Blatt bleibt ohne Ansage. Beispiel mit erfundenen Noten und einem Zuschlag von 0,09:

  | Blatt   | ohne Ansage | mit Ansage | ohne Zuschlag | mit Zuschlag             |
  |---------|-------------|------------|---------------|--------------------------|
  | stark   | 0,50        | 0,70       | sagt an       | 0,79: sagt an            |
  | knapp   | 0,50        | 0,45       | sagt nicht an | 0,54: **sagt an**        |
  | schwach | 0,50        | 0,10       | sagt nicht an | 0,19: sagt nicht an      |

- **Wie groß er ist:** so, dass die Gewohnheit etwa auf „selten“ oder „oft“ aus der Tabelle oben kommt, also wie bei jedem zwanzigsten Spieler. Auch der Durchschnitt braucht
  kleine Abzüge, weil der Menschenkenner von guten Spielern gelernt hat und nicht vom Durchschnitt aller.
- **Der Anfänger** hat durch die verfälschten Gewichte feste falsche Vorlieben und verliert rund 18 Punkte je Runde.
- **Grenze:** Außerhalb ihrer Eigenart spielen alle Typen außer dem Anfänger gleich. Echte Menschen unterscheiden sich in vielem gleichzeitig.

### Ergebnis

Auf der Diagrammseite steht es im Reiter „Endbewertung“. Gerechnet am 29.12.2026, 16.000 Tische je Agent, je Tisch eine ganze Partie. ± ist der Standardfehler.

| Agent                 | gewonnen     | Punkte je Runde | Vorsprung vor `nnet-290k-v7b` |
|-----------------------|--------------|-----------------|-------------------------------|
| `nnet-290k-v8`        | 61,2 ± 0,4 % | +16,3 ± 0,7     | +1,9 ± 0,4                    |
| `nnet-316k-v2-avg` | 60,9 ± 0,4 % | +16,1 ± 0,7     | +1,7 ± 0,4                    |
| **`nnet-316k-v3-avg`** | 60,8 ± 0,4 % | +16,4 ± 0,7     | +1,6 ± 0,4                    |
| `nnet-316k-v1-avg` | 60,8 ± 0,4 % | +16,2 ± 0,7     | +1,5 ± 0,4                    |
| `nnet-290k-v7b`       | 59,2 ± 0,4 % | +12,6 ± 0,7     |                               |
| `heuristik-v2`        | 27,9 ± 0,3 % | −40,2 ± 0,6     | −31,3 ± 0,5                   |

- **Alle Netze von Generation 4 schlagen `nnet-290k-v7b`,** untereinander sind sie gleich stark, auch `nnet-290k-v8` ohne Schupf-Wissen. Der Gewinn kommt also vom
  längeren Üben.
- **Der Vorsprung ist klein,** weil die KI nur einen von vier Plätzen hat. Zwei gleiche Partner gegen zwei `nnet-290k-v7b` gewinnen 53,9 %.
- **Partner:** Am besten läuft es mit dem Draufgänger (66 %) und dem, der den Hund behält (66 %), am schlechtesten mit `heuristik-v2` (41 %) und
  `zero-selfplay-144k-v1` (43 %).
- **Nur menschliche Typen am Tisch** (8172 Partien): `nnet-316k-v3-avg` 59,5 %, `nnet-290k-v7b` 58,5 %. Der Vorsprung von 1,0 ± 0,6 ist für sich allein nicht gesichert.
- **Die wichtigsten Kennzahlen** (`nnet-316k-v3-avg`, Option `--final` von `arena.py`):

  | Ausgewertet                       | Partien | gewonnen     | Punkte je Runde |
  |-----------------------------------|---------|--------------|-----------------|
  | alle Partien                      | 16.000  | 60,8 ± 0,4 % | +16,4 ± 0,7     |
  | nur Partien mit guten Mitspielern | 6416    | 57,1 ± 0,6 % | +10,0 ± 1,0     |

- **Wer sind die guten Mitspieler?** Dieselben Partien 13-mal ausgewertet, jedes Mal ohne die Partien mit einem bestimmten Mitspieler. Schneidet die KI ohne ihn schlechter
  ab, ist er ein schwacher Mitspieler, denn er sitzt doppelt so oft beim Gegner wie als Partner. Änderung gegenüber allen Partien:

  | ohne                      | gewonnen (Prozentpunkte) | Punkte je Runde | gut?  |
  |---------------------------|--------------------------|-----------------|-------|
  | Durchschnitt              | +0,56 ± 0,27             | +1,59 ± 0,40    | ja    |
  | Draufgänger               | +0,88 ± 0,27             | +0,79 ± 0,43    | ja    |
  | Hund zum Gegner           | +0,51 ± 0,27             | +0,75 ± 0,40    | ja    |
  | Hund behalten             | +0,04 ± 0,27             | +0,57 ± 0,39    | ja    |
  | Geiziger                  | +0,26 ± 0,27             | +0,55 ± 0,39    | ja    |
  | Vorsichtiger              | −0,04 ± 0,27             | +0,52 ± 0,38    | ja    |
  | Großzügiger               | +0,25 ± 0,27             | +0,49 ± 0,40    | ja    |
  | nnet-290k-v1e             | +0,25 ± 0,11             | −0,12 ± 0,25    | ja    |
  | behavior-selfplay-144k-v2 | −0,08 ± 0,12             | −0,16 ± 0,25    | nein  |
  | behavior-selfplay-279k-v2 | −0,16 ± 0,12             | −0,41 ± 0,25    | nein  |
  | zero-selfplay-144k-v1     | −0,39 ± 0,11             | −0,99 ± 0,25    | nein  |
  | heuristik-v2              | −0,86 ± 0,12             | −1,77 ± 0,25    | nein  |
  | Anfänger                  | −1,50 ± 0,27             | −1,89 ± 0,39    | nein  |

  Die Größe der Änderung ist kein Maß für die Stärke: Ein menschlicher Typ sitzt an 27 % der Tische, ein Computerspieler nur an 12 %. Knapp ist die Entscheidung bei
  `nnet-290k-v1e` und den beiden `behavior-selfplay`-Netzen. Eine Ausgleichsrechnung über alle Plätze bestätigt sie: Gegenüber dem Durchschnitt kostet `nnet-290k-v1e` sein Team
  6,7 ± 2,2 Punkte je Runde, etwa so viel wie der Vorsichtige (5,9 ± 1,6), die beiden anderen Netze 11,4 und 15,4 ± 2,2.

- **Warum schadet manches Unübliche noch?** Nachweisbar ist es bei drei von 35 Kriterien (60.000 Runden Selbstspiel):

  | Unüblich                                                       | Mensch | Endgewinner | Wirkung je Fall | je 100 Runden, vier Spieler |
  |----------------------------------------------------------------|--------|-------------|-----------------|-----------------------------|
  | Partner hat Tichu, der Hund bleibt aber auf der Hand (13)      | 36,9 % | 32,8 %      | −11,0 ± 4,2     | −58                         |
  | Wünscht sich einen Rang, den es selbst noch hat (21)           | 17,9 % | 19,7 %      | −4,9 ± 2,0      | −95                         |
  | keine lose Karte auf die kleine Einzelkarte des Partners (26)  | 23,3 % | 28,6 %      | −2,2 ± 1,0      | −54                         |

  - **21 und 26 wurden geübt** und sind seltener geworden (21: von 35,7 % bei `nnet-290k-v1e`, 26: von 33,8 % bei `nnet-290k-v6b`). Die Vorbilder machen es aber selbst in 18 und 23 % der
    Fälle. Üben führt höchstens bis dorthin, nicht auf null.
  - **13 wurde nie geübt:** Menschen behalten den Hund noch öfter als die KI. Üben mit Vorbildern könnte es verschlimmern.
  - **Aus dem Selbstspiel** lernt das Netz es kaum: Alle drei zusammen kosten einen Spieler rund 0,5 Punkte je Runde, das geht im Kartenglück unter.
  - **Keine feste Regel:** Die Wirkung ist ein Mittelwert, im Einzelfall kann das Unübliche richtig sein.
- **Vorbehalte:** Die menschlichen Typen sind Abwandlungen des Menschenkenners, keine echten Menschen, und er half beim Training aller dieser Netze. In
  `nnet-316k-v3-avg` steckt außerdem Übung mit ihm am Tisch (Protokoll 25). Unter den Computerspielern sind Vorgänger der Netze.

**Entscheidung:** `nnet-316k-v3-avg` spielt seit dem 29.12.2026 am Tisch, dort unter dem Namen `tichu-316k-v1`. Gleich stark an den gemischten Tischen, hat es den kleinsten Fehler und weiß, welche Schupfkarte von
wem kam.

## Generation 5

Teil 2 des Trainings: Das Netz lernt den Verlauf der Runde. **Abgeschlossen am 30.12.2026: Der Verlauf bringt keinen klaren Gewinn**, am Tisch bleibt `nnet-316k-v3-avg`.
Die Geschichte erzählt `training2.php`.

| Generation       | Idee                                                  | Name der Netze |
|------------------|-------------------------------------------------------|----------------|
| 5.1) Notizzettel | Das Programm fasst den Verlauf in Merkmalen zusammen. | `nnet-426k-v1` |
| 5.2) Zugliste    | Die letzten Züge sind direkt die Eingabe.             | `nnet-613k-v1` |
| 5.3) Gedächtnis  | Das Netz merkt sich selbst, was wichtig war (GRU).    | `gru-367k-v1`  |

- **Referenz** ist `nnet-316k-v3-avg`, das Netz am Tisch. Gegen die bisherige Referenz gewinnt es schon 78 % der Partien, weitere Fortschritte sähe man dort kaum noch.
- **Eine Generation, drei Ideen:** Jede beginnt mit demselben Netz, damit der Vergleich fair ist. Generation 5.4, die mehrere Ideen kombinieren sollte, entfällt, weil keine klar hilft.
- **Danach:** [Generation 6 und 7](#danach-generation-6-und-7), erst ein Lehrer mit perfektem Wissen, dann Probespiele.
- **Name am Tisch:** Ein neuer Endgewinner heißt dort wieder `tichu-…k-v1`.

### Ergebnisse von Generation 5

Je 12.000 Partien gegen `nnet-316k-v3-avg`. Fehler: 0 = wählt immer wie gute Menschen, wo sie sich einig sind, 1 = nie.

| Netz                              | gelernte Runden | gewonnene Partien | Punkte je Runde | Fehler |
|-----------------------------------|-----------------|-------------------|-----------------|--------|
| `nnet-316k-v3-avg`, Referenz      |                 | 50 %              | 0               | 0,0420 |
| `nnet-426k-v1b`, Notizzettel      | 6 Mio.          | 51,8 ± 0,4 %      | +5,0 ± 1,1      | 0,0441 |
| `nnet-316k-v4`, Kontrolle         | 6 Mio.          | 51,9 ± 0,4 %      | +3,4 ± 1,0      | 0,0420 |
| `nnet-613k-v1a`, Zugliste         | 1,5 Mio.        | 50,3 ± 0,4 %      | +1,9 ± 1,1      | 0,0405 |
| `nnet-613k-v1b`, Wiederholung     | 1,5 Mio.        | 51,6 ± 0,4 %      | +1,1 ± 1,1      | 0,0410 |
| `gru-367k-v1a`, Gedächtnis        | 1,5 Mio.        | 50,9 ± 0,4 %      | +1,7 ± 1,1      | 0,0393 |
| `gru-367k-v1b`, Wiederholung      | 1,5 Mio.        | 51,6 ± 0,4 %      | +1,7 ± 1,1      | 0,0407 |

- **Der Verlauf hilft höchstens wenig:** Die Kontrolle kennt ihn nicht und ist fast genauso stark. Direkt gegen sie gewinnt `nnet-426k-v1b` 51,1 ± 0,3 % (24.000 Partien). Ob das am
  Notizzettel liegt oder Zufall des Trainings ist, zeigt ein einzelner Lauf nicht.
- **Zwei gleiche Läufe** lagen bis zu 1,3 Prozentpunkte auseinander. Kleinere Unterschiede zwischen den drei Ideen sagen deshalb nichts.
- **Nicht ausgeschlossen** ist ein sehr kleiner Vorteil von weniger als etwa einem Prozentpunkt.
- **Auch der Fehler** unterscheidet sich kaum, 0,01 kann Zufall sein.
- **Die Menschenkenner** profitieren ebenso wenig. So oft liegen sie bei den zurückgehaltenen Partien daneben: ohne Verlauf 18,96 % (`human-316k-v3`), mit Notizzettel 18,92 %
  (`human-426k-v1`), mit Zugliste 18,73 % (`human-613k-v1`).

### Was das Netz noch nicht sieht

Das Netz sieht bisher ein Foto des Tisches, ein guter Spieler erinnert sich an den ganzen Film. Was er beobachten kann, das Netz aber nicht bekommt:

| Beobachtung                          | Was man daraus schließen kann                                                              |
|--------------------------------------|--------------------------------------------------------------------------------------------|
| wer früher worauf gepasst hat        | Wer auf einen König passt, hat vermutlich nichts Höheres oder spart es auf.                |
| wer einen Wunsch nicht erfüllt hat   | Wer nicht bedient, obwohl die Karte spielbar gewesen wäre, hat sie nicht.                  |
| in welcher Form gespielt wurde       | Wer sein Ass einzeln spielt, hat wohl kein zweites. Bekannt sind nur Wert und Anzahl.      |
| in welcher Reihenfolge gespielt wurde | was jemand zuerst ausspielt, wer welche Stiche gewinnt                                    |
| welche Farben gefallen sind          | ob noch jemand eine Farbbombe haben kann                                                   |

All das steckt im Verlauf der Runde. Danach fehlen nur noch die Spielweise der Mitspieler über mehrere Runden und ihre Bedenkzeit.

### Die drei Ideen im Vergleich

|                          | 5.1) Notizzettel                           | 5.2) Liste der letzten Züge                     | 5.3) Netz mit Gedächtnis                            |
|--------------------------|--------------------------------------------|-------------------------------------------------|-----------------------------------------------------|
| Eingabe                  | das Programm fasst den Verlauf zusammen    | z. B. die letzten 20 Züge, je Zug feste Plätze  | der ganze Verlauf, Zug für Zug                      |
| neue Eingaben            | 215                                        | 580                                             | 64 aus dem Gedächtnis-Netz                     |
| Netzart                  | MLP wie bisher                             | MLP wie bisher                                  | GRU liest den Verlauf, dahinter das MLP wie bisher  |
| vollständig              | fast, die genaue Reihenfolge fehlt         | nein, Älteres fällt heraus                      | ja                                                  |
| muss das Netz lernen     | was die fertigen Notizen bedeuten          | was wichtig ist, für jeden Platz einzeln        | was wichtig ist, einmal für alle Züge               |
| Aufwand                  | klein                                      | mittel                                          | groß, neuer Code für Training und PHP               |

- **Alle drei bauen auf dem jetzigen Netz auf,** auf `nnet-316k-v3-avg`, nicht aufeinander. So lassen sie sich fair vergleichen und gleichzeitig trainieren,
  je Node eine Idee. Was hilft, wird am Schluss kombiniert. Die neuen Eingaben des MLP beginnen mit dem Gewicht 0, das Netz spielt also zuerst genau wie vorher.
- **Notizzettel:** Das sind nur Beobachtungen, keine Regeln. Was daraus folgt, lernt das Netz selbst.
- **Gedächtnis:** Die GRU aktualisiert ihre Notizen nach jedem Zug. Weil der Verlauf für alle möglichen Züge derselbe ist, rechnet sie nur einmal je
  Entscheidung. Ein Transformer könnte mehr, braucht aber meist mehr Rechenzeit und mehr Beispiele.

```
Verlauf der Runde → GRU → etwa 64 Zahlen ─┐
                                          ├→ MLP (wie jetzt) → Note
jetzige 472 Eingaben ─────────────────────┘
```

### Danach: Generation 6 und 7

**Generation 6: Lehrer mit perfektem Wissen**

| Schritt | Was                                                                                                                                                         |
|---------|-------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 6.1     | [Schummler](#der-schummler) trainieren und mit `nnet-316k-v3-avg` vergleichen: Trainingsphasen, Lernkurven, Spielstärke.                                    |
| 6.2     | Aus dem Schummler den [Lehrer](#idee-lehrer-mit-offenen-karten) machen: Er lernt Situationen zu bewerten, in denen danach ein faires Netz weiterspielt.     |
| 6.3     | `nnet-316k-v3-avg` spielt gegen sich selbst weiter, der Lehrer bewertet die Situationen. Daraus entsteht `nnet-316k-v6`. Zur Kontrolle übt ein zweites Netz genauso lange ohne Lehrer. |

- **Voraussetzung für 6.2:** Der Schummler spielt deutlich besser als `nnet-316k-v3-avg`.
- **Warum 6.2 nötig ist:** Der Schummler bewertet eine Situation so, als spielte danach er selbst weiter. Das faire Netz kann das nicht und würde zu Riskantes lernen.
- **Gewinner:** `nnet-316k-v3-avg` oder `nnet-316k-v6`, das stärkere kommt in Generation 7 zum Einsatz. Hier heißt es „ausgewähltes Netz der 6. Generation“.

**Generation 7: Probespiele**

| Schritt | Was                                                                                                                                                         |
|---------|-------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 7.1     | [Probespieler](#idee-das-endspiel-durchrechnen): kein Netz, er setzt in den Probespielen das ausgewählte Netz der 6. Generation ein. Die verdeckten Karten werden zufällig und regelkonform verteilt. Wie viel besser ist er, wie viel langsamer, und reicht das Tempo für PHP am Tisch? |
| 7.2     | [Hellseher](#der-hellseher) gegen das ausgewählte Netz der 6. Generation: wie der Probespieler, kennt aber alle Karten und braucht nur ein Probespiel.      |
| 7.3     | Wie 6.3 mit einem anderen Lehrer: einmal dem Hellseher, einmal dem Probespieler. Schüler ist das ausgewählte Netz der 6. Generation.                         |

- **Drei Probespieler in 7.1:** Er tritt mit mehreren Stufen gegen die Referenz an, etwa mit 10, 20 und 30 Probespielen je möglichem Zug. Welche Stufen es genau werden, hängt von der
  Bedenkzeit ab.
- **Warum auch der Probespieler als Lehrer:** Der Hellseher begründet Züge mit Karten, die der Schüler nicht sieht. Der Probespieler weiß nur, was auch der Schüler weiß.
- **Der Probespieler lernt nicht selbst,** denn er ist kein Netz. Wird das Netz in seinen Probespielen besser, wird vermutlich auch er besser.
- **Rechenzeit:** Ab Generation 7 messen wir für jede KI auch die Zeit in Sekunden pro Runde, jeweils Minimum, Durchschnitt und Maximum. Die Referenz wird zum Vergleich mitgemessen.
    - **Am Tisch (PHP):** reine Rechenzeit einer KI auf einem Platz, ohne Animationen und Wartezeiten, alle auf demselben Rechner. Dazu der längste einzelne Zug.
    - **Training:** Minimum und Maximum kommen aus den Durchläufen zu je 8000 Runden. Der Node steht dabei, denn mit Grafikkarte geht es viel schneller. Probespieler und Hellseher
      werden nicht trainiert.

**Gewinner, Endbewertung, Destillation**

- **Es gewinnt die stärkste faire KI.** Schummler und Hellseher laufen außer Konkurrenz.
- **Sie muss menschlich spielen:** nichts Unübliches, das ihr nachweislich schadet.
- **Sie muss schnell genug sein:** höchstens etwa zwei Sekunden je Zug auf dem Webspace.
- **Danach** folgt die Endbewertung, dann die [Destillation](#idee-destillation). Für das verkleinerte Netz wird die Endbewertung kurz wiederholt.

**Begriffe:**

| Name         | sieht alle Karten | was er tut                                                                                                    |
|--------------|-------------------|---------------------------------------------------------------------------------------------------------------|
| Lehrer       | ja                | Netz, das nur benotet. Gelernt hat es durch Zusehen.                                                          |
| Schummler    | ja                | Netz, das selbst spielt und ausgebildet wird wie das Netz am Tisch. Zeigt, was ohne Probespiel höchstens möglich ist. |
| Hellseher    | ja                | Spielt jeden möglichen Zug mit den echten Karten virtuell zu Ende und nimmt den besten.                       |
| Probespieler | nein              | Wie der Hellseher, aber ehrlich: Die fremden Karten werden viele Male zufällig verteilt, es zählt der Durchschnitt. |

### Der Schummler

Er zeigt, wie viel höchstens möglich ist, wenn ein Netz ohne Probespiele entscheidet. Deshalb wird er ausgebildet wie das Netz am Tisch, sieht aber alle Karten:
Vortraining mit Partien der Brettspielwelt, Selbstspiel, zuletzt Menschen als Vorbild und unübliches Verhalten gezielt wegüben. **Am Tisch sitzt immer nur ein Schummler**, im Training, beim
Messen und in den Kurven; sein Partner und beide Gegner spielen fair.

**Vortraining:** `cheater-402k-v1` lernte aus rund 1 Mio. Runden der Brettspielwelt, sah dabei aber schon alle vier Hände. Danach wählt es in 71 % der Entscheidungen wie der Mensch und gewinnt
27,5 ± 0,8 % der Partien. Damit beginnt das Selbstspiel.

**Eingaben und Name:** Er bekommt die 472 Eingaben des Netzes am Tisch und 168 für die Karten der drei anderen, zusammen 640. Die 402k im Namen sind nicht die Eingaben, sondern die gelernten Werte
(402.177). Beim Netz am Tisch sind es 316k, weil ihm die 168 Eingaben fehlen.

**Die ersten 504.000 Runden:** `cheater-402k-v2` lernt im Selbstspiel, die drei Mitspieler sind von Anfang an `nnet-316k-v3-avg`. Lernziel sind gewonnene Partien (TD-Lernen, 2 % zufällige Züge).

Gewonnene Partien eines einzelnen Schummlers gegen `nnet-316k-v3-avg`, je 2.400 Partien, je ± 0,8 bis 0,9 Prozentpunkte. 50 % = gleich stark.

| Netz               | 0      | 72.000 | 144.000 | 216.000 | 288.000 | 360.000 | 432.000 | 504.000    | Punkte je Runde am Ende |
|--------------------|--------|--------|---------|---------|---------|---------|---------|------------|-------------------------|
| `cheater-402k-v2`  | 27,5 % | 38,3 % | 39,2 %  | 41,8 %  | 44,3 %  | 43,5 %  | 45,5 %  | **48,2 %** | −3,7 ± 2,9              |

- **Er steigt am Ende noch.** Weitertrainiert wird er als `cheater-402k-v3a` und `cheater-402k-v3b`.
- **Zum Vergleich:** Das faire Netz aus Generation 1 im gleichen Alter (`behavior-selfplay-279k-v1`) gewinnt auf demselben Platz 17,2 ± 0,7 %.

**Er ist die maximale Obergrenze ohne Probespiele,** so stark wie möglich ausgebildet. Frage: Wie gut kann ein Netz spielen, das alle Karten sieht? Darüber liegt nur noch der Hellseher, der zusätzlich probespielt.

**Hilft ihm das Üben an menschlichen Partien?** Die Menschen sahen die anderen Karten nicht, das Üben könnte ihm also auch gute Züge abgewöhnen. Deshalb teilt sich das Training bei
504.000 Runden in zwei Zweige:

- **Ohne Üben:** `cheater-402k-v3a`.
- **Mit Üben:** `cheater-402k-v3b`, sonst gleich (Gewicht 0,1, Abweichungen 0,03; gezielt geübt werden die Kriterien 13, 22, 24, 25, 27 und 28, bei denen ihm das Unübliche keine nachweisbaren Punkte bringt).

Das Üben beginnt sofort, also bei 504.000 Runden. Der stärkere Zweig wird der Schummler.

- **Gemessen** wird gegen `tichu-316k-v1`, die KI am Tisch (Kopie von `nnet-316k-v3-avg` aus Generation 4). Sie sitzt auf allen drei anderen Plätzen, als Partner wie als Gegner (`measure.py --alone`).
- **Beide Zweige** sehen zusätzlich die Karten der anderen, das sind 168 weitere Eingaben.
- **Woher die Schupfkarten kamen (neu in Generation 4), braucht er nicht:** Diese Eingaben dienen wie der Verlauf nur dazu, auf verdeckte Karten zu schließen. Abgeschaltet spielte `cheater-402k-v2`
  gleich gut (+1,7 ± 2,8 Punkte je Runde). Beim Training in Generation 4 bringen sie ihm also nichts.
- **Welche Karten er selbst abgab (schon in Generation 1), braucht auch er:** Ohne diese Eingabe wäre der Moment des Schupfens nicht vollständig abgebildet. Er wählt die drei Karten nacheinander,
  zuerst für den Partner, dann für rechts, dann für links. Eine schon gewählte Karte ist nicht mehr in seiner Hand, liegt aber auch noch bei keinem Mitspieler, denn getauscht wird erst, wenn alle gewählt haben. Nur diese Eingabe
  sagt ihm, was er schon wem zugedacht hat; die offenen Karten zeigen es nicht. Beim Schupfen abgeschaltet verliert er 20,0 ± 2,8 Punkte je Runde. Nach dem Tausch sieht er die Karten bei den
  Mitspielern, dort abgeschaltet verliert er nichts (+2,9 ± 2,8).
- **Obergrenze in allen Generationen:** Seine Lernkurve soll in der Trainingsgeschichte außer Konkurrenz mitlaufen, wie der random-v1 als Untergrenze. Trainiert wurde er erst für Generation 6,
  in die früheren wird seine Kurve nachträglich eingezeichnet.

### Der Hellseher

Er prüft jeden möglichen Zug mit den echten Karten in einem Probespiel bis zum Ende der Runde. Zuerst spielte dabei auf allen Plätzen `nnet-316k-v3-avg` (+206 ± 19 Punkte je Runde).
Die nächste Fassung setzt den Schummler ein. Sie ist beschlossen, aber noch nicht gebaut.

| Platz                                  | spielt im Probespiel                 |
|----------------------------------------|--------------------------------------|
| Hellseher selbst                       | der Schummler                        |
| Partner, wenn er auch Hellseher ist    | der Schummler, sonst müssten sich beide endlos gegenseitig durchrechnen |
| eine KI                                | genau diese KI                       |
| Probespieler oder Mensch               | das ausgewählte Netz der 6. Generation |

- **Voraussetzung:** Der Schummler spielt deutlich besser als das ausgewählte Netz der 6. Generation. Das wird zuerst gemessen, mit 12.000 Partien.
- **Ein Probespiel je Zug reicht,** denn die Netze entscheiden in derselben Situation immer gleich. Sitzen nur Netze am Tisch, sind ihre Antworten exakt vorhergesagt, bei Menschen und
  Probespieler nur geschätzt.
- **Kein Merken nötig:** Der Zug, den der Schummler wählen würde, ist immer unter den geprüften. Spielen die anderen wie angenommen, kann das erwartete Ergebnis von Zug zu Zug nicht sinken.
- **Warum die Gegner nicht der Schummler spielen:** Der Hellseher rechnete dann mit Gegnern, die seine Karten sehen, und die sitzen nicht am Tisch.
- **Der Verlauf der Runde** ist für ihn unwichtig. Man braucht ihn nur, um auf verdeckte Karten zu schließen.
- **Fast das Maximum, nicht ganz:** Er prüft nur seinen nächsten Zug, danach übernimmt der Schummler. Braucht ein Plan zwei ungewöhnliche Züge hintereinander, kann er ihn übersehen.
  Das Ergebnis ist also eine Untergrenze, und es gilt nur gegen die Gegner, mit denen gemessen wurde.
- **Wie nah am Maximum:** In einer kleinen Stichprobe soll er zwei eigene Züge im Voraus durchprobieren. Bringt das kaum mehr Punkte, ist er vermutlich nah dran.
- **Für ehrliche Spieler unerreichbar:** Wie weit man ohne Schummeln kommt, zeigt der Probespieler.

### Idee: das Endspiel durchrechnen

Vorgemerkt am 29.12.2026, gehört zu Generation 7. Vorbild ist die Semesterarbeit von [Peter Müller](Literatur.md#peter-müller-2020).

**Erste Messungen, 30.12.2026:** Durchgerechnet wurde nicht nur das Endspiel, sondern jeder Zug der Runde. Gegner war `nnet-316k-v3-avg`, das auch in den Probespielen alle Plätze spielt.

| Spieler                                        | Punkte je Runde                                    |
|------------------------------------------------|----------------------------------------------------|
| Hellseher                                      | +206 ± 19                                          |
| Probespieler, 20 Verteilungen je Entscheidung  | −12,0 ± 4,3                                        |
| Probespieler, bis zu 100 Verteilungen          | **+23,6 ± 2,1** nach 1.992 Kartenverteilungen      |

- **Zu wenige Probespiele schaden:** Mit 20 Verteilungen hält er zufällig gute Ergebnisse für echte Vorteile und sagt zu oft Tichu an.
- **Noch ohne Menschenkenner:** Alle möglichen Verteilungen zählen gleich viel. Der Verlauf der Runde könnte hier helfen: Verteilungen, die nicht zu den bisherigen Zügen passen, zählten
  dann weniger. Dass unsere Netze aus dem Verlauf keinen klaren Vorteil zogen (Generation 5), schließt das nicht aus.

Der ursprüngliche Plan betrifft nur das Endspiel:

Gegen Ende einer Runde gibt es nur noch wenige mögliche Verteilungen der fremden Karten. Die KI kann dann vorausdenken:

1. Sie zählt die Verteilungen auf, die nach den gespielten Karten noch möglich sind. Die Karten der anderen kennt sie nicht.
2. Der [Menschenkenner](#der-menschenkenner) schätzt, wie gut jede Verteilung zu den bisherigen Zügen passt.
3. Sie spielt ihre möglichen Züge für diese Verteilungen zu Ende und wählt den, der im gewichteten Mittel am besten abschneidet.

- **Interessant ist, wie stark die KI damit werden kann.** Das menschliche Spiel soll am Ende aber nicht darunter leiden. Gemessen wird deshalb beides,
  die gewonnenen Partien und der Fehler gegenüber den Menschen.
- **Zu Ende spielt das Netz, nicht der Zufall.** Mit zufälligen Fortsetzungen waren die Noten in einer [Arbeit zu Doppelkopf](Literatur.md#johannes-obenaus-2017) zu ungenau.
- **Zwei Fassungen getrennt messen:** erst alle möglichen Verteilungen gleich gewichtet, dann mit dem Menschenkenner. In [anderen Arbeiten](Literatur.md#was-die-arbeiten-für-generation-7-bedeuten)
  war das Schätzen der Karten der unsichere Teil.
- **Richtig verteilen:** Gibt es zu viele Verteilungen, um alle durchzugehen, wird für jeden Versuch neu gemischt und ausgeteilt. Jede Karte einzeln
  auszulosen wäre falsch, weil die Spieler verschieden viele Karten haben ([Sievers](Literatur.md#silvan-sievers-2012)).
- **Zuerst messen, dann bauen:** Wie viele Punkte je Runde bringt es, und reicht die Rechenzeit auf dem Webspace?
- **Aus der Arbeit:** Dort brachte es 37 Punkte je Runde bei bis zu 10 Sekunden je Zug. Das Programm kannte allerdings die Spielweise der Gegner genau,
  bei uns ist weniger zu erwarten.

**Drei Schritte, der Einstieg in das Verfahren von [AlphaZero](ML-Verfahren.md#7-vergleich-mit-alphazero):**

| Schritt | Was                                                                                                  | Wann                                          |
|---------|------------------------------------------------------------------------------------------------------|-----------------------------------------------|
| 1       | Das Endspiel am Tisch durchrechnen und messen, was es bringt                                          | zuerst                                        |
| 2       | Früher aufhören: nur einige Züge weit rechnen, dann benotet das Netz die Situation                    | nur, wenn Schritt 1 zu lange rechnet          |
| 3       | Nur im Training durchrechnen, das Netz lernt aus den besseren Zügen und spielt am Tisch so schnell wie heute | nur, wenn Schritt 1 deutlich stärker spielt |

- **Was uns zu AlphaZero fehlt:** Selbstspiel und ein Netz, das Spielsituationen benotet, haben wir. Es fehlt das Vorausrechnen und das Lernen daraus. Mit Schritt 3
  hätten wir beides, aber nur für das Endspiel.
- **Die Menschen bleiben Lehrer**, anders als bei AlphaZero. Der Fehler wird in jedem Schritt mitgemessen.

### Idee: Lehrer mit offenen Karten

Vorgemerkt am 29.12.2026, gehört zu Generation 6. Ein erster Versuch schlug fehl (siehe unten), der zweite folgt mit dem Schummler. Verwandt mit der [Destillation](#idee-destillation), aber der Lehrer ist hier nicht größer, er sieht mehr.

Ein zweites Netz, der Lehrer, sieht im Training alle vier Hände und benotet damit die Spielsituationen. Das Netz am Tisch, der Schüler, sieht weiterhin nur seine eigenen Karten und lernt
diese Noten.

- **Wozu:** Bisher ist der Sollwert vor allem das Ergebnis einer einzigen gespielten Runde, und darin steckt viel Glück. Der Lehrer weiß, ob es an schlechten Karten oder an einem schlechten Zug lag.
- **Der Schüler rät keine einzelnen Karten.** Er lernt den Durchschnitt über alles, was er nicht wissen kann: Wie gut ist diese Situation im Mittel, wenn ich nur das hier sehe?
- **Der Lehrer benotet nur, er schlägt keine Züge vor.** Seine Züge setzen Wissen voraus, das am Tisch niemand hat.
- **Zuerst messen, dann bauen:** Trifft der Lehrer das Ergebnis der Runde deutlich besser als das heutige Netz? Wenn nicht, lohnt es sich nicht.
- **Kontrolle:** derselbe Schüler übt genauso viele Runden ohne Lehrer.
- **Vorbilder:** Ähnlich lernten [Suphx](https://arxiv.org/abs/2003.13590) (Mah-Jongg) und [PerfectDou](https://arxiv.org/abs/2203.16406) (DouDizhu, ein chinesisches Kartenspiel).

**Erster Versuch, 30.12.2026:** Der Lehrer `teacher-402k-v1` sah dem Netz am Tisch zu. Er sagt das Ergebnis der Runde besser voraus (46,3 statt 36,6 % erklärt). Trotzdem wurden seine
Schüler schwächer. Gemessen gegen `nnet-316k-v3-avg`:

| Netz                                   | gewonnene Partien                        | Fehler |
|----------------------------------------|------------------------------------------|--------|
| `nnet-316k-v5`, Kontrolle ohne Lehrer  | 50,4 ± 0,4 %                             | 0,0445 |
| Schüler                                | 48,0 ± 0,4 %                             | 0,0503 |
| Wiederholung                           | 47,7 ± 0,4 %                             | 0,0493 |
| Schüler, dessen Lehrer mitlernt        | 43,1 bis 47,5 %, nur Zwischenmessungen   |        |

- **Wahrscheinliche Ursache:** Der Lehrer erkennt, ob eine Lage gut ist, aber schlecht, welcher von mehreren Zügen der bessere ist. Spielt er selbst, verliert er 22 ± 3 Punkte je Runde.
- **Es liegt an der Ausbildung, nicht an den offenen Karten:** Ein Netz ohne offene Karten, das ebenso nur zusah, verliert sogar 55 ± 3 Punkte.
- **Zweiter Versuch:** mit einem Lehrer, der selbst stark spielt: in Generation 6 der Schummler, in Generation 7 der Hellseher und der Probespieler (siehe [Plan](#danach-generation-6-und-7)).
- **Lehrer mit offenen Karten haben einen Nachteil:** Der Hellseher spielt sein Ass z. B. nur, wenn er beim Partner den Drachen sieht. Für den Schüler sehen beide Fälle gleich aus, er bekäme
  widersprüchliche Antworten. Der Probespieler antwortet immer mit dem Zug, der im Durchschnitt am besten ist.
- **Ziel:** ein Netz, das ohne langes Rechnen fast so gut spielt wie sein Lehrer.

### Idee: Destillation

Vorgemerkt am 29.12.2026, noch nicht gebaut. Vorgesehen nach der Endbewertung.

Ein kleines Netz (der **Schüler**) lernt durch überwachtes Lernen, die Noten eines großen (des **Lehrers**) nachzumachen. Das große Netz darf so langsam sein, dass es für den Tisch nicht
taugt. Trainingsdaten gibt es fast endlos, denn der Lehrer kann beliebig viele Situationen benoten.

**Wozu bei uns:**

- **Ein viel größeres Netz nutzen:** Es wird auf den Rechnern im Heimnetz trainiert, am Tisch spielt der kleine Schüler.
- **Das Netz mit Gedächtnis (5.3) an den Tisch bringen:** `net.php` müsste das Gedächtnis nicht rechnen können. Der Schüler braucht dafür Notizzettel oder Zugliste, sonst fehlt ihm der Verlauf.
- **Mehrere gute Netze zusammenfassen:** Der Lehrer ist dann das Mittel ihrer Noten. Gewichte mitteln geht nur bei gleich gebauten, verwandten Netzen.

**Ablauf:**

1. **Großen Lehrer trainieren** und messen. Nur wenn er deutlich besser ist als das Netz am Tisch, geht es weiter.
2. **Trainingsdaten erzeugen,** drei Wege im Vergleich, siehe unten.
3. **Schüler lernen lassen:** Sollwert ist die Note des Lehrers für jede Möglichkeit, nicht das Ergebnis der Runde.
4. **Messen:** gewonnene Partien, Fehler gegenüber den Menschen, Kriterien und Zeit je Zug in PHP, gegen den Lehrer und gegen das Netz am Tisch.

**Drei Wege zu den Trainingsdaten, sie werden verglichen:**

|          | 8.1: Runden der Brettspielwelt                                 | 8.2: Runden spielen                                | 8.3: Situationen auswürfeln                           |
|----------|----------------------------------------------------------------|----------------------------------------------------|-------------------------------------------------------|
| Vorgehen | alle Runden der Datenbank durchgehen                           | Karten zufällig verteilen, die Netze spielen       | mögliche Situationen zufällig wählen                  |
| Vorteil  | nur echte Situationen, wie sie mit Menschen am Tisch vorkommen | endlos, Situationen wie am Tisch der KI            | endlos, sehr bunte Beispiele                          |
| Risiko   | Situationen nach typischen Fehlern des Schülers fehlen         | vielleicht langsamer                               | viele Beispiele kommen nie vor, auch der Lehrer ist dort unsicher |

In allen drei Fällen benotet der Lehrer jede Möglichkeit, die der Spieler hatte. Bei 8.1 zählt also seine Note, nicht die Wahl des Menschen. Deshalb taugen auch Runden schwächerer Spieler.

- **Die Eingaben in 8.3 müssen zusammenpassen:** Ausgewürfelt wird eine mögliche Spielsituation (Hände, gespielte Karten, Stich), nicht jede Zahl für sich. Sonst läge dieselbe Karte
  bei zwei Spielern.
- **Fairer Vergleich:** gleicher Lehrer, gleicher Schüler, gleiche Rechenzeit. Geprüft wird an Situationen aus echten Runden und am Tisch.
- **Auch eine Mischung ist möglich:** mit 8.1 beginnen, mit 8.2 den Feinschliff machen.

- **Der Schüler wird meist höchstens so gut wie der Lehrer.** Der Gewinn ist die Geschwindigkeit.
- **Heute eilt es nicht:** Das Netz am Tisch braucht rund 10 ms je Zug. Interessant wird es erst, wenn ein größeres Netz klar besser spielt.
- **Menschlich bleiben:** Der Schüler übernimmt auch das Unmenschliche des Lehrers.

### Der Notizzettel

215 neue Eingaben, zusammen also 687. Das Netz hat damit 426.241 Parameter und heißt `nnet-426k-v1`.

| Merkmale je Mitspieler                                                                                        | Anzahl |
|---------------------------------------------------------------------------------------------------------------|--------|
| niedrigste Einzelkarte (1 bis 14), auf die er gepasst hat, getrennt: vom Partner, vom Gegner                  | 28     |
| niedrigstes Paar (2 bis 14), auf das er gepasst hat, ebenso getrennt                                          | 26     |
| niedrigster Drilling, niedrigste Straße, Treppe, niedrigstes Full House, auf die er gepasst hat               | 4      |
| gewünschter Rang (2 bis 14), wenn er ihn nicht haben kann                                                     | 13     |

Dazu kommen einmal für alle zwei Merkmale: ob noch jemand eine Farbbombe haben kann und bis zu welchem Rang.

- **Drilling bis Full House** stehen als 15 − Rang in der Eingabe: je niedriger die Karte, desto mehr verrät das Passen, 0 = nie gepasst.
- **Wunsch:** Notiert wird nur, was sicher ist. Wer am Zug den Wunsch nicht erfüllt, obwohl eine einzelne Karte dieses Rangs gepasst hätte, hat sie nicht.
  Lag eine höhere Karte oder ein Paar, verrät das Passen darüber nichts Sicheres.
- **Nicht dabei:** Passen auf den Drachen und auf Bomben, weil es kaum etwas verrät; welche Werte jemand einzeln oder als Paar gespielt hat, das zeigt
  die Zugliste ohnehin.
- **Im Code:** Beide Spielstände führen die Notizen mit (`_take_notes()` in `engine.py`, `take_notes()` in `game.php`), die Merkmale entstehen in
  `features.py` und `net.php`. Ältere Netze übergehen sie: `nnet-316k-v3-avg` spielt mit gleicher Startzahl genau dieselben Partien wie vorher.

### Die Zugliste

580 neue Eingaben für die letzten 20 Züge, der neueste zuerst. Ohne den Notizzettel hat das Netz 613.121 Parameter und heißt `nnet-613k-v1`.

| Merkmale je Zug                                                                   | Anzahl |
|-----------------------------------------------------------------------------------|--------|
| wer: ich, rechter Gegner, Partner, linker Gegner                                  | 4      |
| was: Bombe, Straße, Full House, Treppe, Drilling, Paar, Einzelkarte; sonst gepasst | 7      |
| ob er den Stich eröffnet, ob der Phönix dabei ist                                 | 2      |
| wie viele Karten                                                                  | 1      |
| wie hoch (1 bis 15)                                                               | 15     |

- **Im Code:** Der Spielstand führt alle Züge der Runde mit (`_log_move()` in `engine.py`, `moves` in `game.php`).
- **Ohne Notizzettel** (`notes=false` in `train.py`): Seine Plätze bleiben in der Eingabe, aber mit dem Gewicht 0. So passt jedes Netz zur selben Eingabe.

### Das Gedächtnis

Eine GRU liest alle Züge der Runde nacheinander, in derselben Form wie die Zugliste. Nach jedem Zug aktualisiert sie 64 Zahlen, die weitere Eingaben
des Netzes sind. Es hat 367.169 Parameter und heißt `gru-367k-v1`; weder Notizzettel noch Zugliste sind dabei.

- **Selbst geschrieben** (`lib/memory.py`): Mit der GRU von PyTorch dauerte ein Lernschritt sechsmal so lange, und spielen kann man damit im Maschinencode
  gar nicht. Ergebnis und Ableitungen sind dieselben.
- **Nur einmal lesen:** Beim Spielen merkt sich jeder Thread, wie weit er die Runde schon gelesen hat (`own_nets()`). Beim Lernen kommen bis zu acht
  Spielsituationen desselben Spielers aus derselben Runde zusammen dran. So spielt und lernt es fast so schnell wie ein Netz ohne Gedächtnis.
- **Menschenkenner** ist `human-426k-v1`, ein eigener lohnt sich erst, wenn das Gedächtnis etwas bringt.
- **Am Tisch** fehlt es noch: `net.php` kann das Gedächtnis nicht rechnen, `export.py` lehnt solche Netze ab.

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
| Bewertungsnetz (Value) | schätzt, wie gut eine Spielsituation ist                                                          |
| Zug-Netz (Policy)      | schlägt direkt einen Zug vor                                                            |
| Vortraining            | Lernen aus vorhandenen Partien, hier von Menschen (überwachtes Lernen)                  |
| Selbstspiel            | Lernen aus Partien gegen sich selbst (verstärkendes Lernen)                             |
| Lernrate               | wie stark ein Lernschritt die Gewichte ändert                                           |
| Kreuzentropie          | Fehlermaß für eine Auswahl: hoch, wenn das Richtige für unwahrscheinlich gehalten wurde |
| Standardfehler         | wie weit ein Messwert durch Zufall typischerweise danebenliegt                          |
| MCTS                   | Suche, die vielversprechende Züge öfter durchspielt als andere                          |
| Transformer            | Netzart für Folgen, etwa den ganzen Verlauf einer Runde                                 |
