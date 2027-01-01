# Wie die KI lernt

Die eingesetzten Verfahren des maschinellen Lernens (ML), erklärt für Entwickler ohne ML-Vorkenntnisse.

**Kurz gesagt:** Die KI ist eine Funktion mit rund 290 000 einstellbaren Zahlen. Sie bekommt eine Spielsituation und gibt eine Note
zurück. Gespielt wird die Möglichkeit mit der besten Note. „Lernen“ heißt: Die Zahlen werden millionenfach ein kleines Stück so
verändert, dass die Noten besser stimmen. Woher die KI weiß, was besser ist? Erst von guten Menschen, dann aus Runden gegen sich selbst.

- [1. Das Netz](#1-das-netz): was es berechnet und wie daraus ein Spielzug wird
- [2. Wie ein Netz lernt](#2-wie-ein-netz-lernt): Fehler messen, Zahlen anpassen
- [3. Lernen von Menschen](#3-lernen-von-menschen): das Vortraining
- [4. Lernen im Selbstspiel](#4-lernen-im-selbstspiel): besser werden ohne Lehrer
- [5. Menschen und Selbstspiel zusammen](#5-menschen-und-selbstspiel-zusammen): damit nichts verlernt wird
- [6. Messen](#6-messen): Fortschritt oder Zufall?
- [7. Vergleich mit AlphaZero](#7-vergleich-mit-alphazero)
- [8. Spickzettel](#8-spickzettel): Verfahren, Fachbegriff, Stelle im Code

Dieses Dokument erklärt das Prinzip. Wie das heutige Netz aufgebaut ist und womit es trainiert wird, steht
auf einer Seite im [Überblick von NNet.md](NNet.md#überblick). Genauen Aufbau, Messwerte und alle Entscheidungen mit Begründung enthält [NNet.md](NNet.md).

## 1. Das Netz

### Eine Funktion, die Noten gibt

Das Netz beantwortet nur eine Frage: „Wie gut steht mein Team da, wenn ich das tue?“ Alles andere ist gewöhnlicher Code:

```
beste = null
für jede erlaubte Möglichkeit:                       // liefern die Spielregeln
    zahlen = alsZahlen(Spielsituation danach)        // nur, was der Spieler wissen darf
    note   = netz(zahlen)
    wenn note > note der besten: beste = Möglichkeit
spiele beste
```

So entscheidet dasselbe Netz über Züge, Ansagen, Schupfen, Wunsch, Drache und Bomben. Ungültige Züge kann es nicht machen, weil es nur
erlaubte zu sehen bekommt. Tipps wie „Gib dem Partner ein Ass“ stehen nirgends im Code; was gut ist, steckt allein in den gelernten
Zahlen. Ein Netz, das Spielsituationen benotet, heißt **Bewertungsnetz** (Value-Netz).

**Die Einheit der Note** entspricht ungefähr 100 Punkten Vorsprung am Rundenende: +0,5 heißt „rund 50 Punkte für uns“.

### Spielsituationen als Zahlen

Ein Netz kann nur rechnen. Jede Spielsituation wird deshalb in 421 Zahlen übersetzt, die **Merkmale** (Features). Die meisten sind 0
oder 1, zum Beispiel: „Ich habe mindestens eine 7“, „Ich habe mindestens zwei 7er“, „Mein Partner hat Tichu angesagt“.

**Warum nicht einfach „Stichart = 3“?** Das Netz würde die 3 als „mehr als 2“ verstehen, obwohl eine Stichart keine Größe ist. Deshalb
bekommt jede Art ihr eigenes Feld, und genau eines davon ist 1 (**One-Hot**).

Was nicht in diesen Zahlen steht, kann das Netz nicht berücksichtigen. Die ersten Netze übersahen zum Beispiel ihre eigenen Farbbomben,
weil Kartenfarben fehlten.

### Was darin gerechnet wird

Der kleinste Baustein ist ein **Knoten**. Er zählt gewichtete Eingaben zusammen und lässt negative Ergebnisse als 0 weitergehen:

```
knoten = max(0, a·w1 + b·w2 + c·w3 + … + schwelle)
```

- `a, b, c …` sind die Eingaben, `w1, w2 …` und `schwelle` die gelernten Zahlen (**Gewichte**, **Parameter**).
- `max(0, …)` heißt **ReLU**. Ohne diesen Knick ergäben alle Schichten zusammen nur eine einzige gewichtete Summe. Erst damit sind Aussagen
  möglich wie „Der Phönix ist wertvoll, *außer wenn* …“.

Viele Knoten nebeneinander bilden eine Schicht, jede Schicht rechnet mit den Ergebnissen der vorigen weiter:

```
421 Merkmale  →  512 Knoten  →  128 Knoten  →  64 Knoten  →  1 Note
```

Das sind 290 049 Gewichte. Diese einfache Bauart, in der jeder Knoten mit allen der nächsten Schicht verbunden ist, heißt **MLP**
(Multilayer Perceptron). Was ein einzelner Knoten bedeutet, legt niemand fest. Man kann es den Zahlen auch nicht ansehen, und deshalb
muss man das Verhalten der KI messen, statt es im Code nachzulesen.

Zum Spielen braucht man nur Multiplikation, Addition und `max`. Das erledigt eine PHP-Datei (`net.php`) mit einer Tabelle der
Gewichte (`netweights.php`), ganz ohne ML-Bibliothek. Aufwendig ist nur, gute Gewichte zu finden.

## 2. Wie ein Netz lernt

Am Anfang sind die Gewichte Zufallszahlen, die Noten also Unsinn. Dann wiederholt sich immer derselbe **Lernschritt**:

1. Das Netz benotet Beispiele, deren richtige Antwort bekannt ist.
2. Ein **Fehlermaß** (Loss) fasst in einer Zahl zusammen, wie weit es danebenliegt.
3. Für jedes Gewicht wird berechnet: Wird der Fehler kleiner, wenn ich es etwas erhöhe oder etwas senke?
4. Jedes Gewicht rückt ein kleines Stück in die bessere Richtung.

Das ist der **Gradientenabstieg**: im Nebel bergab gehen, indem man immer nur die Neigung unter den Füßen prüft.

### Ein Beispiel zum Nachrechnen

Ein „Netz“ mit einem einzigen Gewicht: `note = w · x`. Es ist `w = 0,5`, die Eingabe `x = 2` und die richtige Antwort `3`.

| Schritt                                   | Rechnung                  | Ergebnis |
|-------------------------------------------|---------------------------|----------|
| Note                                      | 0,5 · 2                   | 1        |
| Fehler, quadriert                         | (1 − 3)²                  | 4        |
| Steigung: wie der Fehler auf `w` reagiert | 2 · (1 − 3) · 2           | −8       |
| neues Gewicht: ein Zehntel davon entgegen | 0,5 − 0,1 · (−8)          | 1,3      |
| neue Note und neuer Fehler                | 1,3 · 2 = 2,6; (2,6 − 3)² | 0,16     |

Bei 290 000 Gewichten läuft es genauso. Die Steigungen für alle Gewichte berechnet PyTorch in einem Rutsch, von der Note rückwärts durch
die Schichten (**Backpropagation**).

### Die wichtigsten Stellschrauben

| Begriff                 | Bedeutung                                                                                                                                 |
|-------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| **Lernrate**            | Größe der Schritte, im Beispiel 0,1. Zu groß: Das Netz springt am Ziel vorbei. Zu klein: Es dauert ewig. Sie sinkt im Lauf des Trainings. |
| **Batch**               | Ein Schritt lernt aus vielen Beispielen zugleich, hier 2048. Ihr Mittelwert schwankt weniger als ein einzelnes Beispiel.                  |
| **Adam**                | verbreitete Variante des Gradientenabstiegs, die die Schrittgröße für jedes Gewicht einzeln anpasst                                       |
| **Gradient Clipping**   | begrenzt einen Schritt, falls ein ungewöhnliches Beispiel zu stark zieht                                                                  |
| **Gemittelte Gewichte** | Gespielt wird nicht mit dem letzten Stand, sondern mit einem gleitenden Mittel der letzten Schritte. Das glättet Schwankungen.            |

### Auswendig lernen gilt nicht

Ein Netz kann seine Beispiele auswendig lernen und bei neuen versagen (**Overfitting**), wie jemand, der nur die Lösungen alter Prüfungen
kennt. Geprüft wird deshalb immer mit Runden, aus denen es nicht gelernt hat:

- Von den menschlichen Runden bleiben die letzten 1500 beim Lernen außen vor.
- Im Selbstspiel benotet das Netz die frisch gespielten Runden, *bevor* es aus ihnen lernt.

## 3. Lernen von Menschen

Zuerst lernt das Netz aus gut einer Million Runden der Brettspielwelt, und zwar nur von erfahrenen Spielern, die öfter gewinnen als
verlieren ([Brettspielwelt.md](Brettspielwelt.md)). Die richtigen Antworten stehen in den Daten, das heißt **überwachtes Lernen**. Das
Netz lernt zweierlei zugleich.

**Das Ergebnis vorhersagen.** Beispiel: Nach diesem Zug endete die Runde mit +120 Punkten für das Team, die richtige Note wäre also 1,2.
Fehlermaß ist der **mittlere quadratische Fehler**, wie im Rechenbeispiel oben.

**Die Wahl des Menschen erkennen.** Hier gibt es keine richtige Note, sondern nur die Aussage: „Diese Möglichkeit wurde gewählt, die
anderen nicht.“ Dafür macht man aus den Noten Wahrscheinlichkeiten (**Softmax**). Je größer der Abstand der Noten, desto deutlicher der
Favorit:

| Möglichkeit | Note | Wahrscheinlichkeit | Fehler, falls der Mensch genau das gewählt hat |
|-------------|------|--------------------|------------------------------------------------|
| Ass         | 0,50 | 72 %               | 0,33                                           |
| König       | 0,40 | 27 %               | 1,33                                           |
| Passen      | 0,10 | 1 %                | 4,33                                           |

Dieses Fehlermaß heißt **Kreuzentropie**: klein, wenn das Netz die Wahl erwartet hat, groß, wenn sie es überrascht. Der Lernschritt hebt
die Note der gewählten Möglichkeit und senkt die der anderen.

**Was das bringt:** Das Netz beginnt mit vernünftigem Spiel statt mit Zufall. **Die Grenze:** Wer nur nachahmt, wird kaum besser als
seine Vorbilder und übernimmt auch ihre Schwächen.

**Vorsicht, Lücken in den Beispielen:** Anfangs kamen nur Bomben vor, die jemand *geworfen* hatte, nie solche, die jemand behielt. Das
Netz lernte daraus, fast jede Bombe sofort zu werfen. Es lernt, was die Daten zeigen, nicht, was gemeint war.

## 4. Lernen im Selbstspiel

Danach spielt das Netz gegen sich selbst. Niemand sagt ihm mehr, welcher Zug richtig war, es sieht nur, wie die Runde ausging. Das heißt
**verstärkendes Lernen** (Reinforcement Learning). Der Kreislauf:

```
  8000 Runden spielen  →  aus den letzten 48 000 Runden lernen  →  ab und zu messen
          ↑                                                             │
          └──────────────── mit dem verbesserten Netz ──────────────────┘
```

**Warum funktioniert das ohne Lehrer?** Angenommen, das Netz überschätzt es, früh den Drachen zu spielen. Dann tut es das oft und verliert
dabei öfter als gedacht. Die Note sinkt, bald gewinnt ein anderer Zug den Vergleich. Fehler korrigieren sich also selbst, sofern sie oft
genug vorkommen und spürbar kosten.

### Neues ausprobieren

Wer immer nur den vermeintlich besten Zug spielt, erfährt nie, ob ein anderer besser wäre. Deshalb trifft das Netz im Training 2 % der
Entscheidungen zufällig (**Epsilon-Greedy**). Mehr schadet: Mit 5 % wurde es schwächer. Am Tisch gibt es diesen Zufall nicht.

### Verschiedene Gegner

Wer nur gegen sich selbst spielt, kann sich auf die eigene Spielweise versteifen. 60 % der Runden spielt das Netz gegen seinen aktuellen
Stand, 25 % gegen ältere Stände und 15 % gegen die KI mit festen Regeln (heuristik-v1).

### Glück und Können trennen

Das größte Problem ist das Kartenglück. Ein schlechter Zug kann mit +200 enden, ein guter mit −200. Auch das trainierte Netz kann nur
rund 37 % der Schwankung im Ergebnis vorhersagen ([was das heißt](#beispiel-eine-runde-durchgerechnet)). Der Rest ist aus seiner Sicht Zufall,
vor allem verdeckte Karten und späteres Spiel.

**Abhilfe 1: viele Runden.** Über Millionen Runden mittelt sich das Glück heraus.

**Abhilfe 2: TD-Lernen** (Temporal Difference). Statt nur auf den Ausgang zu schauen, fragt man auch: „Wie gut stand ich bei meiner nächsten
Entscheidung da?“ Diese Note enthält weniger Zufall, weil bis dahin weniger passiert ist. Das Lernziel ist halb die Note der nächsten
eigenen Entscheidung, halb deren Lernziel. Gerechnet wird von hinten nach vorn, hier für einen Spieler mit drei Entscheidungen und einer
Runde, die mit +120 endet:

| Entscheidung | Note des Netzes | Rechnung               | Lernziel |
|--------------|-----------------|------------------------|----------|
| 3. (letzte)  | 0,9             | Ergebnis der Runde     | 1,20     |
| 2.           | 0,6             | 0,5 · 1,20 + 0,5 · 0,9 | 1,05     |
| 1.           | 0,4             | 0,5 · 1,05 + 0,5 · 0,6 | 0,83     |

Ohne TD-Lernen stünde überall 1,20. Mit ihm bekommt die erste Entscheidung nicht mehr allein das Verdienst für alles, was danach noch
gut lief. Das war der erste klare Gewinn, nachdem mehr Rechenzeit allein nichts mehr brachte.

**Der Preis:** Das Netz lernt teilweise aus eigenen Schätzungen, und die können falsch sein. Deshalb zählt das echte Ergebnis immer mit.

### Partien gewinnen, nicht Punkte sammeln

Eine Partie geht bis 1000. Bei 950 : 300 genügen wenige Punkte, bei 300 : 950 muss man etwas wagen. Gelernt wird deshalb, wie sehr eine
Runde die **Chance auf den Partiegewinn** verändert. Diese Chance steht für jeden Spielstand in einer Tabelle, berechnet aus vielen
gespielten Runden (`win_chances.py`). Sie wird so umgerechnet, dass die Noten weiter etwa in der Einheit „100 Punkte“ liegen.

Das Netz direkt aus „Partie gewonnen oder verloren“ lernen zu lassen, wäre viel mühsamer: Eine Partie hat viele Runden, der Beitrag einer
einzelnen Entscheidung ginge darin unter.

### Beispiel: eine Runde durchgerechnet

Es steht 600 : 900. Das eigene Team gewinnt die Runde mit 75 : 25, danach steht es 675 : 925.

**1. Gewinnchance nachschlagen.** Beide Werte stehen in der Tabelle:

| Zeitpunkt      | Stand     | Chance auf den Partiegewinn |
|----------------|-----------|-----------------------------|
| vor der Runde  | 600 : 900 | 20,6 %                      |
| nach der Runde | 675 : 925 | 21,6 %                      |
| **Änderung**   |           | **+1,0 Prozentpunkte**      |

Die 50 Punkte Vorsprung bringen hier fast nichts, weil auch der Gegner dem Ziel näher gekommen ist. Bei 0 : 0 hätte dieselbe Runde 2,9
Prozentpunkte gebracht, bei 900 : 900 sogar 7,3.

**Formel oder Erfahrung?** Beides. Aus Erfahrung stammt, wie oft welches Rundenergebnis vorkommt, gezählt in vielen Runden Selbstspiel. Der Rest
ist gerechnet: Ab 1000 Punkten steht der Sieger fest. Von dort geht es rückwärts, denn die Chance bei einem Stand ist der Durchschnitt der Chancen
bei allen Ständen, die nach der nächsten Runde möglich sind. Angenommen wird, dass beide Teams gleich gut spielen.

**2. Umrechnen.** Früh in der Partie bewegt sich die Chance je Runde nur wenig, spät viel. Damit alle Runden ähnlich viel zählen, teilt man durch
einen Wert, der sich aus der üblichen Schwankung bei diesem Stand ergibt. Bei 600 : 900 sind das 10,54 Prozentpunkte:

> 0,98 ÷ 10,54 ≈ **0,09** (genauer gerechnet als oben). Das ist das Ergebnis der Runde, wie es das Netz lernt.

**3. Mit der Note des Netzes vergleichen.** Angenommen, es hat die Spielsituation während der Runde mit 0,05 benotet. Zum Vergleich dient jemand,
der die Karten nicht ansieht und immer den Durchschnitt tippt. Der ist 0, denn im Mittel ändert eine Runde zwischen gleich guten Teams nichts.

|                   | Tipp | Ergebnis | daneben | quadriert |
|-------------------|------|----------|---------|-----------|
| Durchschnittstipp | 0    | 0,09     | 0,09    | 0,0081    |
| Netz              | 0,05 | 0,09     | 0,04    | 0,0016    |

**4. Wie viel besser ist das Netz?** Sein Fehler ist um 0,0081 − 0,0016 = 0,0065 kleiner. Das sind 0,0065 ÷ 0,0081 ≈ **80 %**.

**Von einer Runde zu vielen:** Eine einzelne Runde sagt noch nichts, hier kann das Netz auch Glück gehabt haben. Gemessen wird an vielen Tausend
Runden. Dabei zählt man erst alle quadrierten Fehler zusammen und teilt dann, die Prozente der einzelnen Runden mittelt man nicht. So kommen die
37 % zustande: Der Fehler des Netzes ist insgesamt 37 % kleiner als der des Durchschnittstipps. Es heißt **nicht**, dass das Netz in 37 % der Fälle
richtig liegt. In der Statistik heißt dieses Maß Bestimmtheitsmaß (R²).

## 5. Menschen und Selbstspiel zusammen

### Das Problem: Verlernen

Nach dem Vortraining konnte das Netz einiges, was es nach dem Selbstspiel nicht mehr konnte. Zum Beispiel verschenkte es den Drachen-Stich
viel öfter an den Gegner, der Tichu angesagt hatte. Solche Spielsituationen sind selten und kosten im Mittel wenig, der Unterschied geht im
Kartenglück unter. Weil sich alles Wissen dieselben Gewichte teilt, überschreibt das häufig Geübte das selten Geübte
(**Catastrophic Forgetting**).

### Die Lösung: Der Lehrer bleibt dabei

Jeder Lernschritt besteht nun aus zwei Teilen, deren Fehler zusammengezählt werden:

```
fehler = fehler im Selbstspiel  +  0,1 · fehler beim Nachahmen guter Menschen
```

Die 0,1 bestimmt, wie viel die Menschen zählen. Ausprobiert wurden drei Werte:

| Gewicht der Menschen | Gewonnene Partien gegen die Referenz | Wählt wie ein guter Mensch |
|----------------------|--------------------------------------|----------------------------|
| 0                    | 64,6 %                               | 61,7 %                     |
| 0,03                 | 66,7 %                               | 71,3 %                     |
| **0,1**              | **69,2 %**                           | 73,3 %                     |
| 0,3                  | 65,8 %                               | 74,8 %                     |

Mit etwas menschlichem Vorbild spielt das Netz also nicht nur menschlicher, sondern auch stärker.

**Seltenes öfter üben:** Die Hälfte der menschlichen Beispiele stammt gezielt aus Spielsituationen, in denen das Netz auffällig oft anders
handelt als Menschen (**Oversampling**). Sonst kämen sie zu selten vor, um etwas zu bewirken.

### Einigkeit: Wann ist das Vorbild wichtig?

In manchen Spielsituationen tun fast alle guten Spieler dasselbe, in anderen ist es Geschmackssache. Nachahmen lohnt sich vor allem im ersten
Fall. Nur sieht man jede Spielsituation in den Daten praktisch ein einziges Mal, man kann also nicht nachzählen, wie viele Menschen sich
gleich entschieden haben.

Deshalb gibt es ein zweites Netz. Es lernt ausschließlich, was Menschen wählen, und verallgemeinert dabei aus ähnlichen Spielsituationen. Ob
eine Wahl gut ist, weiß es nicht. Die Einigkeit liest man an seinen Wahrscheinlichkeiten ab:

**Einigkeit = Anteil der beliebtesten Wahl − Anteil aller anderen**, mindestens aber 0. Sie ist zugleich das Gewicht des Beispiels:

| Höchste Wahrscheinlichkeit | Bedeutung            | Gewicht des Beispiels |
|----------------------------|----------------------|-----------------------|
| 100 %                      | alle sind sich einig | 1                     |
| 72 %                       | klarer Favorit       | 0,44                  |
| 50 % oder weniger          | uneinig              | 0                     |

Gleichwertige Möglichkeiten, etwa zwei Karten desselben Rangs, zählen dabei zusammen. Wo Menschen uneins sind, entscheidet allein das
Selbstspiel. Dieses zweite Netz, der **Menschenkenner**, hilft nur beim Training und spielt nie am Tisch. Im Vergleich brachte
das beim Lernen wenig: Die Netze gewinnen gleich oft (NNet.md, Protokoll 18). Nützlich ist es trotzdem, um Spielsituationen zu finden, in
denen die KI anders handelt als fast alle Menschen.

### Üben an eigenen Abweichungen

Die Vorbilder aus Kapitel 3 stammen aus menschlichen Runden. Im Selbstspiel gerät das Netz aber auch in Spielsituationen, die dort selten
vorkommen. Deshalb sucht es sich Übungsaufgaben selbst:

1. Das Netz spielt gegen sich selbst.
2. Das zweite Netz schätzt bei jeder Entscheidung, was Menschen tun würden.
3. Würden mindestens 90 % dasselbe wählen und wählt das Netz etwas anderes, wird die Entscheidung zur Übungsaufgabe.
4. Beim Lernen steigt die Note für die Wahl der Menschen, die eigene sinkt.

Es bleibt ein Stupser, keine Vorschrift: Die Aufgaben zählen nur mit kleinem Gewicht, das Selbstspiel lernt weiter mit. Fachleute kennen
eine ähnliche Idee als *DAgger* (Dataset Aggregation).

## 6. Messen

Dass der Fehler beim Lernen sinkt, beweist noch nicht, dass die KI besser spielt. Gemessen wird getrennt davon und auf zwei Arten.

**Spielstärke:** Das neue Netz spielt Tausende Partien gegen ein festes älteres Netz, die Referenz.

- **Gleiche Karten für beide:** Jede Kartenverteilung wird zweimal gespielt, mit vertauschten Teams. So hebt sich viel Glück auf.
- **Genauigkeit:** „69,2 ± 0,4 %“ nennt den **Standardfehler**. Der wahre Wert liegt mit etwa 95 % Sicherheit höchstens doppelt so weit
  entfernt, hier zwischen 68,4 und 70,0 %. Zwei Netze mit 53,0 ± 0,5 und 53,1 ± 0,5 % sind also nicht unterscheidbar.
- **Kontrolllauf:** Zu jeder Änderung läuft dasselbe Training ohne sie mit. Sonst wüsste man nicht, ob die Änderung geholfen hat oder nur
  die zusätzliche Übung. Das entspricht einem A/B-Test.

**Spielverhalten:** Wie oft wählt das Netz wie ein guter Mensch, und wie oft tut es etwas Unübliches, etwa eine Bombe auf den eigenen
Partner werfen? Abweichen ist nicht automatisch falsch. Deshalb wird dieselbe Runde ab dieser Stelle mit beiden Möglichkeiten zu Ende
gespielt, das zeigt, welche im Mittel mehr bringt.

Beides ist nötig: Eine KI kann viel gewinnen und trotzdem ein Partner sein, den man nicht versteht.

## 7. Vergleich mit AlphaZero

AlphaZero von DeepMind lernte Schach und Go im Selbstspiel und ist das bekannteste Vorbild für solche KIs. Eine kurze Anleitung steht unter
[Literatur](Literatur.md#surag-nair-2017).

|                       | AlphaZero                                               | Unsere KI                                                    |
|-----------------------|---------------------------------------------------------|--------------------------------------------------------------|
| Selbstspiel           | ja                                                      | ja                                                           |
| Menschliche Partien   | keine                                                   | zu Beginn und als Lehrer während des Selbstspiels            |
| Was das Netz ausgibt  | eine Bewertung (Value) und Vorschläge für Züge (Policy) | nur eine Bewertung, mit der jede Möglichkeit verglichen wird |
| Vorausrechnen         | Suche über viele Zugfolgen (MCTS)                       | keines, das Netz entscheidet sofort                          |
| Verdeckte Information | keine, beide sehen das ganze Brett                      | drei verdeckte Hände                                         |
| Rechenaufwand         | Tausende Spezialprozessoren                             | ein Notebook ohne Grafikkarte                                |

Eine Suche könnte die KI noch stärker machen, ist bei verdeckten Karten aber deutlich aufwendiger (NNet.md, „Spätere Ideen“).
Der Einstieg ist für [Generation 7](NNet.md#idee-das-endspiel-durchrechnen) vorgemerkt, zunächst nur für das Endspiel.

**Kein Sprachmodell:** Mit ChatGPT und Ähnlichem hat das Netz nur das Grundprinzip aus Kapitel 2 gemeinsam. Es kennt keine Sprache, ist um
viele Größenordnungen kleiner und kann seine Züge nicht begründen.

## 8. Spickzettel

Alle Pfade unter `ai/training/`, wenn nichts anderes dabeisteht.

| Verfahren                       | Fachbegriff                      | Wozu                                      | Im Code                                            |
|---------------------------------|----------------------------------|-------------------------------------------|----------------------------------------------------|
| Spielsituation in Zahlen fassen | Feature Encoding, One-Hot        | damit das Netz rechnen kann               | `lib/features.py`                                  |
| Spielsituationen benoten        | Value-Netz, MLP, ReLU            | jede Möglichkeit vergleichbar machen      | `lib/net.py`, `public/api/lib/net.php`             |
| Gewichte anpassen               | Gradientenabstieg, Adam          | den Fehler verkleinern                    | `update()` in `train.py`                           |
| Gewichte mitteln                | Exponential Moving Average       | Schwankungen glätten                      | `update()`, `SMOOTHING` in `train.py`              |
| Aus Partien von Menschen lernen | überwachtes Lernen, Vortraining  | vernünftiger Anfang                       | `pretrain.py`, `lib/human.py`                      |
| Wahl nachahmen                  | Softmax, Kreuzentropie           | gewählte Möglichkeit höher bewerten       | `imitation()` in `lib/human.py`                    |
| Gegen sich selbst spielen       | verstärkendes Lernen             | besser werden als die Vorbilder           | `train.py`, `play_many()` in `lib/play.py`         |
| Aus mehreren Durchläufen lernen | Replay Buffer                    | Runden mehrfach nutzen, ruhiger lernen    | `window` in `train.py`                             |
| Zufällige Züge                  | Epsilon-Greedy                   | Neues entdecken                           | `epsilon` in `train.py`                            |
| Eigene spätere Noten mitnutzen  | TD-Lernen, TD(λ)                 | weniger Zufall im Lernziel                | `trace` in `train.py`, `play_many()`               |
| Auf Partiegewinn lernen         | Reward Shaping                   | den Spielstand berücksichtigen            | `goal` in `train.py`, `win_chances.py`             |
| Menschen bleiben Lehrer         | Hilfs-Fehlermaß (Auxiliary Loss) | nichts verlernen, verständlich spielen    | `humans` in `train.py`                             |
| Seltenes öfter üben             | Oversampling                     | seltene Spielsituationen überhaupt lernen | `cases` in `train.py`                              |
| Nach Einigkeit gewichten        | Sample Weighting                 | nur eindeutige Vorbilder zählen lassen    | `judge` in `train.py`, `unity()` in `lib/human.py` |
| Üben an eigenen Abweichungen    | ähnlich DAgger                   | gezielt üben, wo das Netz falsch abbiegt  | `corrections` in `train.py`, `lib/deviations.py`   |
| Mit fertigem Netz beginnen      | Warm Start, Fine-Tuning          | nicht jedes Mal von vorn anfangen         | `start` in `train.py`                              |
