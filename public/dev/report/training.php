<?php

/**
 * Teil 1 der Trainingsgeschichte: vom ersten Netz bis zu tichu-316k-v1 (Generation 1 bis 4 und Endbewertung). Solange ein
 * Training rechnet, wachsen die Kurven mit. Gestartet, fortgesetzt und angehalten wird es nur auf der Kommandozeile
 * (ai/training/train.py).
 */

require __DIR__ . '/training_data.php';
?>
<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tichu-KI: Training, Teil 1: Vom ersten Netz zu tichu-316k-v1</title>
<link rel="stylesheet" href="report.css">
<link rel="stylesheet" href="training.css?<?= filemtime(__DIR__ . '/training.css') ?>">
</head>
<body>
<main>
    <header>
        <h1>Training, Teil 1: Vom ersten Netz zu tichu-316k-v1</h1>
        <span id="state"></span>
        <a href="training2.php">Teil 2</a>
        <a href="./">Übersicht</a>
    </header>
    <div class="tabs"></div>
</main>
<script type="module">
import { $, arena, drawAgents, drawCriteria, drawText, element, number, paragraphs, row, showTraining, signed } from './training.js';

/** Erklärt die roten Zahlen der Netze, die über Bomben noch selbst entscheiden und es schlecht machen. */
const BOMBS = `Bombe außer der Reihe: Die roten Zahlen zeigen einen echten Fehler. Netze mit roter Zahl werfen fast jede Bombe sofort, auch auf Stiche mit wenigen Punkten oder
    auf den Stich des Partners. Später fehlt die Bombe. Die Zahl zeigt, wie viele Punkte je Runde das kostet.`;

/** Aufbau: siehe training.js */
const GENERATIONS = [
    { title: 'Generation 1', number: '1', goal: 'ML-Ansätze vergleichen: Regelbasiert vs. Neuronales Netz', opponent: 'heuristik-v1', parts: [
        { title: '1.1) Agenten trainieren und bewerten', number: '1.1', key: 'heuristic', short: 'heuristik-v1', limit: 1e6,
            motive: ['Die ersten Computerspieler folgten festen Regeln. Der heuristik-v1 schätzt nur grob, ob jemand überstechen kann, der statistik-v1 und der statistik-v2 rechnen es genau aus. Stärker machte sie das nicht. Und jede Regel muss sich jemand ausdenken. Deshalb sollte ein neuronales Netz das Spiel selbst lernen.',
                'So entscheidet ein Netz: Es gibt der Spielsituation nach jeder erlaubten Möglichkeit eine Note, die beste gewinnt. Diese Noten lernt es aus den Ergebnissen vieler Runden, meist gegen sich selbst.',
                'Erst nur die Züge (mini-8k-v1, mini-139k-v1): Ansagen, Schupfen, Wunsch und Drachen entschied weiter der heuristik-v1. Die Lernkurve wurde bald flach.',
                'Dann alle Entscheidungen (zero-selfplay-144k-v1): Ein Netz für alles sollte diese Grenze aufheben.',
                'Dann Vorwissen (behavior-…): Ansagen, Schupfen und Zusammenspiel findet ein Netz nur durch langes Probieren. Deshalb lernte es zuerst aus rund 1 Mio. Runden guter Spieler der Brettspielwelt und spielte danach gegen sich selbst weiter.',
                'Zuletzt ein größeres Netz (279k statt 144k): Es kann mehr Zusammenhänge unterscheiden.'],
            dead: [['Netz schlägt den Zug direkt vor', 'Es gäbe nur eine Rechnung je Entscheidung statt einer je Möglichkeit.', 'Nicht gebaut: Die Zahl der erlaubten Züge schwankt zu stark. Ein Netz, das Situationen benotet, braucht nur einen Ausgang.'],
                ['Ein eigenes Netz je Art der Entscheidung', 'Jedes Netz wäre auf seine Aufgabe spezialisiert.', 'Nicht gebaut: Jedes müsste für sich lernen, was eine starke Hand ist.'],
                ['Vortraining ohne „nicht ansagen“', 'Das Netz lernte Ansagen nur aus Runden, in denen jemand Tichu sagte.', 'Es sagte ständig Tichu an und verlor 110 Punkte je Runde. Seither ist „nicht ansagen“ eine eigene Möglichkeit.'],
                ['Noch breiteres Netz (512 – 256 – 128)', 'Mehr Platz für Zusammenhänge.', 'Es rechnete nur gut ein Drittel so schnell und wurde verworfen.']],
            notes: [BOMBS, `Ein Strich heißt: Darüber entscheidet auch bei diesem Agenten der heuristik-v1.`,
                'mini-8k-v1 fehlt, weil es aus einem ersten Versuch stammt, den das Messprogramm nicht spielen kann.'],
            conclusion: ['Der größte Sprung kam, als ein Netz alle Entscheidungen übernahm: Gegen den heuristik-v1 stieg der Vorsprung von 31 auf 62 Punkte je Runde.',
                'Vorwissen von Menschen hilft vor allem am Anfang. Nach 40.000 Runden lag das Netz damit 44 Punkte vor dem heuristik-v1, ohne Vorwissen 18 Punkte zurück. Das Selbstspiel überholt die Menschen danach.',
                ['Generation 1.1 zeigt, dass ', 'behavior-selfplay-144k', ' und ', 'behavior-selfplay-279k', ' die stärksten Netze sind.'],
                'Beide werden in Generation 1.2 weitertrainiert.'] },
        { title: '1.2) Stärkstes Netz auswählen', number: '1.2', key: 'heuristic', short: 'heuristik-v1', from: 1e6, notes: [BOMBS],
            motive: ['Die Lernkurven stiegen am Ende von 1.1 noch. Beide Netze lernten deshalb länger weiter, mit kleineren Lernschritten. Denn das Ergebnis einer Runde hängt stark vom Kartenglück ab, und kleine Schritte mitteln diesen Zufall besser heraus.',
                'Offen war auch, ob das größere Netz wirklich nicht mehr kann oder nur länger braucht.'],
            duel: { games: 6000, won: { 'behavior-selfplay-144k-v2': [50.4, 0.6], 'behavior-selfplay-279k-v2': [49.6, 0.6] } },
            conclusion: ['Länger lernen mit kleineren Schritten half deutlich: behavior-selfplay-144k-v2 gewann 65 % der Partien gegen seinen eigenen früheren Stand.',
                'Auch das weitere Training ergab keinen klaren Sieger. Beide Kandidaten sind derzeit gleich stark.',
                ['Die Wahl geht an das größere Netz, ', 'behavior-selfplay-279k-v2', `, weil es mehr Reserven für die zusätzlichen Eingaben und das weitere Training der nächsten Generationen hat.
                    Das ist nur eine begründete Annahme, keine Messung. Der Preis für das größere Netz ist die Rechenzeit, 5 statt 3 Stunden für gleich viele Runden.
                    Am Ende lässt sich das Netz bei Bedarf verkleinern (Destillation): Ein kleineres Netz lernt dann, die Bewertungen des großen nachzuahmen.`]] },
    ] },
    { title: 'Generation 2', number: '2', goal: 'Eingabe erweitern: a) Farbbomben erkennen, b) Spielstand zu Beginn der Runde', key: 'match', opponent: 'behavior-selfplay-279k-v2 (aus Generation 1.2)', short: 'Referenz', from: 4.5e6,
        motive: ['Mehr Rechenzeit allein brachte kaum noch etwas. Vielleicht fehlte dem Netz Wissen.',
            'Farbbomben: Das Netz erkannte sie nicht, solange sie auf der Hand waren. Beim Schupfen zerriss es mehr als die Hälfte davon, oft ohne Not.',
            'Spielstand: Es wusste nicht, wie es in der Partie steht, und lernte, viele Punkte zu holen. Am Tisch zählt aber, wer die Partie gewinnt. Wer weit zurückliegt, muss mehr wagen.'],
        dead: [['Neue Eingaben mit großen Lernschritten üben', 'Die neuen Netze begannen wieder mit großen Schritten, um schnell zu lernen.', 'Nach 400.000 Runden waren alle drei schwächer als vorher (42 bis 44 % gewonnene Partien), auch das ohne neue Eingaben. Die großen Schritte hatten den Feinschliff zerstört. Mit immer kleineren Schritten holten sie auf, seither endet jedes Training so.'],
            ['Bomben nur bei klarem Vorteil werfen', 'Das Netz warf fast jede Bombe sofort. Es sollte sie nur noch werfen, wenn es sich davon mindestens 10, 40, 80 oder 200 Punkte verspricht.', 'Je seltener es bombte, desto besser. Am besten war die einfache Regel des heuristik-v1, sie entschied bis Generation 3.3 über Bomben außer der Reihe. Dort wurde die Ursache gefunden.']],
        sameBombs: true, notes: ['Bomben außer der Reihe fehlen hier, weil darüber bei allen Netzen die Referenz entscheidet.'],
        conclusion: [`Keins der drei Netze ist stärker als die Referenz: Sie gewinnen 49 bis 50 % der Partien.
                Die neuen Eingaben bringen also noch keinen messbaren Gewinn.`,
            ['Weiter geht es mit ', 'behavior-selfplay-290k-v1', '. Es kennt den Spielstand und lernt, Partien zu gewinnen statt Punkte zu sammeln, und darauf kommt es am Tisch an.']] },
    { title: 'Generation 3', number: '3', goal: 'Lernverfahren verbessern', key: 'match', opponent: 'behavior-selfplay-279k-v2 (aus Generation 1.2)', short: 'Referenz',
        text: [`Neu ist das Lernverfahren (TD-Lernen): Das Netz lernt nicht nur aus dem Rundenergebnis, sondern auch aus seinen eigenen späteren
                Bewertungen.`,
            'Neu ist auch eine qualitative Bewertung des Netzes (siehe 3.3 und 3.8).',
            'Neu ist ebenfalls der Menschenkenner (siehe 3.4).',
            `Jeder Schritt dreht an einer Einstellung. Die Netze der Schritte 3.1 und 3.2 starten alle bei behavior-selfplay-290k-v1, ab Schritt 3.3 wird immer der Kandidat
                des vorigen Schritts weitertrainiert.`],
        steps: [
            { title: '3.1) Wie viel Prozent des Lernziels zurückreichen?', from: 5.5e6, compare: ['behavior-selfplay-290k-v1'],
                motive: ['Mehr Runden und mehr Wissen hatten nichts mehr gebracht. Deshalb kam das Lernverfahren an die Reihe.',
                    'Bisher bekam jede Entscheidung das Ergebnis der ganzen Runde als Lernziel. Darin steckt viel Glück: Auch ein guter Zug kann in einer verlorenen Runde vorkommen. Beim TD-Lernen zählt ein Teil des Ergebnisses, den Rest ersetzt das Netz durch seine eigenen Noten für die späteren Situationen. Das Lernziel schwankt dann viel weniger.',
                    'Offen war, wie viel vom echten Ergebnis übrig bleiben soll.'],
                dead: [['Zwei feste Regeln für den Umgang mit Tichu', 'Das Netz machte zwei Fehler, die Mitspieler ärgern: Ein Partner mit großem Tichu bekam manchmal keine Topkarte, und der Drachen-Stich ging oft an den Gegner mit Tichu. Zwei Regeln im Code sollten das verbieten.', 'Kein messbarer Gewinn (+0,3 ± 0,5 Punkte je Runde). Die Regeln sind wieder entfernt: Die KI soll so etwas selbst lernen. Das gelang in 3.3.']],
                names: ['nnet-290k-v1a', 'nnet-290k-v1b', 'nnet-290k-v1c', 'nnet-290k-v1d'],
                conclusion: [`TD-Lernen hilft: Alle drei Netze sind stärker als nnet-290k-v1a, das ohne TD-Lernen gleich lange weiterlernte.
                    Zwischen 80, 50 und 20 % ist kein Unterschied nachweisbar. Übernommen wird der mittlere Wert.`, ['Ausgewähltes Netz: ', 'nnet-290k-v1c']] },
            { title: '3.2) Wie viele zufällige Züge?', from: 5.5e6, compare: ['nnet-290k-v1c'],
                motive: ['Beim Üben spielt das Netz manchmal absichtlich einen zufälligen Zug, um Neues zu entdecken. Zu viel davon könnte schaden: Es gewöhnt sich dann an Patzer, die am Tisch niemand macht.',
                    'Die Vergleichsläufe waren kurz. Der lange Lauf danach sollte zeigen, ob sich mehr Runden mit dem neuen Lernverfahren wieder lohnen.'],
                dead: [['Feste Regel, die Farbbomben schont', 'Waren zwei Züge bis auf die Farben gleich, wählte das Programm den, der die bessere Farbbombe übrig lässt.', 'Ohne die Regel spielt das Netz genauso gut. Es kennt Farbbomben seit Generation 2 selbst, die Regel ist entfernt.']],
                names: ['nnet-290k-v1e', 'nnet-290k-v1f'],
                conclusion: [`Weniger zufällige Züge helfen: Nach 5,91 Mio. Runden gewannen die Netze mit 2 und 0,5 % etwas öfter als das mit 5 %.
                    Danach lernten diese beiden 3 Mio. Runden weiter und wurden noch einmal deutlich stärker.`,
                    `Zwischen 2 und 0,5 % ist gegen die Referenz kein Unterschied nachweisbar. Direkt gegeneinander gewinnt nnet-290k-v1f etwas öfter (51,7 zu 48,3 %), holt
                    aber nicht mehr Punkte. Es bleibt bei 2 %, damit das Netz weiter Neues ausprobiert.`, ['Ausgewähltes Netz: ', 'nnet-290k-v1e']] },
            { title: '3.3) Wie stark sollen Menschen mitlehren?', from: 8.9e6, compare: ['nnet-290k-v1e'],
                motive: ['Das Netz hatte im Selbstspiel etwas verlernt. Nach dem Vortraining mit Menschen gab es den Drachen-Stich nur in 12 % der Fälle dem Gegner mit Tichu, nach dem Selbstspiel in 32 %. Gute Menschen tun das in 10 %.',
                    'Solche Situationen sind selten, und ihr Schaden geht im Kartenglück unter. Deshalb sollten gute Menschen dauerhaft Lehrer bleiben: Zu jedem Lernschritt kommen einige ihrer Entscheidungen dazu.',
                    'Auch der Bombenfehler wurde hier behoben. Im Vortraining kamen nur geworfene Bomben vor, nie der Normalfall, dass jemand seine Bombe behält. Seit beides vorkommt, darf das Netz wieder selbst über Bomben entscheiden.'],
                dead: [['Aus dem Vergleich zweier Möglichkeiten lernen', 'Dieselbe Runde wird mit beiden Möglichkeiten zu Ende gespielt, das Netz lernt aus dem Unterschied.', 'Nach 3000 Runden waren die Ergebnisse noch zu ungenau. Zum Prüfen, ob etwas ein Fehler ist, blieb das Verfahren. Die Idee kehrt in Generation 7.3 zurück, dort hilft sie.']],
                info: ['Gezielt üben', [`Vor diesem Schritt wurde gemessen, wo die Netze anders spielen als gute Menschen. In sechs Spielsituationen wählten sie öfter das Unübliche, ohne dass
                    es ihnen nützte. Diese sechs werden ab jetzt gezielt geübt: Aus ihnen stammt die Hälfte der menschlichen Vorbilder, die andere Hälfte ist beliebig.`,
                    'Vorgeschrieben wird dem Netz dabei nichts. Es sieht nur öfter, was Menschen in dieser Lage getan haben.']],
                criteria: [['nnet-290k-v1e', 'nnet-290k-v2c'], ['Vorher', 'Nachher'], `Vorher: das Netz, mit dem dieser Schritt beginnt, noch ohne gezieltes Üben. Nachher: das ausgewählte Netz
                    dieses Schritts, nach 400.000 Runden mit gezieltem Üben.`, ['Die 26 Kriterien sind von Hand formulierte Prüfregeln aus eigener Expertise.'],
                    [`Rot bei Nachher ist nur eine Zeile: Das Netz lässt einem Gegner zu oft einen Stich mit mindestens 20 Punkten. Das tut es jetzt in 50 % der Fälle, vorher in 36 %, Menschen in 39 %. Es kostet
                        im Schnitt rund 4 Punkte.`,
                    `Das ist eine Nebenwirkung des Lernens von Menschen: Ohne menschliche Vorbilder (nnet-290k-v2a) bleibt es bei 36 %, und je mehr Gewicht die Vorbilder haben, desto mehr schadet es.
                        Ab 3.5 ist die Schwäche wieder weg.`]],
                names: ['nnet-290k-v2a', 'nnet-290k-v2b', 'nnet-290k-v2c', 'nnet-290k-v2d'], control: 'nnet-290k-v2a',
                conclusion: [`Menschen als Lehrer machen das Netz viel menschlicher. Mit Gewicht 0,10 ist es auch am stärksten, 0,30 kostet wieder Spielstärke.`,
                    `Hier wurde noch etwas geändert: Die Netze mit Menschen entscheiden selbst über Bomben außer der Reihe, bei der Kontrolle tut es der heuristik-v1. Mit dessen
                    Bomben gewinnt nnet-290k-v2c nur 66,4 statt 69,2 % der Partien, die Kontrolle 64,6 %. Mehr als die Hälfte des Gewinns kommt also von den Bomben.`, ['Bestes Netz: ', 'nnet-290k-v2c']] },
            { title: '3.4) Zählen Menschen mehr, wenn sie sich einig sind?', from: 9.3e6, compare: ['nnet-290k-v2c'],
                motive: ['Seit 3.3 passte das Netz zu oft. Vermutung: Stechen 60 % der Menschen, aber mit verschiedenen Karten, und passen 40 %, dann ist Passen die häufigste einzelne Wahl, und das Netz ahmt sie nach.',
                    'Wo sich Menschen uneins sind, sollen sie deshalb wenig zählen, dort entscheidet das Selbstspiel. Wo sie sich einig sind, sollen sie viel zählen.'],
                dead: [['Erster Versuch mit Einigkeit (nnet-290k-v3c, nnet-290k-v3d)', 'Dasselbe Verfahren mit einfachem und dreifachem Gewicht.', '69,8 und 68,2 % der Partien, die Kontrolle 70,1 %. Dabei fiel ein Fehler auf: Zwei gleichwertige Karten sahen wie Uneinigkeit aus. Danach wurde der Versuch richtig wiederholt (nnet-290k-v3b).'],
                    ['Doppeltes Gewicht (nnet-290k-v3e)', 'Mit richtig geschätzter Einigkeit könnten die Menschen mehr zählen.', '70,0 % der Partien, also kein Gewinn.']],
                info: ['Neu: der Menschenkenner', [`Wie einig sich Menschen sind, schätzt ab jetzt ein eigenes Netz, der Menschenkenner (intern human-290k-v1). Wie behavior-279k-v1
                    wurde das Netz durch überwachtes Lernen aus Partien guter Menschen der Brettspielwelt trainiert, aber mit einem anderen Lernziel.`,
                    `Beide Netze geben einer Spielsituation eine Note. behavior-279k-v1 schätzt, wie die Runde unter der menschlichen Spielweise ausgeht. Beim Menschenkenner zählt nur die
                    Wahl. Seine Note zeigt deshalb, wie viele gute Menschen sich so entscheiden würden.`,
                    `Warum ohne das Rundenergebnis? Wie gut ein Zug ist und wie viele Menschen ihn wählen, sind zwei verschiedene Fragen. Bringen zwei Züge fast gleich viele Punkte, können
                    trotzdem 95 % der Menschen denselben wählen.`,
                    'Ausführlich in docs/NNet.md, Abschnitt „Der Menschenkenner“.']],
                learner: { name: 'human-290k-v1' },
                names: ['nnet-290k-v3a', 'nnet-290k-v3b'], control: 'nnet-290k-v3a',
                conclusion: [`Das ändert wenig: Beide Netze gewinnen gleich oft. Mit Einigkeit holt das Netz etwas mehr Punkte je Runde, dafür ist sein Fehler etwas größer.
                    Den Ausschlag gaben die Punkte.`, ['Ausgewähltes Netz: ', 'nnet-290k-v3b']] },
            { title: '3.5) Wie stark soll das Netz aus eigenen Abweichungen lernen?', from: 9.7e6, compare: ['nnet-290k-v3b'],
                motive: ['Die menschlichen Beispiele stammen aus Runden von Menschen. Das Netz gerät aber auch in Situationen, die dort kaum vorkommen.',
                    'Eine Messung zeigte: Wo sich vermutlich mindestens 90 % der Menschen einig sind, wählt das Netz in 4,4 % der Fälle etwas anderes, und das kostet im Schnitt 16 Punkte. Je einiger die Menschen, desto teurer. Genau aus diesen Fehlern sollte es lernen.'],
                names: ['nnet-290k-v4a', 'nnet-290k-v4b', 'nnet-290k-v4c'], control: 'nnet-290k-v4a',
                conclusion: [`Geübt werden Spielsituationen, in denen das Netz anders wählt als vermutlich mindestens 90 % der guten Menschen. Der Menschenkenner findet sie. Das macht es deutlich menschlicher.
                    Mit Gewicht 0,03 ist es auch am stärksten.`, ['Bestes Netz: ', 'nnet-290k-v4b']] },
            { title: '3.6) Hilft der echte Spielstand beim Lernen von Menschen?', from: 10.1e6, compare: ['nnet-290k-v4b'],
                motive: ['Kurz vor dem Ende einer Partie spielen Menschen anders: Liegen sie weit zurück, sagen sie fast dreimal so oft großes Tichu an wie am Anfang.',
                    'In den menschlichen Beispielen war der Spielstand aber ausgewürfelt. Das Netz lernte von ihnen also, dass er keine Rolle spielt.'],
                learner: { name: 'human-316k-v1', text: [`Warum neu? Der bisherige Menschenkenner lernte mit ausgewürfelten Spielständen. Deshalb wusste er nicht, dass Menschen bei hohem Rückstand mehr
                    riskieren. human-316k-v1 lernt mit dem echten Spielstand und weiß außerdem, welche Schupfkarte von wem kam.`] },
                names: ['nnet-290k-v5a', 'nnet-290k-v5b'], control: 'nnet-290k-v5a',
                conclusion: [`Bisher war der Spielstand in den menschlichen Beispielen ausgewürfelt. Auch der Menschenkenner wurde dafür neu trainiert. Mit dem echten Stand ist das Netz gleich stark und sagt bei hohem Rückstand
                    seltener Tichu an, also etwas mehr wie ein Mensch.`, ['Ausgewähltes Netz: ', 'nnet-290k-v5b']] },
            { title: '3.7) Helfen gleich viele Partien je Vorbild?', from: 10.5e6, compare: ['nnet-290k-v5b'],
                motive: ['Die KI soll nicht den Stil weniger Vielspieler übernehmen und nichts lernen, was bei uns gegen die Regeln verstößt. Die alte Stichprobe war in beiden Punkten schief.'],
                learner: { name: 'human-316k-v2', text: [`Warum neu? In der alten Stichprobe kamen Vielspieler viel häufiger vor als andere: Die 100 häufigsten lieferten 20 % der Beispiele. Außerdem
                    verstießen rund 14 % der Runden gegen unsere Hausregeln. human-316k-v2 lernt aus einer neuen Stichprobe mit höchstens 22 Partien je Vorbild und ohne diese Runden.`] },
                names: ['nnet-290k-v6a', 'nnet-290k-v6b'], control: 'nnet-290k-v6a',
                conclusion: [`Stärker wird das Netz dadurch nicht, die Kontrolle liegt sogar etwas vorn. Direkt gegeneinander sind beide fast gleich stark (50,5 zu 49,5 %).
                    Gewählt wurde die neue Auswahl, weil das Netz daraus nichts mehr lernt, was gegen unsere Hausregeln verstößt.`, ['Ausgewähltes Netz: ', 'nnet-290k-v6b']] },
            { title: '3.8) Hilft es, neue Kriterien gezielt zu üben?', from: 10.9e6, compare: ['nnet-290k-v6b'],
                motive: ['Der Menschenkenner kann Fehler auch suchen: Wo ist er sicher, was Menschen tun würden, und das Netz macht etwas anderes? So fiel zum Beispiel auf, dass das Netz in 23 % der Fälle einem Gegner den Hund gab, obwohl der Partner großes Tichu hatte. Menschen tun das in 2 %.',
                    'Das kostete keine nachweisbaren Punkte, ein menschlicher Partner versteht es aber nicht. Gezieltes Üben sollte es abstellen.'],
                dead: [['Wiederholungen (nnet-290k-v7d, v7e, v7f)', 'Ein einzelner Lauf enthält viel Zufall. Die drei Netze dieses Schritts wurden deshalb noch einmal genauso trainiert.', '74,6, 74,5 und 73,9 % der Partien. Das Ergebnis bestätigt sich: gleich stark, und das Üben wirkt.'],
                    ['Menschen halb oder doppelt so stark (nnet-290k-v7g, v7h)', 'Passt das Gewicht der menschlichen Vorbilder noch?', 'Halb: 74,3 % der Partien, etwas weniger menschlich. Doppelt: 72,7 %, menschlicher, aber eher schwächer. Es bleibt beim alten Gewicht.'],
                    ['Eigene Fehler weniger oder mehr (nnet-290k-v7i, v7j)', 'Dasselbe für das Lernen aus eigenen Abweichungen.', 'Weniger: 74,6 %, mehr: 73,3 % der Partien. Auch hier bleibt es beim alten Gewicht.'],
                    ['Doppeltes Gewicht und viel Üben (nnet-290k-v7k, v7l)', 'Beides zusammen sollte das menschlichste Netz ergeben.', 'Das gelang (Fehler 0,049), aber mit 73,1 und 73,5 % der Partien eher schwächer.']],
                info: ['Drei neue Kriterien', [`Aus den Abweichungen, die der Menschenkenner findet, und aus eigener Spielerfahrung entstanden neue Kriterien. Drei davon übt nnet-290k-v7b zusätzlich:
                    auf einer Einzelkarte des Partners keine lose Karte loswerden, einem Gegner den Hund geben, wenn der Partner großes Tichu hat, und dem Partner Drache oder Phönix geben,
                    wenn der linke Gegner großes Tichu hat.`]],
                criteria: [['nnet-290k-v6b', 'nnet-290k-v7b'], ['Vorher', 'Nachher'], `Vorher: das Netz, mit dem dieser Schritt beginnt; es hat sechs Kriterien geübt. Nachher: das ausgewählte Netz
                    dieses Schritts, nach 400.000 Runden mit drei zusätzlichen. Ein Strich heißt: nicht gemessen.`, [],
                    [`Rot bei Nachher ist keine Zeile mehr: Bei keinem Kriterium ist nachweisbar, dass das Unübliche schadet. Vorher waren es zwei: sich einen Rang wünschen, den man
                        selbst noch hat, und auf einer Einzelkarte des Partners keine lose Karte loswerden.`,
                    'Verschwunden sind beide nicht. Das Netz tut sie fast so oft wie vorher und öfter als Menschen: 23 statt 18 % und 32 statt 23 %. Der Schaden beim Wunsch (−4,2 ± 4,5) ist nur knapp nicht mehr nachweisbar.']],
                learner: { name: 'human-316k-v3', text: [`Warum neu? Runden derselben Partie ähneln sich, denn es sitzen dieselben Spieler am Tisch. human-316k-v3 lernt deshalb aus einzelnen Runden statt aus
                    ganzen Partien, bis zu 256 je Vorbild. Bei gleich vielen Runden sieht es so knapp dreieinhalbmal so viele Partien.`] },
                names: ['nnet-290k-v7a', 'nnet-290k-v7b', 'nnet-290k-v7c'], control: 'nnet-290k-v7a',
                conclusion: [`Alle drei Netze sind gleich stark. Das Üben wirkt aber: Hat der Partner großes Tichu, bekommt ein Gegner den Hund nur noch in weniger als 1 % der Fälle, ohne Üben in
                    20 bis 35 %, bei Menschen in 2,2 %. Viermal so oft üben bringt nicht mehr.`, ['Ausgewähltes Netz: ', 'nnet-290k-v7b']] },
        ],
        way: ['behavior-selfplay-290k-v1', 'nnet-290k-v1c', 'nnet-290k-v1e', 'nnet-290k-v2c', 'nnet-290k-v3b', 'nnet-290k-v4b', 'nnet-290k-v5b',
            'nnet-290k-v6b', 'nnet-290k-v7b'],
        conclusion: [`Vom Ausgangsnetz bis nnet-290k-v7b stieg der Anteil gewonnener Partien gegen die Referenz von 53 auf 74 %. Den größten Sprung brachte das TD-Lernen mit langem Training,
                danach die Menschen als Lehrer zusammen mit den eigenen Bombenentscheidungen.`,
            'Die Schritte 3.4 sowie 3.6 bis 3.8 machten das Netz nicht messbar stärker. Sie sollten vor allem dafür sorgen, dass es menschlicher spielt.',
            ['Ausgewähltes Netz: ', 'nnet-290k-v7b']] },
    { title: 'Generation 4', number: '4', goal: 'Wissen, welche Schupfkarte von wem kam', key: 'match',
        opponent: 'behavior-selfplay-279k-v2 (aus Generation 1.2)', short: 'Referenz',
        text: [`Generation 4 beginnt mit dem ausgewählten Netz von Generation 3, nnet-290k-v7b.`,
            `Neu ist das Mitteln: Für jeden gelernten Wert wird der Durchschnitt aus mehreren Netzen genommen, die vom selben Netz aus
                weitergelernt haben.`,
            'Die Kriterien aus Generation 3 (siehe dort 3.3 und 3.8) werden weiter gezielt geübt, neue kommen nicht dazu.'],
        steps: [
            { title: '4.1) Hilft es zu wissen, welche Schupfkarte von wem kam?', from: 11.3e6, compare: ['nnet-290k-v7b'],
                motive: ['Wer mir welche Karte geschupft hat, verrät etwas über seine Hand. Gute Spieler nutzen das, zum Beispiel beim Wunsch. Das Netz kannte bisher nur die Karten, nicht den Absender.',
                    'Außerdem lernten die Netze in Generation 3 zuletzt immer nur 400.000 Runden weiter. Hier sind es 1,5 Mio., um zu sehen, ob noch mehr möglich ist.'],
                names: ['nnet-290k-v8', 'nnet-316k-v1', 'nnet-316k-v1-avg'], control: 'nnet-290k-v8',
                conclusion: [`nnet-290k-v8 ist die Kontrolle ohne Schupf-Wissen. Das längere Training hilft: Beide Netze lernten 1,5 Mio. Runden weiter und sind stärker und menschlicher als nnet-290k-v7b.`,
                    `Das Schupf-Wissen selbst macht die KI nicht messbar stärker, direkt gegeneinander steht es 49,6 zu 50,4 %. Menschen nutzen es, aber fast nur bei knappen
                    Entscheidungen: Vertauscht man beim Menschenkenner, von wem die Karten kamen, wählt er beim Wunsch in 9 % der Fälle anders, beim kleinen Tichu in 2 %, und wo sich
                    mindestens 90 % der Menschen einig sind, fast nie.`,
                    `Der Mittelwert aus beiden Netzen kostet kein Training, ist nirgends schlechter und hat den kleinsten Fehler. Das Schupf-Wissen bleibt darin erhalten.`,
                    ['Ausgewähltes Netz: ', 'nnet-316k-v1-avg']] },
            { title: '4.2) Hilft es, beim Üben mit dem Menschenkenner am Tisch zu sitzen?', from: 12.8e6, compare: ['nnet-316k-v1-avg'],
                motive: ['Bisher übte das Netz fast nur mit sich selbst. Am Tisch sitzen aber Menschen, und die spielen anders. Der Menschenkenner sollte sie beim Üben vertreten.'],
                info: ['Der Menschenkenner spielt mit', [`Den Menschenkenner gibt es seit Generation 3.4. Bisher half er nur beim Lernen, jetzt sitzt er mit am
                    Übungstisch: Er bewertet jede erlaubte Möglichkeit und nimmt die, die vermutlich die meisten guten Menschen wählen würden. In 30 % der Übungspartien ist er Gegner,
                    in der Hälfte davon auch Partner. Er selbst lernt dabei nichts dazu.`,
                    `Außerdem fällt eines der neun geübten Kriterien weg: dem Partner Drache oder Phönix geben, wenn der linke Gegner großes Tichu hat. Das ist keine Schwäche, denn das Netz
                    holt damit mehr Punkte als mit der üblichen Wahl.`]],
                names: ['nnet-316k-v2a', 'nnet-316k-v2b', 'nnet-316k-v2c', 'nnet-316k-v2-avg'], control: 'nnet-316k-v2a',
                conclusion: [`Nein, das ist nicht messbar: Direkt gegen die Kontrolle nnet-316k-v2a gewinnt nnet-316k-v2b 49,5 % der Partien, und auch gegen den Menschenkenner
                    selbst ist es nicht besser. Bekommen die menschlichen Vorbilder dazu doppeltes Gewicht (nnet-316k-v2c), sinkt der Fehler, aber das Netz verliert öfter gegen den
                    Menschenkenner.`,
                    `Der Mittelwert der drei Netze verbindet beides: Er ist so stark wie die besten und fast so menschlich wie nnet-316k-v2c.`, ['Ausgewähltes Netz: ', 'nnet-316k-v2-avg']] },
            { title: '4.3) Bringen weiteres Training und Mitteln noch etwas?', from: 13.2e6, compare: ['nnet-316k-v2-avg'],
                motive: ['Die letzten Schritte hatten kaum noch etwas verändert. Dieser Versuch sollte klären, ob das Verfahren ausgereizt ist oder nur mehr Training fehlt. Ein zweites Netz gab den Menschen dabei etwas mehr Gewicht.'],
                names: ['nnet-316k-v3a', 'nnet-316k-v3b', 'nnet-316k-v3-avg'],
                conclusion: [`Kaum: Der neue Mittelwert ist so stark und so menschlich wie nnet-316k-v2-avg. Direkt gegeneinander steht es 49,8 zu 50,2 %. Mit diesem Verfahren
                    ist das Netz wohl ausgelernt.`,
                    `Direkt gegen nnet-290k-v7b, das Netz von Generation 3, gewinnt der Mittelwert 53,9 % der Partien.`, ['Ausgewähltes Netz: ', 'nnet-316k-v3-avg']] },
        ],
        way: ['nnet-290k-v7b', 'nnet-316k-v1-avg', 'nnet-316k-v2-avg', 'nnet-316k-v3-avg'],
        criteria: [['nnet-290k-v7b', 'nnet-316k-v3-avg'], ['Vorher', 'Nachher'], `Vorher: das Netz, mit dem Generation 4 beginnt. Nachher: das Netz, mit dem sie endet. Ein Strich heißt: nicht
                gemessen.`, [],
            [`Rot bei Nachher sind drei Zeilen: den Hund behalten, obwohl der Partner Tichu hat, sich einen Rang wünschen, den man selbst noch hat, und auf einer Einzelkarte des Partners keine
                lose Karte loswerden.`,
            `Schlechter geworden ist das Netz dort nicht: Es tut alle drei seltener als vorher (33 statt 38 %, 20 statt 23 %, 29 statt 32 %). Der Schaden je Fall war auch vorher
                schon im Minus und hat sich nicht nachweisbar geändert. Dass die Zeilen erst jetzt rot sind, kann an der genaueren Messung und am Zufall liegen.`,
            `Öfter als vorher gibt das Netz dem Partner Drache oder Phönix, wenn der linke Gegner großes Tichu hat (77 statt 55 %). Das wird seit 4.2 nicht mehr geübt, und es bringt Punkte.`]],
        conclusion: [`Generation 4 ist stärker und menschlicher: Gegen die Referenz stieg der Anteil gewonnener Partien von 74 auf 78 %, gegen den Menschenkenner von 58 auf
                61 %, und der Fehler sank von 0,056 auf 0,042. Direkt gegen nnet-290k-v7b gewinnt das neue Netz 53,9 %.`,
            `Endbewertung an gemischten Tischen: Die KI sitzt allein zwischen drei ausgelosten Mitspielern, meist menschlichen Typen vom Draufgänger bis zum Anfänger. In 16.000 Partien mit
                gleichen Karten gewinnt das neue Netz 60,8 %, nnet-290k-v7b 59,2 % und der heuristik-v2 27,9 %. Der Vorsprung vor nnet-290k-v7b beträgt 1,6 ± 0,8 Prozentpunkte.`,
            `Fast der ganze Gewinn kam schon in Schritt 4.1 durch das längere Üben. Danach änderte sich kaum noch etwas: An den gemischten Tischen sind alle neuen Netze gleich stark, auch
                nnet-290k-v8 ohne Schupf-Wissen. Mehr ist wohl erst mit neuem Wissen zu holen, etwa über den Verlauf der Runde.`,
            ['Endgewinner: ', 'nnet-316k-v3-avg', '. Dieses Netz zieht als ', 'tichu-316k-v1', ' an den Tisch und wird damit produktiv.']] },
];

/** Der Endgewinner heißt erst am Tisch tichu-…; run: sein Name im Training. */
const WINNER = { name: 'tichu-316k-v1', run: 'nnet-316k-v3-avg' };

/** Netz am Tisch vor dem Endgewinner, zum Vergleich in der Endbewertung */
const BEFORE = 'nnet-290k-v7b';

/** Eigenart der Mitspieler in der Endbewertung (ai/training/arena/characters.py) */
const CHARACTERS = {
    'Durchschnitt': 'spielt wie ein durchschnittlicher Mensch',
    'Draufgänger': 'sagt oft Tichu an',
    'Vorsichtiger': 'sagt selten Tichu an',
    'Großzügiger': 'gibt dem Partner oft Drache, Phönix oder Ass',
    'Geiziger': 'behält Drache, Phönix und Ass lieber selbst',
    'Hund zum Gegner': 'schupft den Hund fast immer einem Gegner',
    'Hund behalten': 'behält den Hund meist selbst',
    'Anfänger': 'macht viele Fehler',
    'heuristik-v2': 'Computerspieler mit festen Regeln',
};

/** Endbewertung: der Endgewinner allein an Tischen mit ausgelosten Mitspielern. */
function drawArena() {
    const box = element('div', { class: 'charts' });
    $('endbewertung').replaceChildren(box);
    const agents = arena?.agents.map((a) => ({ ...a, note: '', name: a.name === WINNER.run ? WINNER.name : a.name })) ?? [];
    const winner = agents.find((a) => a.name === WINNER.name);
    if (!winner) {
        box.append(drawText('Endbewertung', 'Noch keine Messung.'));
        return;
    }
    const drawTable = (rows) => {
        const [table, scroll] = [element('table'), element('div', { class: 'scroll' })];
        table.append(...rows);
        scroll.append(table);
        return scroll;
    };
    const setting = drawText('Testumgebung', [`Bisher spielten immer zwei gleiche Partner gegen zwei gleiche Gegner. Hier sitzt die KI allein am Tisch: Partner und beide Gegner
        werden für jede Partie ausgelost, zu 80 % menschliche Typen, zu 20 % Computerspieler. Alle Agenten spielen dieselben ${number(arena.tables)} Tische mit denselben Karten.`,
        'Die menschlichen Typen sind der Menschenkenner mit modifiziertem Output (siehe docs/NNet.md, Abschnitt „Endbewertung“, für Details).']);
    setting.append(drawTable([row('th', [['Mitspieler', 'text'], ['Eigenart', 'text']]),
        ...arena.players.map((name) => row('td', [[name, 'text'], [CHARACTERS[name] ?? 'Computerspieler, älteres Netz', 'text']]))]));
    box.append(drawText('Ziel', ['Finale KI bewerten', `Die finale KI ist ${WINNER.name} (Kopie von ${WINNER.run} aus Generation 4).`]), setting);
    const { final } = arena;
    const measured = ([mean, error]) => ` ± ${number(1.96 * error)}`;
    const players = drawAgents(final.without.map((p) => ({ ...p, name: `ohne ${p.name}` })), { title: 'Wer sind die guten Mitspieler?', unit: '', sign: true, wide: true,
        value: (p) => p.change, text: ['Änderung der Punkte je Runde, wenn alle Partien mit diesem Mitspieler weggelassen werden.',
            'Minus: Die KI schneidet ohne ihn schlechter ab, er ist also ein schwacher Mitspieler. Denn er sitzt doppelt so oft beim Gegner wie als Partner.'] });
    players.append(...paragraphs([['Gute Mitspieler: ', final.players.join(', ')],
        ['Schwache Mitspieler: ', arena.players.filter((name) => !final.players.includes(name)).join(', ')],
        'Grenzfall nnet-290k-v1e: Bei den Punkten ändert sich fast nichts, aber die KI gewinnt ohne ihn etwas öfter. Deshalb zählt er zu den guten.']));
    const result = element('section', { class: 'chart wide' });
    result.append(element('h2', {}, 'Quantitative Bewertung (Spielstärke)'), drawTable([row('th', [['Ausgewertet', 'text'], 'Partien', 'gewonnen', 'Punkte je Runde']),
        ...[['alle Partien', final.all], ['nur Partien mit guten Mitspielern', final.good]].map(([title, part]) => row('td', [[title, 'text'], number(part.games),
            `${number(part.won[0])}${measured(part.won)} %`, signed(part.points[0]) + measured(part.points)]))]));
    box.append(players, result, drawCriteria([WINNER.run], [], '', [], [
            `Rot sind drei Zeilen: den Hund behalten, obwohl der Partner Tichu hat, sich einen Rang wünschen, den man selbst noch hat, und auf einer Einzelkarte des Partners keine lose Karte
                loswerden. Den Hund behält die KI seltener als Menschen, die beiden anderen macht sie etwas öfter.`,
            `Warum wurde das nicht wegtrainiert? Die KI ahmt gute Menschen nach, und die kassieren den Verlust ähnlich oft. Das Nachahmen ist wichtiger als der sehr geringe Punkteverlust (zusammen etwa ein
                halber Punkt je Spieler und Runde).`,
            `Am weitesten weicht sie ab, wenn der linke Gegner großes Tichu hat: Dann gibt sie dem Partner in 77 % der Fälle Drache oder Phönix, Menschen in 24 %. Das ist kein Fehler, es bringt ihr
                Punkte.`], { title: 'Qualitative Bewertung (Spielverhalten)', rename: { [WINNER.run]: WINNER.name } }),
        drawText('Fazit', [`${WINNER.name} gewinnt ${number(winner.won[0])} % der Partien, ${number(winner.gain[0])} ± ${number(1.96 * winner.gain[1])} Prozentpunkte mehr als ${BEFORE}.
            Der Vorsprung wirkt klein, weil die KI nur einen von vier Plätzen hat. Alle Netze von Generation 4 sind hier gleich stark.`,
        `Auch wenn nur gute Mitspieler am Tisch sitzen, gewinnt sie klar mehr als die Hälfte: ${number(final.good.won[0])} %.`,
        `Sie spielt auch menschlich: Wo sich gute Menschen einig sind, sank der Fehler von 0,336 bei der Referenz auf 0,042 (0 = wählt immer wie sie, 1 = nie). Nur bei drei der 35 Kriterien schadet
            ihr das Unübliche nachweisbar.`,
        `Entscheidung: ${WINNER.run} kommt als ${WINNER.name} an den Tisch. Es ist so stark wie die anderen Netze von Generation 4, macht aber den kleinsten Fehler und weiß, welche Schupfkarte von wem kam.`,
        'Vorbehalt: Die menschlichen Typen sind keine echten Menschen, sondern lediglich Abwandlungen des Menschenkenners.']));
}

showTraining(GENERATIONS, 'behavior-selfplay-279k-v2', [{ id: 'endbewertung', title: 'Endbewertung', draw: drawArena }]);
</script>
</body>
</html>
