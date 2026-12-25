# Protokoll der KI-Entwicklung

Jede Entscheidung zu Aufbau und Training mit Grund und Messwert, die neueste zuerst. Alle Punkte sind der mittlere Vorsprung je
Runde gegen den heuristik-agent (H1), ± ist der Standardfehler. Die Seite zum Training (`ai/training/dashboard.py`) zeigt dieses
Protokoll unter den Diagrammen.

## 7 · Größeres Netz mit demselben Rezept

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

## 6 · Länger lernen mit kleineren Schritten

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

## 5 · Breitere erste Schicht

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

## 4 · Vortraining mit Partien der Brettspielwelt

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

## 3 · Ein Netz für alle Entscheidungen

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

## 2 · Eigene schnelle Engine und größeres Netz

**Entscheidung:** Spielregeln und heuristik-agent in Python mit Numba nachgebaut, Netz 381 → 256 → 128 → 64 → 1.

**Grund:** PHP schaffte rund 40 Runden je Sekunde, die neue Engine rund 1.240.

**Ergebnis:** `mini-139k-v1` erreichte nach 25 Minuten **+31,1 ± 0,9** und gewinnt 79 % der ganzen Partien.

## 1 · Bewertungsnetz statt Zug-Netz

**Entscheidung:** Das Netz schätzt den Wert der Lage nach einem Zug, statt Züge direkt vorzuschlagen.

**Grund:** Die Zahl der möglichen Züge schwankt stark. So genügt ein einziger Ausgang, und gelernt wird direkt aus dem
Rundenergebnis.

**Ergebnis:** Das Mini-Netz (86 → 64 → 32 → 1) erreichte **+12 ± 3**.
