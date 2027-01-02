# Literatur

Was andere über Tichu und verwandte Kartenspiele untersucht haben, jeweils kurz zusammengefasst, und was wir davon mitnehmen.

- [David Pfander, 2013](#david-pfander-2013): Studienarbeit, KI mit festen Bewertungsregeln
- [Peter Müller, 2020](#peter-müller-2020): Semesterarbeit, neuronales Netz, das von Menschen und im Selbstspiel lernt
- [Pfander und Müller im Vergleich mit unserer KI](#pfander-und-müller-im-vergleich-mit-unserer-ki)
- [Nicolas Wyss, 2024](#nicolas-wyss-2024): Bachelorarbeit, zwei Lernverfahren im Vergleich
- [Koen Castelein, 2017](#koen-castelein-2017): Bachelorarbeit, Vorausrechnen mit geratenen Karten
- [Schupfen der Topspieler, 2024](#schupfen-der-topspieler-2024): Auswertung der Brettspielwelt
- [Johannes Obenaus, 2017](#johannes-obenaus-2017): Bachelorarbeit zu Doppelkopf, Netz mit Gedächtnis und Vorausrechnen
- [Silvan Sievers, 2012](#silvan-sievers-2012): Arbeit zu Doppelkopf, Vorausrechnen mit zufällig verteilten Karten
- [Surag Nair, 2017](#surag-nair-2017): Anleitung zu AlphaZero, Lernen aus dem Vorausrechnen
- [Andere Projekte mit Partien der Brettspielwelt](#andere-projekte-mit-partien-der-brettspielwelt)
- [Was die Arbeiten für Generation 7 bedeuten](#was-die-arbeiten-für-generation-7-bedeuten)

## David Pfander, 2013

„Eine künstliche Intelligenz für das Kartenspiel Tichu“, Studienarbeit Nr. 2398, Universität Stuttgart, 76 Seiten,
[PDF](Literatur/Pfander_2013.pdf), [Nachweis bei CORE](https://core.ac.uk/download/147542172.pdf). Nach eigener Angabe die erste Arbeit über Tichu.

### Zusammenfassung

- **Idee:** Vorausrechnen wie beim Schach scheitert daran, dass man die Karten der anderen nicht kennt. Die KI bewertet deshalb nur ihren nächsten Zug,
  den aber gründlich.
- **Plan für die ganze Hand:** Sie zerlegt ihre Handkarten auf alle Arten in Kombinationen und bewertet jede Zerlegung zusammen mit dem nächsten Zug.
- **Bewertung:** Mehrere Eigenschaften werden gewichtet addiert. Am wichtigsten sind, wie wenige Kombinationen noch auf der Hand sind und wie sicher
  man mit ihnen das Anspiel bekommt (dort „Initiative“ genannt). Punkte im Stich zählen wenig.
- **Gewichte:** Ein Programm hat sie durch Ausprobieren gefunden, mit 40 Spielen je Versuch. Ein neuronales Netz gibt es nicht.
- **Passen:** Wer auf eine Kombination gepasst hat, passt vermutlich auch auf eine gleich hohe oder höhere derselben Art.

**Ergebnis:** Gemessen wurde nur mit einem Fragebogen an 12 Personen, das ist nach Pfanders eigenen Worten nicht repräsentativ. 8 von 12 fanden die KI stark oder sehr
stark, 8 von 11 mindestens so stark wie Menschen. 10 von 12 sahen nie oder nur gelegentlich unsinnige Züge. Erfahrene Spieler dürften
laut Pfander deutlich stärker sein.

**Schwächen laut Pfander:** Die KI wird schwächer, je weniger Karten im Spiel sind. Bomben, Asse und den Drachen spielt sie zu früh.

### Was wir davon mitnehmen

| Idee                                                  | Bei uns                                                                                                      |
|-------------------------------------------------------|--------------------------------------------------------------------------------------------------------------|
| Aus dem Passen auf die Karten schließen               | bestätigt den [Notizzettel](NNet.md#der-notizzettel); bei uns ist es keine Regel, das Netz lernt es selbst    |
| Am Ende der Runde vorausrechnen                       | vorgemerkt für [Generation 7](NNet.md#idee-das-endspiel-durchrechnen)                                         |
| Zahl der nötigen Züge und Anspiele als Eingabe        | nicht übernommen, der Notizzettel sollte nicht weiter wachsen                                                |
| Fragebogen für die Mitspieler                         | nicht übernommen; menschliches Spiel messen wir an Partien der Brettspielwelt                                 |
| Eigene Bewertung je Rolle (z. B. Partner unterstützen) | nicht übernommen; das Netz sieht die Ansagen und richtet sein Spiel selbst danach                            |

## Peter Müller, 2020

„Tichu Bot“, Semesterarbeit (englisch), ETH Zürich, Distributed Computing Group, 29 Seiten, [PDF](Literatur/Mueller_2020.pdf).

### Zusammenfassung

- **Idee:** Ein neuronales Netz lernt zuerst aus Partien der Brettspielwelt und übt danach im Selbstspiel (Verfahren PPO), rund 800.000 Runden in fünf Tagen.
- **Vereinfacht:** ohne Farbbomben und ohne Bomben außer der Reihe. Gelernt wird auf Punkte je Runde, nicht auf gewonnene Partien.
- **Eingaben:** 85, darunter ein kleiner Notizzettel: gespielte Karten und worauf die Gegner gepasst haben.
- **Gegner beim Üben:** in 80 % der Partien der aktuelle Stand, in 20 % ein zufälliger älterer. Das soll verhindern, dass das Netz verlernt, gegen andere
  Spielweisen zu bestehen.

**Ergebnisse** (Punkte je Runde Vorsprung, 10.000 Runden, beide Teams bekommen dieselben Karten):

| Vergleich                                                     | Vorsprung |
|---------------------------------------------------------------|-----------|
| Nur Menschen nachgeahmt gegen Selbstspiel ohne Vorbilder      | +112      |
| Menschen und Selbstspiel gegen nur Menschen nachgeahmt        | +4        |
| Eigenes kleines Netz für Tichu-Ansagen gegen dasselbe ohne    | +12       |
| Endspiel durchgerechnet gegen dasselbe Netz ohne              | +37       |
| Gegen zwei Menschen, nur 43 Runden                            | +21       |

- **Tichu:** Im Selbstspiel hörte das Netz ganz auf, Tichu anzusagen. Deshalb das eigene Netz für die Ansagen.
- **Endspiel:** Gibt es weniger als 1.000 mögliche Verteilungen der fremden Karten, prüft das Programm, welche zu den bisherigen Zügen passen, und rechnet damit
  voraus. Es braucht bis zu 10 Sekunden je Zug und kannte die Spielweise der Gegner genau. Gegen Menschen erwartet Müller weniger.
- **Urteil des Autors:** ordentliches menschliches Niveau, mit gelegentlichen offensichtlichen Fehlern.

### Was wir davon mitnehmen

| Idee                                     | Bei uns                                                                                                             |
|------------------------------------------|---------------------------------------------------------------------------------------------------------------------|
| Endspiel durchrechnen                    | vorgemerkt für [Generation 7](NNet.md#idee-das-endspiel-durchrechnen), mit dem Menschenkenner als Modell der Spielweise |
| Aus dem Verlauf auf die Karten schließen | darum geht es in [Generation 5](NNet.md#generation-5)                                                               |
| Menschen als Startpunkt                  | haben wir; bei uns bleiben sie auch im Selbstspiel Lehrer                                                           |
| Messen mit gleichen Karten für beide Teams | haben wir                                                                                                         |
| Üben gegen ältere eigene Stände          | offen, ein kleiner Versuch wäre billig                                                                              |
| Eigenes Netz für Tichu-Ansagen           | nicht nötig, unser Netz lernt die Ansagen mit                                                                       |

## Pfander und Müller im Vergleich mit unserer KI

|                        | Pfander                         | Müller                       | Unsere KI                                       |
|------------------------|---------------------------------|------------------------------|-------------------------------------------------|
| Entscheidet mit        | festen Bewertungsregeln         | neuronalem Netz              | neuronalem Netz                                 |
| Lernt von Menschen     | nein                            | nur am Anfang                | während des ganzen Trainings                    |
| Bomben                 | alle, aber nicht außer der Reihe | ohne Farbbomben, nicht außer der Reihe | alle, auch außer der Reihe          |
| Ziel                   | Niveau von Menschen, schnell    | Punkte je Runde              | gewonnene Partien und menschliches Spiel        |
| Verlauf der Runde      | worauf jemand gepasst hat       | kleiner Notizzettel          | Notizzettel, Zugliste und Gedächtnis im Vergleich |

Die Spielstärke lässt sich nicht direkt vergleichen, weil Regeln, Gegner und Messverfahren verschieden sind.

**Beide sehen dieselbe Lücke:** Gegen Ende der Runde müsste die KI aus den wenigen übrigen Karten genauer schließen. Das ist der Grund für Generation 7.

## Nicolas Wyss, 2024

„Reinforcement Learning for Tichu“, Bachelorarbeit (englisch), Universität Bern, 43 Seiten, [PDF](Literatur/Wyss_2024.pdf),
[Universität Bern](https://prg.inf.unibe.ch/wp-content/uploads/2024/08/BA_NicolasWyss.pdf).

### Zusammenfassung

- **Frage:** Welches Lernverfahren passt besser zu Tichu? Verglichen werden DQN (das Netz benotet jeden möglichen Zug) und PPO (das Netz lernt direkt, wie
  wahrscheinlich es jeden Zug spielt), jeweils mit und ohne menschliche Vorbilder am Anfang.
- **Grundlage** ist die Umgebung von [Peter Müller](#peter-müller-2020) mit denselben Vereinfachungen und denselben 85 Eingaben.
- **Training:** je 150 Mio. Entscheidungen; Vorbilder sind Partien der Brettspielwelt.

**Ergebnisse** (Punkte je Runde aus Sicht der Zeile, 10.000 Runden, beide Teams bekommen dieselben Karten):

|                     | gegen Zufall | gegen einfache feste Regeln | gegen PPO mit Vorbildern |
|---------------------|--------------|-----------------------------|--------------------------|
| DQN                 | +32          | −197                        | −325                     |
| DQN mit Vorbildern  | +168         | −136                        | −191                     |
| PPO                 | +257         | −210                        | −223                     |
| PPO mit Vorbildern  | +414         | **+90**                     | –                        |

- **Ohne Menschen geht es nicht:** Nur PPO mit Vorbildern schlägt einen Gegner mit einfachen festen Regeln, der nie Tichu ansagt.
- **Selbstspiel allein täuscht:** Ein Netz kann seinesgleichen schlagen und trotzdem gegen einfache Regeln deutlich verlieren.
- **Mehr Vorbilder halfen nicht:** 4 Mio. Entscheidungen waren besser als 10 oder 20 Mio. Wyss vermutet Auswendiglernen.
- **Urteil des Autors:** Niveau eines Amateurs. Gegen Menschen wurde nicht gespielt.

### Was wir davon mitnehmen

| Idee                                            | Bei uns                                                                                                            |
|-------------------------------------------------|--------------------------------------------------------------------------------------------------------------------|
| Menschen als Vorbild                            | haben wir, bei uns sogar während des ganzen Trainings                                                              |
| Gegen verschiedene Gegner messen                | haben wir: Referenz, Menschenkenner und die beiden Heuristiken                                                     |
| Auswendiglernen vermeiden                       | haben wir: geprüft wird mit Partien, die das Netz nie gesehen hat                                                  |
| PPO statt Noten für Züge                        | nicht übernommen. Auch unser Netz vergibt Noten, aber für die Spielsituation nach dem Zug, und die Menschen bleiben Lehrer. Das schlechte Abschneiden von DQN lässt sich deshalb nicht übertragen. |

## Koen Castelein, 2017

„Determinization for Monte Carlo Tree Search in the Card Game Tichu“, Bachelorarbeit (englisch), Universität Leiden, 24 Seiten,
[PDF](Literatur/Castelein_2017.pdf), [LIACS](https://theses.liacs.nl/pdf/KoenCastelein.pdf).

### Zusammenfassung

- **Idee:** Die KI verteilt die unbekannten Karten zufällig, spielt die Runde viele Male zufällig zu Ende und wählt den Zug, mit dem sie am häufigsten gewinnt. Lernen muss
  sie dafür nichts.
- **Vereinfacht:** Gespielt wird meist „Mini-Tichu“, ohne Schupfen, Ansagen, Wunsch und Bomben außer der Reihe.
- **Besser raten:** Eine Statistik aus früheren Partien schätzt, ob der nächste Spieler die liegende Kombination überstechen kann. Danach werden die Karten
  verteilt.

**Ergebnisse**
- **Vorausrechnen hilft gegen Zufallsspieler:** rund 90 % gewonnene Runden. Gegen stärkere Gegner wurde nicht gemessen.
- **Die aufwendigere Suche** (Monte Carlo Tree Search) war nicht besser als das einfache Ausprobieren.
- **Besser raten brachte keine Siege:** Mit der Statistik gewann die KI 24.336 und verlor 24.212 Runden. Ob jemand überstechen kann, stimmte schon bei
  zufälliger Verteilung in rund 85 % der Fälle.

### Was wir davon mitnehmen

| Idee                                       | Bei uns                                                                                                        |
|--------------------------------------------|----------------------------------------------------------------------------------------------------------------|
| Karten verteilen und zu Ende spielen       | ist der Kern von [Generation 7](NNet.md#idee-das-endspiel-durchrechnen), aber nur am Ende der Runde und mit unserem Netz statt Zufall |
| Einfaches Ausprobieren statt großer Suche  | gut für uns: Wir fangen mit der einfachen Fassung an                                                            |
| Karten mit einer Statistik erraten         | brachte dort nichts; ob der Menschenkenner es besser kann, müssen wir messen                                    |

## Schupfen der Topspieler, 2024

„Welche Karte schupfen gute Spieler ihrem Partner?“, 4 Seiten, [PDF](Literatur/Schupfen_Topspieler_2024.pdf). Verfasser nicht genannt, in der Datei steht als Autor „Felix“.

### Zusammenfassung

Ausgewertet sind 1,02 Mio. Runden der Brettspielwelt von 162 Spielern mit mindestens 100 Partien, von denen sie mindestens 70 % gewonnen haben.

| Tichu angesagt hat | Was sie schupfen                                                                                                          |
|--------------------|---------------------------------------------------------------------------------------------------------------------------|
| der Partner        | in rund 90 % die höchste Karte; bei Drache und Phönix den Phönix; Hund und Mah Jong bleiben auf der Hand                  |
| man selbst         | der Hund geht meist zum Partner, Drache und Phönix bleiben in der Regel                                                   |
| der linke Gegner   | der Hund geht meist zum Ansager, der Mah Jong in gut der Hälfte der Fälle zum Partner                                     |
| der rechte Gegner  | der Hund geht meist zum Ansager, der Mah Jong bleibt fast immer                                                           |
| niemand            | in 57 % die höchste Karte oder höchste Einzelkarte; der Hund ohne Mah Jong mit guten Karten zu 50 % zum Partner, mit schlechten zu 7 % |

### Was wir davon mitnehmen

| Idee                                                   | Bei uns                                                                                                 |
|--------------------------------------------------------|---------------------------------------------------------------------------------------------------------|
| Hund bei guten Karten, Mah Jong bei Tichu des linken Gegners | als Kriterien 35 und 36 beobachtet, siehe [NNet.md](NNet.md#hund-und-mah-jong-beim-schupfen)       |
| Die Zahlen als Regeln einbauen                         | nein, das Schupfen lernt das Netz schon aus den Partien                                                 |

## Johannes Obenaus, 2017

„Implementing a Doppelkopf Card Game Playing AI Using Neural Networks“, Bachelorarbeit (englisch), Freie Universität Berlin, 35 Seiten,
[PDF](Literatur/Obenaus_2017_Doppelkopf.pdf). Doppelkopf hat wie Tichu vier Spieler, zwei Teams und verdeckte Karten.

### Zusammenfassung

- **Idee:** Ein Netz mit Gedächtnis (LSTM, verwandt mit unserer GRU) liest das Spiel Karte für Karte mit und sagt die nächste Karte voraus. Gelernt hat es aus
  0,5 Mio. Online-Partien.
- **Vorausrechnen:** Die Karten der anderen werden zehnmal zufällig, aber passend zum Verlauf verteilt. Für jede Verteilung spielt das Programm viele Fortsetzungen
  zufällig zu Ende. Das Netz zeigt, welche Züge es zuerst ansehen soll.

| Trifft die nächste Karte      | Anteil |
|-------------------------------|--------|
| Netz mit Gedächtnis           | 47,4 % |
| ein Mensch, nur 12 Spiele     | 47,6 % |
| zufällige erlaubte Karte      | 28,8 % |

- **Stärker wurde das Vorausrechnen durch das Netz nicht:** +0,04 ± 0,24 Punkte je Spiel. Das Netz allein verlor gegen das Vorausrechnen (−0,36 ± 0,13).
- **Woran es lag:** Zufällig zu Ende gespielte Partien geben ungenaue Noten, gute und schlechte Karten lagen kaum auseinander. Obenaus hält deshalb ein Netz für
  aussichtsreicher, das Spielsituationen bewertet.
- **Eigene Karten:** Das Netz bekam sie nur am Anfang der Zugfolge und konnte sie sich schlecht merken.
- **Fremde Karten erraten:** Ein eigenes Netz dafür war nicht deutlich besser als der Zufall.

### Was wir davon mitnehmen

| Idee                                                  | Bei uns                                                                                                   |
|-------------------------------------------------------|-----------------------------------------------------------------------------------------------------------|
| Netz mit Gedächtnis liest den Verlauf                 | [Generation 5.3](NNet.md#das-gedächtnis); die eigenen Karten bekommt unser Netz bei jeder Entscheidung direkt |
| Netz bewertet Spielsituationen                        | haben wir                                                                                                 |
| Nicht zufällig zu Ende spielen                        | wichtig für [Generation 7](NNet.md#idee-das-endspiel-durchrechnen): unser Netz spielt weiter, nicht der Zufall |
| Verteilungen nach dem Verlauf gewichten               | ebenso für Generation 7; dass es schwer ist, zeigt diese Arbeit. Im Endspiel gibt es nur noch wenige      |

## Silvan Sievers, 2012

„Implementation of the UCT Algorithm for Doppelkopf“, Abschlussarbeit (englisch), Universität Freiburg, 97 Seiten, [PDF](Literatur/Sievers_2012_Doppelkopf.pdf).
[Johannes Obenaus](#johannes-obenaus-2017) baut darauf auf.

### Zusammenfassung

- **Idee:** Die KI verteilt die fremden Karten zufällig, aber passend zu allem Bekannten, und spielt sehr oft zu Ende. Ein neuronales Netz gibt es nicht.
- **Zwei Fassungen:** wenige feste Verteilungen mit je vielen Versuchen, oder für jeden Versuch eine neue Verteilung.

**Ergebnisse**
- **Neu verteilen ist besser:** In der jeweils besten Einstellung und bei gleich vielen Versuchen holte die zweite Fassung rund 10 Punkte je Spiel, die erste rund 3,5.
- **Mehr Versuche helfen**, kosten aber Zeit: Bei 1.000 Versuchen dauerte ein Zug 7 bis 10 Sekunden.
- **Gegen schwache Gegner eingestellt:** An Tischen mit Zufallsspielern sah die KI stark aus. Gegen bessere Mitspieler spielte sie viel zu oft Solo, 17 von 24 Spielen
  waren Soli, nur 6 davon wurden gewonnen.
- **Gegen einen Menschen** wurden nur zweimal 24 Spiele gespielt, zu wenig für ein Urteil.

### Was wir davon mitnehmen

| Idee                                 | Bei uns                                                                                                                  |
|--------------------------------------|--------------------------------------------------------------------------------------------------------------------------|
| Für jeden Versuch neu verteilen      | für [Generation 7](NNet.md#idee-das-endspiel-durchrechnen) vorgemerkt, falls es zu viele Verteilungen gibt, um alle durchzugehen |
| Richtig verteilen                    | ebenso: mischen und austeilen. Gibt man jede Karte mit gleicher Chance einem der Spieler, bekommt zu viel, wer nur noch wenige Karten braucht. |
| Nicht nur gegen schwache Gegner messen | haben wir: Referenz, Menschenkenner und die beiden Heuristiken                                                         |

## Surag Nair, 2017

[„A Simple Alpha(Go) Zero Tutorial“](https://web.stanford.edu/~surag/posts/alphazero.html), Webseite (englisch), Stanford University. Unser Vergleich mit AlphaZero steht in
[ML-Verfahren.md](ML-Verfahren.md#7-vergleich-mit-alphazero).

### Zusammenfassung

- **Idee:** Das Netz benotet Spielsituationen und schlägt Züge vor. Eine Suche rechnet damit voraus und findet bessere Züge als das Netz allein. Aus diesen Zügen
  lernt das Netz, und alles beginnt von vorn. Menschliche Partien braucht es nicht.
- **Nicht bis zum Ende spielen:** An den Endpunkten der Suche benotet das Netz die Situation.
- **Beispiel:** Othello auf 6 × 6 Feldern, etwa drei Tage Training auf einer Grafikkarte. Alle Informationen liegen dort offen, anders als bei Tichu.

### Was wir davon mitnehmen

| Idee                              | Bei uns                                                                                                             |
|-----------------------------------|---------------------------------------------------------------------------------------------------------------------|
| Selbstspiel, Netz als Bewertung   | haben wir                                                                                                           |
| Aus dem Vorausrechnen lernen      | möglicher zweiter Schritt für [Generation 7](NNet.md#idee-das-endspiel-durchrechnen): nur im Training rechnen, am Tisch bleibt die KI schnell |
| Früher aufhören und benoten       | für Generation 7 vorgemerkt, falls das Rechnen zu lange dauert                                                       |
| Ganz ohne Menschen lernen         | nicht übernommen, die KI soll menschlich spielen                                                                     |

## Andere Projekte mit Partien der Brettspielwelt

Sie nutzen dieselben Logdateien wie wir ([Brettspielwelt.md](Brettspielwelt.md)).

| Projekt                                                                 | Was es mit den Partien macht                                                                                   |
|-------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------|
| [tich_me](https://github.com/kalekundert/tich_me)                       | lädt die Logdateien und wertet aus, welche Karten man beim Schupfen bekommt, mit und ohne großes Tichu         |
| [tichu-essentials](https://github.com/fabianvdW/tichu-essentials)       | Programme von Fabian (`fabianvdW`) zum Einlesen und Auswerten der Partien                                      |
| [Tichu Statistik](https://fabianvdw.github.io/)                         | Fabians Artikelreihe zu Bomben, großem Tichu, Straßen und Schupfkarten, aus rund 21 Mio. Runden                |
| [ainze/tichu](https://github.com/ainze/tichu)                           | KI von Andries Inze: Ihre Netze lernen zuerst aus rund 2,4 Mio. Partien, wie Menschen spielen                  |

Eine Erlaubnis der Brettspielwelt haben wir in keinem dieser Projekte erwähnt gefunden (Stand 02.01.2027).

## Was die Arbeiten für Generation 7 bedeuten

| Arbeit    | Fremde Karten geschätzt mit                        | Nutzen                                                     |
|-----------|----------------------------------------------------|------------------------------------------------------------|
| Sievers   | zufälliger, passender Verteilung                   | neu verteilen für jeden Versuch ist besser als wenige feste |
| Castelein | Statistik aus früheren Partien                     | keiner nachweisbar                                         |
| Obenaus   | eigenem neuronalen Netz                            | kaum besser als Zufall, deshalb verworfen                  |
| Müller    | der genau bekannten Spielweise der Mitspieler      | mit Vorausrechnen im Endspiel zusammen +37 Punkte je Runde |

**Die Schätzung der Karten ist also der unsichere Teil.** Generation 7 sollte deshalb zwei Fassungen getrennt messen: erst alle möglichen Verteilungen gleich gewichtet,
dann gewichtet mit dem Menschenkenner. So sieht man, was das Vorausrechnen bringt und was das Schätzen.
