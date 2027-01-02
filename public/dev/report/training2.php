<?php

/**
 * Teil 2 der Trainingsgeschichte: Das Netz bekommt bessere Lehrer, bis zu tichu-316k-v2 (Generation 5 bis 7 und Endbewertung).
 * Aufbau und Bedienung wie bei Teil 1, siehe training.php.
 */

require __DIR__ . '/training_data.php';
?>
<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tichu-KI: Training, Teil 2: Das Netz bekommt bessere Lehrer</title>
<link rel="stylesheet" href="report.css">
<link rel="stylesheet" href="training.css?<?= filemtime(__DIR__ . '/training.css') ?>">
</head>
<body>
<main>
    <header>
        <h1>Training, Teil 2: Das Netz bekommt bessere Lehrer</h1>
        <span id="state"></span>
        <a href="training.php">Teil 1</a>
        <a href="training3.php">Teil 3</a>
        <a href="./">Übersicht</a>
    </header>
    <div class="tabs"></div>
</main>
<script type="module">
import { $, arena2, drawAgents, drawBehavior, drawCourse, drawText, drawTournament, duel, element, number, row, showTraining, signed } from './training.js';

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
                conclusion: ['Alle Karten zu kennen hilft deutlich: Der Schummler ohne Üben (cheater-402k-v3a) gewinnt am Ende 73,2 % der Partien gegen die Referenz. So stark kann ein Netz dieser Größe etwa werden, wenn es nicht vorausrechnet.',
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
            { title: '6.3) Hilft der Lehrer dem Schüler?', compare: [], names: ['nnet-316k-v5', 'nnet-316k-v6a', 'nnet-316k-v6b', 'nnet-316k-v6c', 'nnet-316k-v6-avg', 'nnet-316k-v6d'],
                motive: ['Jetzt kommt die entscheidende Frage: Wird ein faires Netz durch diesen Lehrer stärker? Zur Kontrolle übt ein zweites Netz genauso lange ohne ihn (nnet-316k-v5).',
                    'Wiederholungen und Mittelwert (nnet-316k-v6b, v6c, v6-avg): Zwei gleiche Läufe liegen durch Zufall bis zu 1,3 Prozentpunkte auseinander. Erst mehrere zeigen, ob der Lehrer wirklich hilft. Im Mittelwert hebt sich zufällig Gelerntes teilweise auf.',
                    'Überwachtes Lernen (nnet-316k-v6d): In den Noten des Lehrers steckt weniger Kartenglück als im Ergebnis einer Runde. Vielleicht reichen sie allein.'],
                dead: [['Der Lehrer ersetzt einen Teil des Lernziels', 'Dasselbe Verfahren wie beim ersten Lehrer, jetzt mit dem starken.', '49,0 und 48,7 % der Partien, die Kontrolle 50,4 %. Der bessere Lehrer allein reicht nicht. Die Lösung: Er benotet alle Züge einer Entscheidung, und das Netz lernt nur die Unterschiede zwischen ihnen.'],
                    ['Fünffaches Gewicht', 'Wenn die Noten des Lehrers helfen, helfen sie vielleicht mit mehr Gewicht noch mehr.', '51,4 % der Partien, nicht mehr als mit einfachem Gewicht.'],
                    ['Kleineres Gewicht (nnet-316k-v6f)', 'Vielleicht zählen die Noten des Lehrers schon zu viel. Hier zählen sie nur 0,3-mal so viel.', '51,7 ± 0,8 % der Partien, kein messbarer Unterschied.'],
                    ['Überwachtes Lernen, Unterschiede zählen mehr (nnet-316k-v6e)', 'Nur die Unterschiede zwischen den Zügen bestimmen die Wahl. Deshalb zählen sie hier fünfmal so viel.', '40,9 ± 0,8 % der Partien, weiterhin viel schwächer als die Referenz.'],
                    ['Neuer Lehrer (nnet-316k-v7a, v7b)', 'Wer nur gute Züge sieht, kann schlechte kaum benoten. Der neue Lehrer teacher-402k-v3 sah deshalb beim Zuschauen 10 statt 2 % zufällige Züge.', 'Im Selbstspiel (v7a) 51,8 ± 0,8 %, kaum anders als mit dem alten Lehrer. Beim überwachten Lernen (v7b) 39,6 ± 0,8 %.']],
                control: 'nnet-316k-v5',
                info: ['Wie die Schüler lernen', ['Selbstspiel mit Lehrer (nnet-316k-v6a, v6b, v6c): Das Netz spielt gegen sich selbst und lernt wie bisher aus dem Ergebnis der Runde. Dazu benotet der Lehrer alle Züge einer Entscheidung, und das Netz lernt, welcher besser ist.',
                    'Überwachtes Lernen (nnet-316k-v6d): Es zählen nur die Noten des Lehrers, nicht das Ergebnis der Runde. Die Entscheidungen stammen je zur Hälfte aus 900.000 Runden der Brettspielwelt und aus dem Selbstspiel der Referenz. Die X-Achse zählt hier Runden aus beiden Quellen.']],
                conclusion: ['Im Selbstspiel hilft der Lehrer ein wenig: Die drei gleich trainierten Netze gewinnen im Schnitt 52,0 ± 0,5 % der Partien, die Kontrolle ohne Lehrer 50,4 ± 0,8 %. Am stärksten ist ihr Mittelwert nnet-316k-v6-avg mit 52,7 ± 0,8 %.',
                    'Das überwachte Lernen hilft nicht: nnet-316k-v6d gewinnt nach 1,44 Mio. Runden nur 37,6 ± 0,8 % der Partien. Nach 800.000 Runden waren es 36,9 %, mehr Training bringt also nichts.',
                    'Ausgewählt wird der Mittelwert: Er gewinnt am häufigsten, und kein unübliches Verhalten schadet ihm nachweislich.',
                    ['Ausgewähltes Netz: ', 'nnet-316k-v6-avg']] },
        ],
        text: ['6.1) Schummler trainieren, ein Netz, das alle Karten sieht, und mit der Referenz vergleichen.',
            '6.2) Aus dem Schummler den Lehrer machen: Er lernt Situationen zu bewerten, in denen danach ein faires Netz weiterspielt.',
            '6.3) Die Referenz spielt gegen sich selbst weiter, der Lehrer bewertet die Situationen.',
            'Gewinner ist das stärkere der beiden fairen Netze, mit oder ohne Lehrer. Es wird in Generation 7 eingesetzt.'] },
    { title: 'Generation 7', number: '7', goal: 'Vom Hellseher lernen', opponent: 'nnet-316k-v6-avg (ausgewähltes Netz der 6. Generation)', short: 'Referenz', key: 'match', steps: [
            { title: '7.1) Hellseher', untrained: true, compare: [], names: ['oracle-402k-v1'],
                motive: ['Wie viel wäre möglich, wenn man alle Karten kennt und jeden Zug durchrechnet? Der Schummler entscheidet noch nach Gefühl, der Hellseher prüft nach. Näher kommen wir an perfektes Spiel nicht heran.',
                    'Ein Probespiel heißt: einen Zug ausprobieren und die Runde virtuell zu Ende spielen. Der Hellseher braucht nur eines je Zug, weil nichts geraten werden muss. Deshalb ist er auch als Lehrer interessant: Seine Urteile sind billig und genau (7.2).'],
                info: ['Wie der Hellseher entscheidet', ['Er kennt alle Karten. Er probiert jeden möglichen Zug einmal mit den echten Karten aus und nimmt den besten. Es sitzt immer nur ein Hellseher am Tisch.',
                    'In den Probespielen spielt auf seinem Platz der Schummler (cheater-402k-v3a), auf den anderen das Netz, das dort wirklich sitzt.']],
                conclusion: ['Der Hellseher gewinnt 234,3 ± 3,7 Punkte je Runde. Der Schummler kommt mit denselben Karten auf 41,5 ± 4,4 Punkte. Dabei entscheidet der Hellseher nur etwa 1,3-mal je Runde anders als er.',
                    'Neben der KI am Tisch ist es genauso: 237,7 ± 5,3 Punkte.',
                    'Probiert er auch den nächsten eigenen Zug durch, liegt er in einer Stichprobe von 600 Runden 237 ± 12 statt 197 ± 5 Punkte vor dem Schummler.',
                    'Er läuft außer Konkurrenz und zeigt, wie viel mit perfektem Wissen möglich ist.'] },
            { title: '7.2) Lernen vom Hellseher', compare: ['nnet-316k-v6-avg'], names: ['nnet-316k-v7c', 'nnet-316k-v7h', 'nnet-316k-v7i', 'nnet-316k-v7-avg'], short: 'nnet-316k-v3-avg',
                motive: ['Am Tisch kostet Vorausrechnen zu viel Zeit. Im Training nicht. Das Netz soll deshalb aus Probespielen lernen und am Tisch trotzdem sofort antworten.',
                    'Derselbe Zug wird mit denselben Karten verglichen. So fällt das Kartenglück weg, und übrig bleibt, welcher Zug besser war.',
                    'Lehrer ist der Hellseher (nnet-316k-v7c): Er kennt die echten Karten und sieht damit mehr als der Schüler. Kann der Schüler trotzdem von ihm lernen?',
                    'Mittelwert (nnet-316k-v7-avg): In den Generationen 4 und 6 war der Mittelwert das beste Netz.'],
                dead: [['Zweite Stufe (nnet-316k-v7e, v7f)', 'Wenn das Netz durch Probespiele besser wird, werden es auch die Probespiele. Deshalb beginnen beide bei nnet-316k-v7c, v7f übt auch Wunsch und Drache.', '55,8 und 56,9 ± 0,8 % der Partien, direkt gegeneinander gleich stark. Kein messbarer Gewinn, und beide spielen weniger menschlich (Fehler 0,064).'],
                    ['Stärker und länger lernen (nnet-316k-v7g)', 'Vielleicht ist das Netz nach 120.000 Runden noch nicht fertig. Deshalb dreifache Lernrate und doppelt so viele Runden.', '56,5 ± 0,8 % der Partien, nicht messbar mehr.'],
                    ['Mittelwert aus fünf Netzen (nnet-316k-v7-avg5)', 'Mit zwei weiteren Wiederholungen (v7j, v7k: 56,1 und 56,3 %) hebt sich vielleicht noch mehr Zufall auf.', 'Direkt gegen nnet-316k-v7-avg 50,6 ± 0,6 %, höchstens minimal stärker. Ihm schadet aber nachweislich, dass er sich manchmal einen Rang wünscht, den er selbst noch hat.']],
                info: ['Wie die Schüler lernen', ['Schüler ist nnet-316k-v6-avg. Es spielt gegen sich selbst. Bei einem Teil der Züge werden bis zu sechs Möglichkeiten virtuell zu Ende gespielt, und das Netz lernt, welche besser war.',
                    'Lehrer Hellseher (nnet-316k-v7c): Die Probespiele benutzen die echten Karten. Auf dem eigenen Platz spielt dabei das Netz weiter, nicht der Schummler. Sonst lernte es Züge, die nur mit Blick in die Karten funktionieren.',
                    'Schupfen, großes Tichu und Bomben außer der Reihe werden nicht geübt, Wunsch und Verschenken des Drachens nur bei nnet-316k-v7i.',
                    'nnet-316k-v7-avg ist der Mittelwert aus drei Schülern des Hellsehers: nnet-316k-v7c, seiner Wiederholung nnet-316k-v7h und nnet-316k-v7i, das auch Wunsch und Drache übte.',
                    'Kurven und Balken zeigen wie in Generation 6 den Vergleich mit nnet-316k-v3-avg.']],
                conclusion: ['Vom Hellseher zu lernen hilft deutlich: nnet-316k-v7c gewinnt 56,0 ± 0,8 % der Partien gegen nnet-316k-v3-avg. Im direkten Vergleich mit seinem Ausgangsnetz nnet-316k-v6-avg sind es 52,6 ± 0,8 %.',
                    'Es spielt etwas weniger wie Menschen als sein Ausgangsnetz (Fehler 0,056 statt 0,044).',
                    'Das Ergebnis ist wiederholbar: nnet-316k-v7h, trainiert wie nnet-316k-v7c, gewinnt 55,9 ± 0,8 %. Mit Üben von Wunsch und Drachen (nnet-316k-v7i) sind es 57,0 ± 0,8 %.',
                    'Der Mittelwert nnet-316k-v7-avg ist nicht stärker als die einzelnen Netze: 56,3 ± 0,8 %, im direkten Vergleich mit nnet-316k-v7i 50,0 ± 0,6 %. Mit einem Fehler von 0,053 spielt er aber etwa so menschlich wie nnet-316k-v7c, und in dieser Messung (60.000 Runden) schadet ihm kein unübliches Verhalten nachweislich.',
                    'Mehr ist mit dieser Lernmethode vermutlich nicht zu holen: Zweite Stufe, längeres Lernen und ein größerer Mittelwert brachten nichts Messbares (siehe Sackgassen).',
                    ['Ausgewähltes Netz: ', 'nnet-316k-v7-avg']] },
            { title: '7.3) Notizzettel mit besserem Lehrer', compare: ['nnet-426k-v1b'], names: ['nnet-426k-v2a', 'nnet-316k-v8'], control: 'nnet-316k-v8', short: 'nnet-316k-v3-avg',
                motive: ['In 5.1 lag das Netz mit Notizzettel knapp vorn. Weiter trainiert wurde es damals nicht, denn ein einzelner Lauf kann auch Zufall sein. Inzwischen gibt es bessere Lehrer. Zeigt sich der Wert des Zettels mit ihnen deutlicher?',
                    'Lehrer Hellseher (nnet-426k-v2a): Er hat bisher am meisten geholfen (7.2).',
                    'Kontrolle (nnet-316k-v8): Der Hellseher macht jedes Netz stärker. Nur der Vergleich mit einem gleich trainierten Netz ohne Zettel zeigt, was der Zettel bringt.'],
                info: ['Wie die Schüler lernen', ['nnet-426k-v2a und nnet-316k-v8 lernen wie nnet-316k-v7i: 120.000 Runden vom Hellseher, samt Wunsch und Verschenken des Drachens. Sie beginnen bei den beiden Netzen aus 5.1, mit und ohne Zettel.']],
                dead: [['Überwachtes Lernen (nnet-426k-v2b)', 'In 6.3 half es nicht. Vielleicht fehlte dem Netz Wissen, um die Noten des Lehrers zu verstehen. Der Zettel liefert einen Teil davon. 1,44 Mio. Runden, nur aus den Noten von teacher-402k-v2.', '37,5 ± 0,8 % der Partien. Direkt gegen nnet-316k-v6d, das ohne Zettel genauso lernte, 49,7 ± 0,8 %, also Gleichstand.']],
                conclusion: ['Mit dem Hellseher wird das Netz mit Notizzettel klar stärker: nnet-426k-v2a gewinnt 55,7 ± 0,8 % der Partien. Das ist aber nicht mehr als bei den Netzen ohne Zettel aus 7.2 (55,9 bis 57,0 %). Direkt gegen das ausgewählte Netz nnet-316k-v7-avg sind es 49,8 ± 0,8 %, also Gleichstand.',
                    'Den Ausschlag gibt die Kontrolle nnet-316k-v8, die ohne Zettel genauso lernte: Gegen sie gewinnt nnet-426k-v2a 51,0 ± 0,8 % der Partien und 1,4 ± 2,4 Punkte je Runde. Der Zettel hilft also höchstens ein wenig.',
                    'Ausgewählt bleibt deshalb nnet-316k-v7-avg: Es ist genauso stark und braucht keinen Zettel.'] },
        ],
        text: ['7.1) Hellseher: Er kennt alle Karten und spielt jeden möglichen Zug virtuell zu Ende. Wie viel ist mit perfektem Wissen möglich?',
            '7.2) Der Hellseher wird Lehrer für das ausgewählte Netz der 6. Generation.',
            '7.3) Das Netz mit Notizzettel aus Generation 5 lernt vom besten Lehrer.',
            'Ausgewählt wird das stärkste faire Netz, wenn es menschlich spielt. Der Hellseher läuft außer Konkurrenz.'] },
];

/** Ausgewähltes Netz der 7. Generation */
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

/** Endbewertung: die Netze allein an Tischen mit ausgelosten Mitspielern. */
function drawFinal() {
    const box = element('div', { class: 'charts' });
    $('endbewertung').replaceChildren(box);
    const best = arena2?.agents.find((a) => a.name === FAVORITE);
    if (!best) {
        box.append(drawText('Ziel', 'Finale KI bewerten'), drawText('Ergebnis', 'Noch keine Messung.'));
        return;
    }
    const roles = { 'nnet-316k-v3-avg': 'Titelverteidiger', [FAVORITE]: 'Anwärter' };
    const agents = arena2.agents.filter((a) => roles[a.name]).map((a) => ({ ...a, name: roles[a.name], note: a.name }));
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
    box.append(drawText('Ziel', ['Finale KI bewerten', `Herausforderer ist ${FAVORITE}. Titelverteidiger ist nnet-316k-v3-avg, das als tichu-316k-v1 am Tisch spielt.`]),
        drawText('Idee & Motivation', ['Im Training spielen immer zwei gleiche Partner gegen zwei gleiche Gegner. Am Tisch sitzt die KI aber neben Fremden. Ein Netz könnte nur deshalb gut sein, weil sein Partner genauso denkt.']),
        drawText('Testumgebung', [`Wie in Teil 1: Die KI sitzt allein am Tisch. Partner und beide Gegner werden für jede Partie ausgelost, zu 80 % menschliche Typen, zu 20 % Computerspieler.
            Alle Netze spielen dieselben ${number(arena2.tables)} Tische mit denselben Karten.`]),
        drawAgents(agents, { title: 'Gewonnene Partien', unit: ' %', keep: true, value: (a) => a.won, text: ['Ganze Partien bis 1000 Punkte.'] }),
        drawAgents(agents, { title: 'Punkte je Runde', unit: '', sign: true, keep: true, value: (a) => a.points, text: ['Mittlerer Vorsprung je Runde.'] }),
        result, ...drawDuel(),
        drawText('Fazit', [`${FAVORITE} gewinnt ${number(best.won[0])} % der Partien, ${measured(best.gain)} Prozentpunkte mehr als nnet-316k-v3-avg, die KI am Tisch.`,
        ...(duel ? [`Auch im Turnier schlägt es den Titelverteidiger klar: Es gewinnt ${measured(duel.won)} % von ${number(duel.games)} Partien.`] : []),
        'Der Vorsprung zeigt sich also auch neben fremden Mitspielern, nicht nur im Spiel gegen andere Netze.',
        'Etwas weniger menschlich: Wo sich gute Menschen einig sind, liegt sein Fehler bei 0,053, bei der KI am Tisch bei 0,042.',
        'Dafür schadet ihm nur noch ein unübliches Verhalten nachweislich: sich einen Rang zu wünschen, den es selbst noch hat. Das tut es seltener als die KI am Tisch und seltener als Menschen. Es kostet etwa 0,2 Punkte je Spieler und Runde.',
        'Der KI am Tisch schaden drei: dieser Wunsch, den Hund zu behalten, obwohl der Partner Tichu hat, und den Phönix einzeln auf eine kleine Karte zu spielen. Den Hund behält der Anwärter nur noch in 18 % der Fälle, die KI am Tisch in 34 %, Menschen in 37 %.',
        'Vorbehalt: Die menschlichen Typen sind keine echten Menschen, sondern Abwandlungen des Menschenkenners.',
        ['Sieger der Endbewertung: ', FAVORITE, '. Es spielt als tichu-316k-v2 mit. Welche KI am Tisch sitzt, lässt sich in den Optionen wählen.']]));
    if (duel) {
        drawCourse(duel, ['Titelverteidiger', 'Anwärter'], 'verlauf');
    }
}

showTraining(GENERATIONS, 'nnet-316k-v3-avg', [{ id: 'endbewertung', title: 'Endbewertung', draw: drawFinal }], 'generation-5');
</script>
</body>
</html>
