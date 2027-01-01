<?php

/**
 * Teil 2 der Trainingsgeschichte: Das Netz lernt den Verlauf der Runde (Generation 5). Aufbau und Bedienung wie
 * bei Teil 1, siehe training.php.
 */

require __DIR__ . '/training_data.php';
?>
<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tichu-KI: Training, Teil 2: Das Netz lernt den Verlauf der Runde</title>
<link rel="stylesheet" href="report.css">
<link rel="stylesheet" href="training.css?<?= filemtime(__DIR__ . '/training.css') ?>">
</head>
<body>
<main>
    <header>
        <h1>Training, Teil 2: Das Netz lernt den Verlauf der Runde</h1>
        <span id="state"></span>
        <a href="training.php">Teil 1</a>
        <a href="./">Übersicht</a>
    </header>
    <div class="tabs"></div>
</main>
<script type="module">
import { $, arena2, drawAgents, drawChart, drawCriteria, drawText, duel, duel2, element, number, paragraphs, row, scale, showTraining, signed } from './training.js';

/** Aufbau: siehe training.js */
const GENERATIONS = [
    { title: 'Generation 5', number: '5', goal: 'Spielverlauf merken', opponent: 'nnet-316k-v3-avg (aus Generation 4)', short: 'Referenz', key: 'match',
        text: ['Aus dem Verlauf kann die KI evtl. schließen, welche Karten die Mitspieler haben könnten.'],
        motive: ['In Generation 4 war das Lernverfahren ausgereizt. Mehr war wohl nur mit neuem Wissen zu holen.',
            'Das Netz sieht bisher nur ein Foto des Tisches: die eigenen Karten, den Stich und was schon gespielt ist. Ein guter Spieler erinnert sich an den ganzen Film. Er weiß, wer worauf gepasst und wer einen Wunsch nicht erfüllt hat.',
            'Drei Wege sollten dem Netz dieses Wissen geben. Alle drei beginnen mit demselben Netz, damit der Vergleich fair ist.'],
        steps: [
            { title: '5.1) Hilft ein Notizzettel?', compare: [], names: ['nnet-426k-v1b', 'nnet-316k-v4'], control: 'nnet-316k-v4', games: 12000,
                motive: ['Der einfachste Weg: Das Programm führt für das Netz einen Notizzettel. Wer auf einen König passt, hat vermutlich nichts Höheres. Wer einen Wunsch nicht erfüllt, obwohl er müsste, hat die Karte nicht.',
                    'Was daraus folgt, schreibt niemand vor. Das soll das Netz selbst lernen.'],
                dead: [['Erster Lauf mit Notizzettel (nnet-426k-v1a)', 'Dasselbe Netz, aber mit weniger Training: 1,5 statt 6 Mio. Runden.', '51,8 ± 0,8 % der Partien. Die Lernkurve schwankte aber stark um 50 %, deshalb ersetzte ihn ein längerer Lauf mit eigener Kontrolle.']],
                info: ['Was auf dem Zettel steht', ['Je Mitspieler die niedrigste Kombination jeder Art, auf die er gepasst hat: 3 × 58 = 174 Werte.',
                    'Je Mitspieler der gewünschte Rang, wenn er ihn sicher nicht hat: 3 × 13 = 39 Werte.',
                    'Einmal für alle: ob noch jemand eine Farbbombe haben kann und wie hoch höchstens: 2 Werte.',
                    'Insgesamt sind das 215 zusätzliche Werte.']],
                learner: { name: 'human-426k-v1', text: ['Warum neu? human-316k-v3 kennt den Verlauf der Runde nicht. human-426k-v1 lernt aus denselben Runden, bekommt aber zusätzlich den Notizzettel.'] },
                conclusion: ['Kleiner Vorsprung: Im direkten Vergleich über 24.000 Partien gewinnt das Netz mit Notizzettel 51,1 % gegen die Kontrolle ohne Zettel (nnet-316k-v4).',
                    'Ob das am Zettel liegt oder Zufall des Trainings ist, zeigt ein einzelner Lauf nicht.'] },
            { title: '5.2) Helfen die letzten 20 Züge als Liste?', compare: [], names: ['nnet-613k-v1a', 'nnet-613k-v1b'],
                motive: ['Beim Notizzettel bestimmen wir, was wichtig ist, und übersehen vielleicht etwas. Mit einer Liste der letzten Züge kann das Netz selbst herausfinden, worauf es ankommt.'],
                info: ['Was in der Liste steht', [`Das Netz bekommt die letzten 20 Züge direkt, ohne dass das Programm sie vorher zusammenfasst. Was davon wichtig ist, muss es selbst herausfinden.
                        Ältere Züge fallen heraus.`,
                    'Je Zug: wer ihn gemacht hat, ob er gepasst oder was für eine Kombination er gespielt hat, wie lang und wie hoch sie war: 20 × 27 = 540 Werte.',
                    'Dazu, ob er damit den Stich eröffnet hat und ob der Phönix dabei war: 20 × 2 = 40 Werte.',
                    'Insgesamt sind das 580 zusätzliche Werte.',
                    'Den Notizzettel von Generation 5.1 bekommt dieses Netz nicht, damit man sieht, was die Liste allein bringt.']],
                learner: { name: 'human-613k-v1', text: ['Warum neu? Er lernt aus denselben Runden wie human-316k-v3, bekommt aber zusätzlich die Zugliste.'] },
                conclusion: ['Kein klarer Gewinn: Die beiden gleich trainierten Netze gewinnen 50,3 und 51,6 % der Partien. So weit liegen auch zwei gleiche Läufe durch Zufall auseinander.'] },
            { title: '5.3) Hilft ein Gedächtnis?', compare: [], names: ['gru-367k-v1a', 'gru-367k-v1b'],
                motive: ['Die Zugliste hat zwei Schwächen: Ältere Züge fallen heraus, und das Netz muss für jeden Platz der Liste einzeln lernen, was ein Zug bedeutet. Ein Gedächtnis kennt die ganze Runde und lernt es einmal für alle Züge.'],
                dead: [['Die Ideen kombinieren (geplant als 5.4)', 'Was hilft, sollte am Schluss zusammen in ein Netz.', 'Entfallen: Nur der Notizzettel lag im direkten Vergleich vorn, und das knapp (51,1 %). Liste und Gedächtnis brachten keinen klaren Gewinn.']],
                info: ['Wie das Gedächtnis arbeitet', ['Ein zweites, kleines Netz (GRU) liest die ganze Runde Zug für Zug mit und macht sich eigene Notizen. Diese bekommt das bisherige Netz als zusätzliche Eingabe.',
                    'Nach jedem Zug aktualisiert es 64 Zahlen, seine Notizen. Was sie bedeuten, legt niemand fest, das lernt es selbst.',
                    'Die Züge bekommt es in derselben Form wie die Zugliste von Generation 5.2, aber alle seit Beginn der Runde.']],
                conclusion: ['Kein klarer Gewinn: 50,9 und 51,6 % der Partien, kaum anders als mit der Zugliste.',
                    'Auch der Menschenkenner sagt die Wahl guter Menschen mit dem Verlauf kaum besser voraus. Er liegt ohne Verlauf in 19,0 % der Fälle daneben, mit Notizzettel in 18,9 % und mit Zugliste in 18,7 %.',
                    `Damit ist Generation 5 abgeschlossen: Auf keinem der drei Wege machte der Verlauf der Runde das Netz klar stärker. Einen sehr kleinen Vorteil von weniger als etwa
                        einem Prozentpunkt kann die Messung nicht ausschließen. Am Tisch bleibt nnet-316k-v3-avg.`] },
        ] },
    { title: 'Generation 6', number: '6', goal: 'Lehrer mit perfektem Wissen', opponent: 'nnet-316k-v3-avg (aus Generation 4)', short: 'Referenz', key: 'match', steps: [
            { title: '6.1) Schummler trainieren', compare: [], names: ['cheater-402k-v3a', 'cheater-402k-v3b'], games: 2400,
                motive: ['Mehr Wissen für das Netz half in Generation 5 nur wenig: Der Notizzettel brachte einen kleinen Vorsprung, Liste und Gedächtnis keinen klaren. Die neue Idee: ein besserer Lehrer.',
                    'Bisher lernt das Netz aus dem Ergebnis einer Runde und weiß nie, ob es an schlechten Karten oder an einem schlechten Zug lag. Ein Lehrer, der alle Karten sieht, kann das unterscheiden. Der Schüler sieht weiterhin nur seine eigenen Karten.',
                    'Ein guter Lehrer muss selbst stark spielen, das zeigte ein erster Versuch (siehe Sackgassen). Deshalb lernt zuerst ein Schummler mit offenen Karten das Spiel. Er zeigt auch, wie viel ein Netz mit perfektem Wissen höchstens erreicht.'],
                dead: [['Lehrer, der nur zuschaut (teacher-402k-v1)', 'Ein Netz mit offenen Karten sieht der Referenz zu und lernt, das Ergebnis der Runde vorherzusagen. Seine Noten ersetzen einen Teil des Lernziels.', 'Es sagte das Ergebnis besser voraus als die Referenz (46 statt 37 % der Schwankung). Seine Schüler wurden trotzdem schwächer: 48,0 und 47,7 % der Partien, die Kontrolle 50,4 %. Der Lehrer erkannte, ob eine Lage gut ist, aber nicht, welcher Zug der bessere ist. Selbst am Tisch verlor er.'],
                    ['Lehrer, der mitlernt', 'Vielleicht war der Lehrer veraltet, weil sich der Schüler verändert.', '43 bis 48 % in den Zwischenmessungen, vorzeitig beendet.'],
                    ['Das echte Ergebnis zählt mehr', 'Vielleicht verließ sich der Schüler zu sehr auf den Lehrer.', 'Zugunsten des Schummlers vorzeitig beendet.']],
                follows: { 'cheater-402k-v3a': 'cheater-402k-v2', 'cheater-402k-v3b': 'cheater-402k-v2' },
                info: ['Wie der Schummler lernt', ['Er sieht alle vier Hände. Am Tisch sitzt immer nur ein Schummler, die anderen drei spielen fair.',
                    'Bis 504.000 Runden: Er lernt neben der Referenz auf den drei anderen Plätzen (cheater-402k-v2).',
                    'Ab 504.000 Runden: ohne gezieltes Üben (cheater-402k-v3a) oder mit Üben an menschlichen Partien (cheater-402k-v3b).']],
                conclusion: ['Alle Karten zu kennen hilft deutlich: Der Schummler ohne Üben (cheater-402k-v3a) gewinnt am Ende 73,2 % der Partien gegen die Referenz. So stark kann ein Netz dieser Größe etwa werden, wenn es ohne Probespiele entscheidet.',
                    'Das Üben an menschlichen Partien hilft ihm nicht: cheater-402k-v3b gewinnt am Ende nur 70,3 %. Vermutlich, weil Menschen die Karten der anderen nicht kannten.',
                    'cheater-402k-v3a wird deshalb zum Lehrer.'] },
            { title: '6.2) Aus dem Schummler wird der Lehrer', compare: ['cheater-402k-v3a'], names: ['teacher-402k-v2'], games: 3000,
                motive: ['Der Schummler taugt nicht direkt als Lehrer: Er bewertet jede Situation so, als spielte danach er selbst weiter, mit Blick in alle Karten. Das faire Netz kann das nicht und würde zu riskante Züge lernen.',
                    'Deshalb lernt er um: Wie geht die Runde aus, wenn danach ein faires Netz weiterspielt?'],
                info: ['Wie der Lehrer lernt', ['Er spielt nicht mit, sondern schaut vier fairen Netzen zu, sieht dabei alle Karten und lernt vorherzusagen, wie die Runde ausgeht.',
                    'Für die Kurve saß er zur Prüfung selbst am Tisch, allein mit drei Referenzen. So sieht man, ob er gute Züge noch erkennt.']],
                conclusion: ['Beim Zuschauen verlernt er einen Teil: Er gewinnt 62,0 % der Partien, der Schummler 73,2 %. Er spielt aber weiter klar besser als die Referenz.',
                    'Er sagt rund 47 % der Schwankung im Ergebnis der Runde voraus, die Referenz rund 37 %.',
                    'Ob er ein guter Lehrer ist, zeigt erst sein Schüler (6.3).'] },
            { title: '6.3) Hilft der Lehrer dem Schüler?', compare: [], names: ['nnet-316k-v5', 'nnet-316k-v6a', 'nnet-316k-v6b', 'nnet-316k-v6c', 'nnet-316k-v6-avg', 'nnet-316k-v6d', 'nnet-316k-v6e', 'nnet-316k-v6f', 'nnet-316k-v7a', 'nnet-316k-v7b'],
                motive: ['Jetzt kommt die entscheidende Frage: Wird ein faires Netz durch diesen Lehrer stärker? Zur Kontrolle übt ein zweites Netz genauso lange ohne ihn (nnet-316k-v5).',
                    'Wiederholungen und Mittelwert (nnet-316k-v6b, v6c, v6-avg): Zwei gleiche Läufe liegen durch Zufall bis zu 1,3 Prozentpunkte auseinander. Erst mehrere zeigen, ob der Lehrer wirklich hilft. Im Mittelwert hebt sich zufällig Gelerntes teilweise auf.',
                    'Kleineres Gewicht (nnet-316k-v6f): Passt die Stärke, mit der die Noten des Lehrers zählen?',
                    'Überwachtes Lernen (nnet-316k-v6d, v6e): In den Noten des Lehrers steckt weniger Kartenglück als im Ergebnis einer Runde. Vielleicht reichen sie allein. Bei nnet-316k-v6e zählen die Unterschiede zwischen den Zügen fünfmal so viel, denn nur sie bestimmen die Wahl.',
                    'Neuer Lehrer (nnet-316k-v7a, v7b): Wer nur gute Züge sieht, kann schlechte kaum benoten. Deshalb sah er mehr zufällige Züge.'],
                dead: [['Der Lehrer ersetzt einen Teil des Lernziels', 'Dasselbe Verfahren wie beim ersten Lehrer, jetzt mit dem starken.', '49,0 und 48,7 % der Partien, die Kontrolle 50,4 %. Der bessere Lehrer allein reicht nicht. Die Lösung: Er benotet alle Züge einer Entscheidung, und das Netz lernt nur die Unterschiede zwischen ihnen.'],
                    ['Fünffaches Gewicht', 'Wenn die Noten des Lehrers helfen, helfen sie vielleicht mit mehr Gewicht noch mehr.', '51,4 % der Partien, nicht mehr als mit einfachem Gewicht.']],
                control: 'nnet-316k-v5',
                info: ['Wie die Schüler lernen', ['Selbstspiel mit Lehrer (nnet-316k-v6a, v6b, v6c, v6f, v7a): Das Netz spielt gegen sich selbst und lernt wie bisher aus dem Ergebnis der Runde. Dazu benotet der Lehrer alle Züge einer Entscheidung, und das Netz lernt, welcher besser ist.',
                    'Überwachtes Lernen (nnet-316k-v6d, v6e, v7b): Es zählen nur die Noten des Lehrers, nicht das Ergebnis der Runde. Die Entscheidungen stammen je zur Hälfte aus 500.000 Runden der Brettspielwelt und aus dem Selbstspiel der Referenz. Die X-Achse zählt hier Runden aus beiden Quellen.']],
                conclusion: ['Im Selbstspiel hilft der Lehrer ein wenig: Die drei gleich trainierten Netze gewinnen im Schnitt 52,0 ± 0,5 % der Partien, die Kontrolle ohne Lehrer 50,4 ± 0,8 %. Am stärksten ist ihr Mittelwert nnet-316k-v6-avg mit 52,7 ± 0,8 %. Zählen die Noten des Lehrers nur 0,3-mal so viel (nnet-316k-v6f), ändert das nichts Messbares.',
                    'Das überwachte Lernen hilft nicht: nnet-316k-v6d gewinnt am Ende nur 36,9 ± 0,8 % der Partien. Zählen die Unterschiede zwischen den Zügen mehr (nnet-316k-v6e), sind es 40,9 ± 0,8 %.',
                    'Der Lehrer sah beim Zuschauen nur 2 % zufällige Züge. Ein neuer Lehrer (teacher-402k-v3) sah 10 %. Er sagt rund 46 % der Schwankung im Ergebnis voraus, das spielende Netz nur 34 %. Im Selbstspiel hilft das nicht: nnet-316k-v7a gewinnt 51,8 ± 0,8 % der Partien, kaum anders als die Netze mit dem alten Lehrer. Auch das überwachte Lernen bleibt damit schwach: nnet-316k-v7b, sonst wie nnet-316k-v6e, gewinnt 39,6 ± 0,8 %.',
                    'Ausgewählt wird der Mittelwert: Er gewinnt am häufigsten, und kein unübliches Verhalten schadet ihm nachweislich.',
                    ['Ausgewähltes Netz: ', 'nnet-316k-v6-avg']] },
        ],
        text: ['6.1) Schummler trainieren, ein Netz, das alle Karten sieht, und mit der Referenz vergleichen.',
            '6.2) Aus dem Schummler den Lehrer machen: Er lernt Situationen zu bewerten, in denen danach ein faires Netz weiterspielt.',
            '6.3) Die Referenz spielt gegen sich selbst weiter, der Lehrer bewertet die Situationen.',
            'Gewinner ist das stärkere der beiden fairen Netze, mit oder ohne Lehrer. Es wird in Generation 7 eingesetzt.'] },
    { title: 'Generation 7', number: '7', goal: 'Probespiele', opponent: 'nnet-316k-v6-avg (ausgewähltes Netz der 6. Generation)', short: 'Referenz', key: 'match', steps: [
            { title: '7.1) Probespieler', untrained: true, compare: [], names: ['montecarlo-316k-v1a', 'montecarlo-316k-v1b', 'montecarlo-316k-v1c', 'montecarlo-316k-v2a'],
                motive: ['Bisher entscheidet das Netz aus dem Gefühl: Es benotet jeden Zug und rechnet nichts durch. Die stärksten Programme für Schach und Go denken voraus. Das soll der Probespieler auch tun.',
                    'Bei Tichu sind die Karten der anderen verdeckt. Deshalb verteilt er sie immer wieder zufällig und zählt, welcher Zug im Durchschnitt am besten abschneidet.',
                    'Drei Stufen mit 30, 90 und 300 Probespielen zeigen, wie viel mehr Rechenzeit bringt. Am Tisch darf ein Zug höchstens etwa zwei Sekunden dauern.',
                    'montecarlo-316k-v2a prüft später, ob Probespiele auch dem besseren Netz aus 7.3 noch helfen.'],
                dead: [['20 zufällige Verteilungen für jeden Zug', 'Erster Versuch: alle Züge gleich oft prüfen und den besten nehmen.', '12 Punkte je Runde schlechter als das Netz allein. Zufällig gute Ergebnisse sahen wie echte Vorteile aus. Seither weicht er nur bei klarem Vorteil vom Netz ab.'],
                    ['Kurze Probespiele', 'Nur bis zum nächsten eigenen Zug spielen, dann benotet das Netz die Lage. Das spart viel Zeit.', 'An rund 26.000 Entscheidungen kein Gewinn. Gespielt wird bis zum Ende der Runde.'],
                    ['Andere Auswahl der Züge', 'Feste drei beste Züge oder zwei bekannte Suchverfahren (UCB1, PUCT), die vielversprechende Züge öfter prüfen.', 'Im Vergleich mit gleich vielen Probespielen lag das gewählte Verfahren (Sequential Halving) leicht vorn: Sechs Züge beginnen, die schlechtesten scheiden nach und nach aus.']],
                info: ['Wie der Probespieler entscheidet', ['Er ist kein neues Netz, sondern nutzt nnet-316k-v6-avg. Er verteilt die verdeckten Karten zufällig, aber passend zu allem, was er weiß, und spielt die Runde virtuell zu Ende.',
                    'Geprüft werden die sechs Züge, die das Netz am besten findet. Schlechte scheiden früh aus, damit für die guten mehr Probespiele bleiben.',
                    'Vom Zug des Netzes weicht er nur ab, wenn ein anderer deutlich besser abschneidet.',
                    'Die Balken zeigen den Vorsprung vor dem Netz, das er selbst benutzt: bei v1a, v1b und v1c nnet-316k-v6-avg, bei v2a nnet-316k-v7-avg.']],
                conclusion: ['Probespiele helfen deutlich, und mehr Probespiele helfen mehr: Schon mit 30 sind es 9,5 ± 2,7 Punkte je Runde mehr als mit dem Netz allein, mit 90 sind es 14,9 ± 3,0 und mit 300 sind es 23,8 ± 3,8.',
                    'Rechenzeit am Tisch: Mit höchstens 30 Probespielen und 1,9 Sekunden Bedenkzeit rechnet der Probespieler 3,9 bis 31,6 Sekunden pro Runde, im Schnitt 13,3. Der längste Zug dauerte 2,4 Sekunden, weil er angefangene Probespiele noch beendet. Das Netz allein braucht 0,01 bis 0,11 Sekunden pro Runde, im Schnitt 0,03.',
                    'Gemessen in PHP mit JIT auf dem Entwicklungsrechner, 91 Runden, nur Züge mit mehreren Möglichkeiten. Am Tisch kommt also nur die kleinste Stufe infrage.',
                    'Mit nnet-316k-v7-avg aus 7.3 statt nnet-316k-v6-avg helfen 30 Probespiele genauso: 9,6 ± 2,5 Punkte je Runde mehr als mit diesem Netz allein.'] },
            { title: '7.2) Hellseher', untrained: true, compare: [], names: ['oracle-402k-v1'],
                motive: ['Wie viel wäre möglich, wenn man alle Karten kennt und jeden Zug durchrechnet? Der Schummler entscheidet noch nach Gefühl, der Hellseher prüft nach. Näher kommen wir an perfektes Spiel nicht heran.',
                    'Er braucht nur ein Probespiel je Zug, weil nichts geraten werden muss. Deshalb ist er auch als Lehrer interessant: Seine Urteile sind billig und genau (7.3).'],
                info: ['Wie der Hellseher entscheidet', ['Er kennt alle Karten. Er probiert jeden möglichen Zug einmal mit den echten Karten aus und nimmt den besten. Es sitzt immer nur ein Hellseher am Tisch.',
                    'In den Probespielen spielt auf seinem Platz der Schummler (cheater-402k-v3a), auf den anderen das Netz, das dort wirklich sitzt.']],
                conclusion: ['Der Hellseher gewinnt 234,3 ± 3,7 Punkte je Runde. Der Schummler kommt mit denselben Karten auf 41,5 ± 4,4 Punkte. Dabei entscheidet der Hellseher nur etwa 1,3-mal je Runde anders als er.',
                    'Neben der KI am Tisch ist es genauso: 237,7 ± 5,3 Punkte.',
                    'Probiert er auch den nächsten eigenen Zug durch, liegt er in einer Stichprobe von 600 Runden 237 ± 12 statt 197 ± 5 Punkte vor dem Schummler.',
                    'Er läuft außer Konkurrenz und zeigt, wie viel mit perfektem Wissen möglich ist.'] },
            { title: '7.3) Lernen aus Probespielen', compare: ['nnet-316k-v6-avg'], names: ['nnet-316k-v7c', 'nnet-316k-v7d', 'nnet-316k-v7e', 'nnet-316k-v7f', 'nnet-316k-v7h', 'nnet-316k-v7i', 'nnet-316k-v7g', 'nnet-316k-v7j', 'nnet-316k-v7k', 'nnet-316k-v7-avg', 'nnet-316k-v7-avg5'], short: 'nnet-316k-v3-avg',
                motive: ['Am Tisch kostet Vorausrechnen zu viel Zeit. Im Training nicht. Das Netz soll deshalb aus Probespielen lernen und am Tisch trotzdem sofort antworten.',
                    'Derselbe Zug wird mit denselben Karten verglichen. So fällt das Kartenglück weg, und übrig bleibt, welcher Zug besser war.',
                    'Zwei Lehrer (nnet-316k-v7c, v7d): Der Hellseher kennt die echten Karten, sieht aber mehr als der Schüler. Der Probespieler weiß nur, was auch der Schüler weiß, muss dafür raten.',
                    'Zweite Stufe (nnet-316k-v7e): Wenn das Netz durch Probespiele besser wird, werden es auch die Probespiele. Hilft eine weitere Stufe?',
                    'Wunsch und Drache (nnet-316k-v7f, v7i): Beides wurde bisher nicht geübt, obwohl nnet-316k-v7c durch manche Wünsche Punkte zu verlieren schien.',
                    'Stärker und länger lernen (nnet-316k-v7g): Vielleicht ist das Netz nach 120.000 Runden noch nicht fertig.',
                    'Wiederholungen und Mittelwerte (nnet-316k-v7h, v7j, v7k, v7-avg, v7-avg5): In den Generationen 4 und 6 war der Mittelwert das beste Netz.'],
                info: ['Wie die Schüler lernen', ['Schüler ist nnet-316k-v6-avg. Es spielt gegen sich selbst. Bei einem Teil der Züge werden bis zu sechs Möglichkeiten virtuell zu Ende gespielt, und das Netz lernt, welche besser war.',
                    'Lehrer Hellseher (nnet-316k-v7c): Die Probespiele benutzen die echten Karten. Auf dem eigenen Platz spielt dabei das Netz weiter, nicht der Schummler. Sonst lernte es Züge, die nur mit Blick in die Karten funktionieren.',
                    'Lehrer Probespieler (nnet-316k-v7d): Jede Möglichkeit wird mit fünf zufälligen Verteilungen der verdeckten Karten durchgespielt, es zählt der Durchschnitt.',
                    'Schupfen, großes Tichu und Bomben außer der Reihe werden nicht geübt, Wunsch und Verschenken des Drachens nur bei nnet-316k-v7f, v7i, v7j und v7k.',
                    'Kurven und Balken zeigen wie in Generation 6 den Vergleich mit nnet-316k-v3-avg.']],
                conclusion: ['Vom Hellseher zu lernen hilft deutlich: nnet-316k-v7c gewinnt 56,0 ± 0,8 % der Partien gegen nnet-316k-v3-avg. Im direkten Vergleich mit seinem Ausgangsnetz nnet-316k-v6-avg sind es 52,6 ± 0,8 %.',
                    'Es spielt etwas weniger wie Menschen als sein Ausgangsnetz (Fehler 0,056 statt 0,044). Bei nnet-316k-v7e und v7f sind es 0,064. Bei diesen beiden schadet kein unübliches Verhalten nachweislich.',
                    'Vom Probespieler zu lernen hilft nicht: nnet-316k-v7d gewinnt gegen sein Ausgangsnetz nur 49,4 ± 0,8 % der Partien und verliert 4,1 ± 2,2 Punkte je Runde. In den Probespielen schnitten seine Züge zwar besser ab, in echten Partien nicht.',
                    'Vermutlich, weil der Probespieler die Karten rein zufällig verteilt. In Wirklichkeit verraten Schupfen, Passen und Ansagen, wer was hat. Beim Hellseher stimmen die Karten von selbst.',
                    'Eine zweite Stufe beim Hellseher bringt nichts Messbares: nnet-316k-v7e beginnt bei nnet-316k-v7c und gewinnt 55,8 ± 0,8 %, praktisch gleich viel.',
                    'Übt das Netz dabei auch den Wunsch und das Verschenken des Drachens (nnet-316k-v7f), gewinnt es 56,9 ± 0,8 %. Im direkten Vergleich über 20.000 Partien sind beide aber gleich stark (50,1 ± 0,6 %).',
                    'Das Ergebnis ist wiederholbar: nnet-316k-v7h, trainiert wie nnet-316k-v7c, gewinnt 55,9 ± 0,8 %. Mit Üben von Wunsch und Drachen (nnet-316k-v7i) sind es 57,0 ± 0,8 %, bei den Wiederholungen nnet-316k-v7j und v7k 56,1 und 56,3 ± 0,8 %.',
                    'Auch die dreifache Lernrate und doppelt so viele Runden (nnet-316k-v7g) ändern nichts: 56,5 ± 0,8 %. Mehr ist mit dieser Lernmethode vermutlich nicht zu holen.',
                    'Der Mittelwert nnet-316k-v7-avg ist nicht stärker als die einzelnen Netze: 56,3 ± 0,8 %, im direkten Vergleich mit nnet-316k-v7i und v7f je 50,0 ± 0,6 %. Mit einem Fehler von 0,053 spielt er etwas menschlicher als nnet-316k-v7e und v7f, und in dieser Messung (60.000 Runden) schadet ihm kein unübliches Verhalten nachweislich.',
                    'Ein Mittelwert aus fünf Netzen (nnet-316k-v7-avg5) ist höchstens minimal stärker: direkt gegen nnet-316k-v7-avg 50,6 ± 0,6 %. Ihm schadet aber nachweislich, dass er sich manchmal einen Rang wünscht, den er selbst noch hat.',
                    'Ausgewählt wird nnet-316k-v7-avg: so stark wie die anderen und etwas menschlicher als nnet-316k-v7e und v7f. Die genauere Messung in der Endbewertung zeigt später, dass der Wunsch eines eigenen Rangs auch ihm etwas schadet.',
                    ['Ausgewähltes Netz: ', 'nnet-316k-v7-avg']] },
        ],
        text: ['7.1) Probespieler: Er verteilt die verdeckten Karten viele Male zufällig und spielt jeden möglichen Zug zu Ende. Wie viel besser und wie viel langsamer ist er? Verglichen werden drei Stufen: höchstens 30, 90 und 300 Probespiele je Entscheidung.',
            '7.2) Hellseher: Er macht dasselbe, kennt aber alle Karten und braucht nur ein Probespiel.',
            '7.3) Lernen von Hellseher und Probespieler: Beide werden als Lehrer für das ausgewählte Netz der 6. Generation ausprobiert.',
            'Rechenzeit: Für jede KI messen wir Sekunden pro Runde (Minimum, Durchschnitt, Maximum), im Training und am Tisch (PHP), dazu den längsten einzelnen Zug.',
            'Es gewinnt die stärkste faire KI, wenn sie menschlich spielt und schnell genug ist. Schummler und Hellseher laufen außer Konkurrenz.'] },
];

/** Favorit der 7. Generation, nur ein Netz ohne Probespiele */
const FAVORITE = 'nnet-316k-v7-avg';

/** Turnier: die KI am Tisch und der Anwärter direkt gegeneinander und ihr Spielverhalten nebeneinander. */
function drawDuel() {
    if (!duel) {
        return [];
    }
    const labels = ['Titelverteidiger', 'Anwärter'];
    const bad = (name) => duel.criteria[name].criteria.filter(({ points: [value, error] }) => error > 0 && value < -1.96 * error).length;
    return [element('h2', { class: 'step' }, 'Turnier'), ...drawTournament(duel, labels, 'verlauf'),
        drawBehavior(duel, labels, [`Kriterien, bei denen das Unübliche nachweislich schadet: ${duel.names.map((name, i) => `${labels[i]} ${bad(name)}`).join(', ')}.`])];
}

/** Spielverhalten beider Seiten eines Turniers nebeneinander; notes steht unter den Zahlen. */
function drawBehavior(match, labels, notes) {
    const rounds = match.names.map((name) => number(match.criteria[name].rounds));
    return drawCriteria(match.names, [], '', [`Gemessen in je ${[...new Set(rounds)].join(' bzw. ')} Runden. Fehler (0 = wählt immer wie gute Menschen, 1 = nie): ${match.names.map((name, i) => `${labels[i]} ${number(match.criteria[name].error[0], 3)}`).join(', ')}.`,
        ...notes], [], { title: 'Spielverhalten nebeneinander', rename: Object.fromEntries(match.names.map((name, i) => [name, labels[i]])),
        source: match.names.map((name) => ({ name, criteria: match.criteria[name] })), between: true });
}

/**
 * Ein Turnier: zwei Teams aus je zwei gleichen Spielern, gezählt werden nur gewonnene Partien. Das Liniendiagramm zeichnet danach drawCourse().
 *
 * match: { names, games, wins = Siege des zweiten, won = [Prozent, Fehler], blocks = Siege je Block }; labels: Bezeichnung beider; id: Platz des Diagramms.
 */
function drawTournament(match, labels, id) {
    const [won, error] = match.won;
    const share = (value) => `${number(value)} ± ${number(1.96 * error)} %`;
    const line = (title, left, right) => row('td', [[title, 'text'], left, right]);
    const table = element('table');
    table.append(row('th', [['', 'text'], ...labels.map((label, i) => `${label} (${match.names[i]})`)]),
        line('Gewonnene Partien', share(100 - won), share(won)),
        line('Anzahl', number(match.games - match.wins), number(match.wins)));
    const scroll = element('div', { class: 'scroll' });
    scroll.append(table);
    const box = element('section', { class: 'chart wide' });
    box.append(element('h2', {}, `${labels[1]} gegen ${labels[0]}`), ...paragraphs([
        `Ein Team besteht aus zwei Spielern der einen Art, das andere aus zwei der anderen. Gezählt werden nur gewonnene Partien, insgesamt ${number(match.games)}.`,
        'Jede Partie wird mit denselben Karten noch einmal gespielt, aber mit vertauschten Teams. So entscheidet nicht das Kartenglück.']), scroll);
    return [box, element('div', { id, style: 'display: contents' })];
}

/**
 * Skala von Zufall (0) bis Hellseher (100), je Disziplin ein Diagramm, darunter die gemessenen Werte.
 *
 * scale: { table = Lauf auf den anderen Plätzen, agents: [{ name, label, games, points, won }] }, der erste ist der Zufall, der letzte der Hellseher.
 */
function drawScale() {
    const { agents } = scale;
    const place = (agent, key) => {
        const [low, high] = [agents[0][key][0], agents.at(-1)[key][0]];
        return 100 * (agent[key][0] - low) / (high - low);
    };
    const bars = (title, key, text) => drawAgents(agents.map((a) => ({ ...a, name: a.label, note: a.name })), { title, unit: '', keep: true, digits: 1,
        value: (a) => [place(a, key)], text: [text] });
    const table = element('table');
    table.append(row('th', [['Spieler', 'text'], ['Lauf', 'text'], 'Partien', 'Punkte je Runde', 'Skala', 'gewonnen', 'Skala']),
        ...agents.map((a) => row('td', [[a.label, 'text'], [a.name, 'text'], number(a.games), `${signed(a.points[0])} ± ${number(1.96 * a.points[1])}`, number(place(a, 'points'), 1),
            `${number(a.won[0])} ± ${number(1.96 * a.won[1])} %`, number(place(a, 'won'), 1)])));
    const scroll = element('div', { class: 'scroll' });
    scroll.append(table);
    const box = element('section', { class: 'chart wide' });
    box.append(element('h2', {}, 'Gemessene Werte'), scroll);
    return [element('h2', { class: 'step' }, 'Skala: Zufall bis Hellseher'),
        drawText('Idee & Motivation', ['Wie gut ist die KI, gemessen an dem, was möglich ist? 0 ist ein Spieler, der zufällig zieht. 100 ist der Hellseher, der alle Karten kennt und jeden Zug ausprobiert.',
            `Geprüft wird immer nur ein Platz. Auf den drei anderen sitzt ${scale.table}, und alle bekommen dieselben Karten.`,
            '100 ist für faire Spieler unerreichbar, denn sie kennen die Karten der anderen nicht.']),
        bars('Disziplin 1: Punkte je Runde', 'points', 'Mittlerer Vorsprung des eigenen Teams je Runde, umgerechnet auf die Skala.'),
        bars('Disziplin 2: gewonnene Partien', 'won', 'Anteil der gewonnenen Partien bis 1000 Punkte, umgerechnet auf die Skala.'), box];
}

/** Verlauf eines Turniers: gewonnene Partien beider Seiten, aufaddiert. */
function drawCourse(match, labels, id) {
    const block = match.games / match.blocks.length;
    const points = [{ rounds: 0, won: [0, 0] }];
    for (const won of match.blocks) {
        const { rounds, won: [first, second] } = points.at(-1);
        points.push({ rounds: rounds + block, won: [first + block - won, second + won] });
    }
    const line = (i, color) => ({ name: `${labels[i]} (${match.names[i]})`, color, points: points.map((m) => ({ rounds: m.rounds, won: m.won[i] })) });
    drawChart($(id), { title: 'Verlauf des Turniers', unit: 'Siege', wide: true, value: (m) => [m.won], label: (games) => `${number(games)} Partien`,
        text: ['Gewonnene Partien, aufaddiert. Je weiter die Linien auseinanderlaufen, desto größer ist der Vorsprung.'] }, [line(1, '--blue'), line(0, '--orange')]);
}

/** Endbewertung: die Netze allein an Tischen mit ausgelosten Mitspielern. */
function drawFinal() {
    const box = element('div', { class: 'charts' });
    $('endbewertung').replaceChildren(box);
    const best = arena2?.agents.find((a) => a.name === FAVORITE);
    if (!best) {
        box.append(drawText('Ziel', 'Finale KI bewerten'), drawText('Ergebnis', 'Noch keine Messung.'));
        return;
    }
    const agents = arena2.agents.map((a) => ({ ...a, note: '' }));
    const measured = ([value, error], sign = false) => `${sign ? signed(value) : number(value)} ± ${number(1.96 * error)}`;
    const { all, good } = arena2.final;
    const table = element('table');
    table.append(row('th', [['Ausgewertet', 'text'], 'Partien', 'gewonnen', 'Punkte je Runde']),
        ...[['alle Partien', all], ['nur Partien mit guten Mitspielern', good]].map(([title, part]) => row('td', [[title, 'text'], number(part.games),
            `${measured(part.won)} %`, measured(part.points, true)])));
    const scroll = element('div', { class: 'scroll' });
    scroll.append(table);
    const result = element('section', { class: 'chart wide' });
    result.append(element('h2', {}, `${FAVORITE} im Einzelnen`), scroll);
    box.append(drawText('Ziel', ['Finale KI bewerten', `Herausforderer ist ${FAVORITE}, das Netz allein ohne Probespiele. Titelverteidiger ist nnet-316k-v3-avg, das als tichu-316k-v1 am Tisch spielt.`]),
        drawText('Idee & Motivation', ['Im Training spielen immer zwei gleiche Partner gegen zwei gleiche Gegner. Am Tisch sitzt die KI aber neben Fremden. Ein Netz könnte nur deshalb gut sein, weil sein Partner genauso denkt.',
            'Das Netz tritt ohne Probespiele an, weil es am Tisch sofort antwortet. Mit Probespielen wäre es stärker, bräuchte aber auf dem Entwicklungsrechner im Schnitt 1,4 Sekunden je Entscheidung. Auf dem Webspace ist das nicht gemessen.']),
        drawText('Testumgebung', [`Wie in Teil 1: Die KI sitzt allein am Tisch. Partner und beide Gegner werden für jede Partie ausgelost, zu 80 % menschliche Typen, zu 20 % Computerspieler.
            Alle Netze spielen dieselben ${number(arena2.tables)} Tische mit denselben Karten.`]),
        drawAgents(agents, { title: 'Gewonnene Partien', unit: ' %', keep: true, value: (a) => a.won, text: ['Ganze Partien bis 1000 Punkte.'] }),
        drawAgents(agents, { title: 'Punkte je Runde', unit: '', sign: true, keep: true, value: (a) => a.points, text: ['Mittlerer Vorsprung je Runde.'] }),
        result, ...drawDuel(),
        ...(duel2 ? [element('h2', { class: 'step' }, 'Turnier mit Vorausrechnen'), drawText('Idee & Motivation', [
            `Der Anwärter ist das stärkste Netz. Lohnt es sich, wenn er am Tisch zusätzlich vorausrechnet? ${duel2.names[1]} ist derselbe Anwärter mit höchstens 30 Probespielen je Zug.`,
            'Mehr Probespiele wären stärker, am Tisch aber zu langsam.']), ...drawTournament(duel2, ['Netz allein', 'Probespieler'], 'verlauf2'),
            ...(duel2.criteria ? [drawBehavior(duel2, ['Netz allein', 'Probespieler'], ['Ob das Unübliche dem Probespieler schadet, ist nicht gemessen (–).'])] : [])] : []),
        ...(scale ? drawScale() : []),
        drawText('Fazit', [`${FAVORITE} gewinnt ${number(best.won[0])} % der Partien, ${measured(best.gain)} Prozentpunkte mehr als nnet-316k-v3-avg, die KI am Tisch.
            Gegenüber nnet-316k-v6-avg sind es 2,0 ± 0,7 Prozentpunkte.`,
        ...(duel ? [`Auch im Turnier schlägt es den Titelverteidiger klar: Es gewinnt ${measured(duel.won)} % von ${number(duel.games)} Partien.`] : []),
        'Der Vorsprung zeigt sich also auch neben fremden Mitspielern, nicht nur im Spiel gegen andere Netze.',
        'Etwas weniger menschlich: Wo sich gute Menschen einig sind, liegt sein Fehler bei 0,053, bei der KI am Tisch bei 0,042.',
        'Dafür schadet ihm nur noch ein unübliches Verhalten nachweislich: sich einen Rang zu wünschen, den es selbst noch hat. Das tut es seltener als die KI am Tisch und seltener als Menschen. Es kostet etwa 0,2 Punkte je Spieler und Runde.',
        'Der KI am Tisch schaden drei: dieser Wunsch, den Hund zu behalten, obwohl der Partner Tichu hat, und den Phönix einzeln auf eine kleine Karte zu spielen. Den Hund behält der Anwärter nur noch in 18 % der Fälle, die KI am Tisch in 34 %, Menschen in 37 %.',
        ...(duel2 ? [`Vorausrechnen macht das Netz noch stärker: Mit höchstens 30 Probespielen je Zug gewinnt es ${measured(duel2.won)} % von ${number(duel2.games)} Partien gegen sich selbst ohne Probespiele.`] : []),
        ...(duel2?.criteria ? [`Der Probespieler spielt noch etwas weniger menschlich: Sein Fehler liegt bei ${number(duel2.criteria[duel2.names[1]].error[0], 3)}.`] : []),
        'Vorbehalt: Die menschlichen Typen sind keine echten Menschen, sondern Abwandlungen des Menschenkenners.',
        ['Sieger der Endbewertung: ', FAVORITE, '. Es spielt als tichu-316k-v2 mit, der Probespieler als tichu-316k-v3. Welche KI am Tisch sitzt, lässt sich in den Optionen wählen.']]));
    if (duel) {
        drawCourse(duel, ['Titelverteidiger', 'Anwärter'], 'verlauf');
    }
    if (duel2) {
        drawCourse(duel2, ['Netz allein', 'Probespieler'], 'verlauf2');
    }
}

/** Destillation, erst geplant. */
function drawDistillation() {
    const box = element('div', { class: 'charts' });
    box.append(drawText('Ziel', 'Netz verkleinern: Ein kleineres Netz lernt, die Bewertungen des großen nachzuahmen'),
        drawText('Idee & Motivation', 'Ein großes Netz könnte stärker spielen, wäre am Tisch aber zu langsam. Ein kleines könnte seine Noten lernen und fast so gut spielen, nur schneller.'),
        drawText('Stand', ['Vorerst nicht nötig, kein Training.',
            'Es gibt kein größeres Netz, das klar besser spielt. Von den größeren Netzen aus Generation 5 lag nur das mit Notizzettel knapp vorn, und das Netz aus Generation 7 ist genauso groß und schnell wie das am Tisch.',
            'Wieder interessant wird die Idee mit einem viel größeren Netz, oder wenn ein kleineres am Tisch mehr Probespiele in derselben Zeit schaffen soll.']));
    $('destillation').replaceChildren(box);
}

showTraining(GENERATIONS, 'nnet-316k-v3-avg', [{ id: 'endbewertung', title: 'Endbewertung', draw: drawFinal }, { id: 'destillation', title: 'Destillation', draw: drawDistillation }], 'generation-5');
</script>
</body>
</html>
