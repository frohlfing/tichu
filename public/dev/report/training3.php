<?php

/**
 * Teil 3 der Trainingsgeschichte: Die KI denkt voraus, bis zu tichu-316k-v3 (Generation 8 und 9, Endbewertung und Skala).
 * Aufbau und Bedienung wie bei Teil 1, siehe training.php.
 */

require __DIR__ . '/training_data.php';
?>
<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tichu-KI: Training, Teil 3: Die KI denkt voraus</title>
<link rel="stylesheet" href="report.css">
<link rel="stylesheet" href="training.css?<?= filemtime(__DIR__ . '/training.css') ?>">
</head>
<body>
<main>
    <header>
        <h1>Training, Teil 3: Die KI denkt voraus</h1>
        <span id="state"></span>
        <a href="training.php">Teil 1</a>
        <a href="training2.php">Teil 2</a>
        <a href="./">Übersicht</a>
    </header>
    <div class="tabs"></div>
</main>
<script type="module">
import { $, drawAgents, drawBehavior, drawChart, drawCourse, drawText, drawTournament, duel2, element, number, row, scale, showTraining, signed } from './training.js';

/** Aufbau: siehe training.js */
const GENERATIONS = [
    { title: 'Generation 8', number: '8', goal: 'Am Tisch vorausrechnen', opponent: 'dasselbe Netz ohne Probespiele', short: 'Referenz', key: 'match',
        text: ['8.1) Probespieler: Er verteilt die verdeckten Karten viele Male zufällig und spielt jeden möglichen Zug zu Ende. Wie viel besser und wie viel langsamer ist er? Verglichen werden drei Stufen: höchstens 30, 90 und 300 Probespiele je Entscheidung.',
            '8.2) Helfen Probespiele auch dem stärkeren Netz aus Generation 7?'],
        motive: ['In Teil 1 und 2 entscheidet die KI aus dem Gefühl, und dieses Gefühl wurde immer besser. Jetzt soll sie am Tisch auch überlegen.',
            'Die ersten Versuche (8.1) gab es schon, bevor nnet-316k-v7-avg fertig war. Sie nutzen deshalb noch das ältere Netz nnet-316k-v6-avg.'],
        steps: [
            { title: '8.1) Probespieler', untrained: true, compare: [], names: ['montecarlo-316k-v1a', 'montecarlo-316k-v1b', 'montecarlo-316k-v1c'],
                motive: ['Bisher entscheidet das Netz aus dem Gefühl: Es benotet jeden Zug und rechnet nichts durch. Die stärksten Programme für Schach und Go denken voraus. Das soll der Probespieler auch tun.',
                    'Bei Tichu sind die Karten der anderen verdeckt. Deshalb verteilt er sie immer wieder zufällig und zählt, welcher Zug im Durchschnitt am besten abschneidet.',
                    'Drei Stufen mit 30, 90 und 300 Probespielen zeigen, wie viel mehr Rechenzeit bringt. Am Tisch darf ein Zug höchstens etwa zwei Sekunden dauern.'],
                dead: [['20 zufällige Verteilungen für jeden Zug', 'Erster Versuch: alle Züge gleich oft prüfen und den besten nehmen.', '12 Punkte je Runde schlechter als das Netz allein. Zufällig gute Ergebnisse sahen wie echte Vorteile aus. Seither weicht er nur bei klarem Vorteil vom Netz ab.'],
                    ['Kurze Probespiele', 'Nur bis zum nächsten eigenen Zug spielen, dann benotet das Netz die Lage. Das spart viel Zeit.', 'An rund 26.000 Entscheidungen kein Gewinn. Gespielt wird bis zum Ende der Runde.'],
                    ['Andere Auswahl der Züge', 'Feste drei beste Züge oder zwei bekannte Suchverfahren (UCB1, PUCT), die vielversprechende Züge öfter prüfen.', 'Im Vergleich mit gleich vielen Probespielen lag das gewählte Verfahren (Sequential Halving) leicht vorn: Sechs Züge beginnen, die schlechtesten scheiden nach und nach aus.']],
                info: ['Wie der Probespieler entscheidet', ['Er ist kein neues Netz, sondern nutzt nnet-316k-v6-avg. Er verteilt die verdeckten Karten zufällig, aber passend zu allem, was er weiß, und spielt die Runde virtuell zu Ende.',
                    'Geprüft werden die sechs Züge, die das Netz am besten findet. Schlechte scheiden früh aus, damit für die guten mehr Probespiele bleiben.',
                    'Vom Zug des Netzes weicht er nur ab, wenn ein anderer deutlich besser abschneidet.',
                    'Die Balken zeigen den Vorsprung vor dem Netz, das er selbst benutzt, also nnet-316k-v6-avg.']],
                conclusion: ['Probespiele helfen deutlich, und mehr Probespiele helfen mehr: Schon mit 30 sind es 9,5 ± 2,7 Punkte je Runde mehr als mit dem Netz allein, mit 90 sind es 14,9 ± 3,0 und mit 300 sind es 23,8 ± 3,8.',
                    'Rechenzeit am Tisch: Mit höchstens 30 Probespielen und 1,9 Sekunden Bedenkzeit rechnet der Probespieler 3,9 bis 31,6 Sekunden pro Runde, im Schnitt 13,3. Der längste Zug dauerte 2,4 Sekunden, weil er angefangene Probespiele noch beendet. Das Netz allein braucht 0,01 bis 0,11 Sekunden pro Runde, im Schnitt 0,03.',
                    'Gemessen in PHP mit JIT auf dem Entwicklungsrechner, 91 Runden, nur Züge mit mehreren Möglichkeiten. Am Tisch kommt also nur die kleinste Stufe infrage.'] },
            { title: '8.2) Probespieler mit dem neuen Netz', untrained: true, compare: [], names: ['montecarlo-316k-v2a'],
                motive: ['Der Probespieler aus 8.1 nutzt nnet-316k-v6-avg. Das Netz von tichu-316k-v2 (nnet-316k-v7-avg) ist stärker und hat selbst schon aus Probespielen gelernt. Hilft ihm Vorausrechnen am Tisch trotzdem noch?'],
                info: ['Wie gemessen wird', ['montecarlo-316k-v2a entscheidet genauso wie der Probespieler aus 8.1 mit höchstens 30 Probespielen, nutzt aber nnet-316k-v7-avg.',
                    'Der Balken zeigt seinen Vorsprung vor diesem Netz allein.']],
                conclusion: ['Auch dem neuen Netz helfen 30 Probespiele: 9,6 ± 2,5 Punkte je Runde mehr als mit nnet-316k-v7-avg allein. Mit nnet-316k-v6-avg waren es in 8.1 fast genauso viele, nämlich 9,5 ± 2,7.'] },
        ] },
    { title: 'Generation 9', number: '9', goal: 'Verdeckte Karten schätzen', opponent: 'montecarlo-316k-v2a (der Probespieler aus 8.2)', short: 'Referenz', key: 'match',
        text: ['9.1) Ein eigenes Netz lernt, bei wem die verdeckten Karten vermutlich liegen.',
            '9.2) Der Probespieler verteilt die Karten nach dieser Schätzung statt zufällig. Wählt er bessere Züge, und gewinnt er mehr Partien?'],
        motive: ['Der Probespieler verteilt die verdeckten Karten rein zufällig. In Wirklichkeit verraten Ansagen, Schupfen und Passen einiges: Wer großes Tichu sagt, hat eher Drache und Asse als sein Partner.',
            'Gute Menschen überlegen, wer was haben könnte. Das soll der Probespieler auch tun.'],
        steps: [
            { title: '9.1) Kartenschätzer trainieren', compare: [], names: ['guesser-417k-v1', 'guesser-824k-v1', 'guesser-1909k-v1', 'guesser-1909k-v2'],
                curve: { title: 'Lernkurve des Kartenschätzers', unit: '%', base: 50, limit: 100, zero: 'geraten: 50 %', value: (m) => m.hits && [m.hits],
                    text: ['Y-Achse: Zwei verdeckte Karten verschiedener Spieler werden vertauscht. Wie oft erkennt das Netz, welche Verteilung die echte ist? 100 % sind unerreichbar, denn vieles verraten die gespielten Karten nicht.',
                        'X-Achse: Runden im Selbstspiel, aus denen das Netz gelernt hat. Geprüft wird an 1.200 Runden, aus denen es nicht gelernt hat.'] },
                motive: ['Hilft der Verlauf der Runde beim Schätzen (guesser-824k-v1)? Zum Vergleich lernt ein zweites Netz nur mit dem, was auch das Netz am Tisch sieht (guesser-417k-v1).',
                    'Größer und länger (guesser-1909k-v1): Die ersten beiden Kurven steigen am Ende noch. Wie weit geht es?',
                    'Auch von Menschen lernen (guesser-1909k-v2): Menschen spielen anders als unsere KI. Deshalb kommt die Hälfte der Spielsituationen aus der Brettspielwelt.'],
                info: ['Wie der Kartenschätzer arbeitet', ['Er vergibt für jede verdeckte Karte drei Noten: Wie gut passt sie zum Spieler rechts, zum Partner, zum Spieler links?',
                    'Nach diesen Noten werden die Karten verteilt. Ein Rest Zufall bleibt, jedes Probespiel bekommt eine neue Verteilung. Was sicher ist, gilt immer: wie viele Karten jeder hat, was man selbst geschupft hat und wer einen gewünschten Rang nicht hat.',
                    'Gelernt hat er aus Runden, in denen nnet-316k-v7-avg gegen sich selbst spielt. Nur im Training erfährt er hinterher, wo die Karten wirklich lagen. Am Tisch sieht er sie nicht, er schummelt also nicht.']],
                bars: [{ title: 'Richtig zugeordnete Karten', unit: ' %', wide: true, text: ['So viele von 100 verdeckten Karten liegen in der Verteilung beim richtigen Spieler. Je rund 8.900 Spielsituationen.'],
                    agents: [['zufällig verteilt', 41.5], ['guesser-417k-v1', 48.1], ['guesser-824k-v1', 48.5], ['guesser-1909k-v1', 49.9], ['guesser-1909k-v2', 49.7]] },
                    { title: 'Echte Verteilung erkannt: eigene KI und Menschen', unit: ' %', wide: true, text: ['Wie in der Lernkurve, 50 % = geraten. Menschen: 2.559 Runden der Brettspielwelt, die kein Schätzer kennt.'],
                        agents: [['guesser-417k-v1, eigene KI', 67.6], ['guesser-824k-v1, eigene KI', 67.9], ['guesser-1909k-v1, eigene KI', 69.7], ['guesser-1909k-v2, eigene KI', 69.7], ['guesser-417k-v1, Menschen', 60.7], ['guesser-824k-v1, Menschen', 61.3], ['guesser-1909k-v1, Menschen', 62.2], ['guesser-1909k-v2, Menschen', 63.9]] }],
                conclusion: ['Aus den gespielten Karten lässt sich einiges schließen: Die Schätzer erkennen die echte Verteilung in 68 bis 70 % der Fälle. Von 100 verdeckten Karten liegen 48 bis 50 statt 42 richtig.',
                    'Der Verlauf der Runde hilft dabei kaum: Mit Notizzettel und Zugliste sind es nur 0,3 Prozentpunkte mehr.',
                    'Größer und zehnmal so lange trainiert hilft etwas: guesser-1909k-v1 ist 2 Prozentpunkte besser als guesser-824k-v1. Die Kurve wird am Ende flach.',
                    'Bei Menschen schätzen die drei Fassungen v1 deutlich schlechter: 61 bis 62 % statt 68 bis 70 %. Außerdem sind sie sich zu sicher. Gelernt haben sie nur, wie unsere KI spielt.',
                    'guesser-1909k-v2 lernt auch von Menschen: Bei ihnen erkennt er 63,9 % und ist sich nicht mehr zu sicher, bei unserer KI bleibt er gleich gut. Menschen bleiben aber schwerer zu durchschauen.',
                    'Für den Tisch kommt deshalb nur guesser-1909k-v2 in Frage. Ob er dem Probespieler genauso viel bringt, muss das Turnier zeigen.'] },
            { title: '9.2) Probespieler mit Kartenschätzer', untrained: true, compare: [], names: ['montecarlo-316k-v3a', 'montecarlo-316k-v3b', 'montecarlo-316k-v3c'],
                motive: ['Bessere Verteilungen sollten bessere Züge ergeben, ohne dass mehr Probespiele nötig sind. Das ist am Tisch wichtig, denn dort ist die Rechenzeit knapp.'],
                info: ['Wie gemessen wird', ['Alle Probespieler nutzen nnet-316k-v7-avg und höchstens 30 Probespiele je Entscheidung. Nur die Verteilung der verdeckten Karten ist anders.',
                    'Einzelne Entscheidungen: Jeder Probespieler wählt in denselben 44.243 Spielsituationen einen Zug. Danach wird der Zug mit den echten Karten zu Ende gespielt und mit der Wahl des Netzes verglichen.',
                    'Turnier: Zwei Probespieler mit Schätzer spielen gegen zwei ohne, jede Partie zweimal mit denselben Karten und vertauschten Teams.']],
                bars: [{ title: 'Gewinn je Entscheidung', unit: '', sign: true, wide: true, text: ['Punkte, die das Vorausrechnen gegenüber dem Netz allein bringt, im Mittel über alle geprüften Entscheidungen.'],
                    agents: [['montecarlo-316k-v2a', 0.81, 0.136], ['montecarlo-316k-v3a', 1.42, 0.137], ['montecarlo-316k-v3b', 1.62, 0.125]] },
                    { title: 'Turnier: gewonnene Partien', unit: ' %', wide: true, text: ['Gegen montecarlo-316k-v2a, 50 % = gleich stark. Je 2.000 Partien bei v3b und v3c, erst 336 bei v3a.'],
                        agents: [['montecarlo-316k-v3a', 53.9, 2.45], ['montecarlo-316k-v3b', 55.6, 0.89], ['montecarlo-316k-v3c', 55.8, 0.89]] }],
                conclusion: ['Mit geschätzten Karten wählt der Probespieler bessere Züge: Das Vorausrechnen bringt 1,4 bzw. 1,6 statt 0,8 Punkte je Entscheidung, also fast doppelt so viel.',
                    'Er gewinnt damit auch mehr Partien: montecarlo-316k-v3b holt im Turnier 55,6 ± 1,7 % der Partien und je Runde 10,9 ± 2,8 Punkte mehr als der Probespieler ohne Schätzer.',
                    'Der größere Schätzer guesser-1909k-v1 (montecarlo-316k-v3c) bringt mit 55,8 ± 1,7 % und 11,7 ± 2,7 Punkten praktisch dasselbe.',
                    'Für montecarlo-316k-v3a sind es noch zu wenige Partien.',
                    'Vorbehalt: Im Turnier sitzen nur KIs. Bei Menschen schätzt der Kartenschätzer schlechter, der Vorteil dürfte dort kleiner sein. Deshalb kommt er noch nicht an den Tisch.'] },
        ] },
];

/** Stufen von Tilo mit ihrem Bild, wie in der README; die Namen am Tisch stehen in public/api/lib/ratings.php. */
const LEVELS = [[0, 'Zufall', 'legt irgendeine erlaubte Karte'], [5, 'Neuling', 'hat gerade die Regeln gelernt'], [10, 'Anfänger', 'hat die ersten Partien hinter sich'],
    [20, 'Gelegenheitsspieler', 'spielt ab und zu mit der Familie'], [30, 'Hobbyspieler', 'spielt regelmäßig in fester Runde'],
    [40, 'Durchschnittsspieler', 'spielt etwa wie der Durchschnitt der Brettspielwelt'], [50, 'Experte', 'so stark wie KI am Tisch V.1'],
    [60, 'Profi', 'so stark wie KI am Tisch V.3, die beste KI am Tisch'], [70, 'Meister', 'schlägt die beste KI am Tisch'], [80, 'Großmeister', 'Ausnahmespieler'],
    [90, 'Schummler', 'sieht alle Karten, nur zum Vergleich'], [100, 'Hellseher', 'verliert praktisch nie, nur zum Vergleich']];

/** Rechnet gewonnene Partien allein am Bezugstisch in Tilo um, beides in Prozent samt Standardfehler. */
function toTilo([won, error]) {
    const [p, q] = [won / 100, 1 - won / 100];
    const sum = p * p + q * q;
    return [100 * p * p / sum, error * 2 * p * q / (sum * sum)];
}

/** Vorhersage von 431.091 Partien der Brettspielwelt: richtig genannter Sieger in Prozent samt Standardfehler. */
const FORECAST = [['TrueSkill wie bei ainze', 60.31], ['TrueSkill, angepasst', 60.8], ['Tilo', 60.92]].map(([name, won]) => ({ name, won: [won, 0.07] }));

/**
 * Skala Tilo von Zufall (0) bis Hellseher (100): Stufen, Messung der KIs und die gemessenen Werte.
 *
 * scale: { table = Lauf auf den anderen Plätzen, agents: [{ name, label, games, points, won }],
 *   experience: { games = Partien je Messpunkt, groups: [{ name, players, tilo, trueskill }], steps, table: [[Tilo, [[TrueSkill, Spieler]]]] } }
 */
function drawScale() {
    const charts = element('div', { class: 'charts' });
    $('tilo').replaceChildren(charts);
    if (!scale) {
        charts.append(drawText('Ergebnis', 'Noch keine Messung.'));
        return;
    }
    const agents = scale.agents.filter((a) => a.name !== 'heuristik-v1');
    const { games, groups, steps, table } = scale.experience;
    const course = (title, key, text) => drawChart(charts, { title, unit: '', value: (m) => [m.value], label: (count) => (count ? `${number(count)} Partien` : '0'), text: ['Mittelwert je Gruppe.', text] },
        groups.map(({ name, players, [key]: values }, i) => ({ name: `${name} (${number(players)} Spieler)`, color: ['--blue', '--aqua', '--yellow', '--red'][i],
            points: games.map((rounds, j) => ({ rounds, value: values[j] })) })));
    const named = agents.map((a) => ({ ...a, name: a.label, note: a.name }));
    const wide = (title, rows) => {
        const [table, scroll, box] = [element('table'), element('div', { class: 'scroll' }), element('section', { class: 'chart wide' })];
        table.append(...rows);
        scroll.append(table);
        box.append(element('h2', {}, title), scroll);
        return box;
    };
    charts.append(
        drawText('Idee & Motivation', ['Wie gut spielt jemand, gemessen an dem, was möglich ist? Tilo (Tichu und Elo) ist eine Zahl dafür. 0 ist ein Spieler, der zufällig zieht. 100 ist der Hellseher, der alle Karten kennt und jeden Zug ausprobiert.',
            'Die Zahl sagt ungefähr, wie viele von 100 Partien zwei solche Spieler gegen zwei Spieler mit 50 Tilo gewinnen. 50 Tilo hat KI am Tisch V.1.',
            'Schummler und Hellseher zeigen nur, was mit offenen Karten möglich wäre. Am Tisch spielen sie nicht.']),
        drawText('Wie Tilo entsteht', [`Gemessen wird immer nur ein Platz. Auf den drei anderen sitzt ${scale.table} (KI am Tisch V.1), und alle bekommen dieselben Karten.`,
            'Aus dem Anteil p der gewonnenen Partien wird Tilo = 100 · p² / (p² + (1 − p)²). Das Quadrat rechnet von einem starken Partner auf zwei um. Um 50 herum liegen die Werte dadurch weiter auseinander, 0, 50 und 100 bleiben gleich.',
            'Am Tisch ändert sich Tilo bei Menschen nach jeder Partie. Die KIs behalten ihren gemessenen Wert.']),
        drawAgents(named, { title: 'Tilo', unit: '', keep: true, digits: 1, value: (a) => toTilo(a.won), text: ['Berechnet aus den gewonnenen Partien bis 1000 Punkte.'] }),
        drawAgents(named, { title: 'Punkte je Runde', unit: '', sign: true, keep: true, value: (a) => a.points,
            text: ['Mittlerer Vorsprung des eigenen Teams. Nur zum Vergleich, für Tilo zählt allein der Sieg.'] }),
        wide('Stufen', [row('th', ['ab Tilo', ['Stufe', 'text'], ['Bild dahinter', 'text']]),
            ...LEVELS.map(([from, name, text]) => row('td', [number(from), [name, 'text'], [text, 'text']]))]),
        wide('Gemessene Werte', [row('th', [['Spieler', 'text'], ['Lauf', 'text'], 'Partien', 'Punkte je Runde', 'gewonnen', 'Tilo']),
            ...agents.map((a) => {
                const [tilo, error] = toTilo(a.won);
                return row('td', [[a.label, 'text'], [a.name, 'text'], number(a.games), `${signed(a.points[0])} ± ${number(1.96 * a.points[1])}`,
                    `${number(a.won[0])} ± ${number(1.96 * a.won[1])} %`, `${number(tilo, 1)} ± ${number(1.96 * error, 1)}`]);
            })]),
        drawText('Vergleich mit TrueSkill', ['Die Tichu-KI von ainze (github.com/ainze/tichu) bewertet Spieler mit TrueSkill, einem Verfahren von Microsoft für Spiele mit Teams. Es führt je Spieler zwei Zahlen: die geschätzte Stärke und wie unsicher diese Schätzung noch ist.',
            'Welches Verfahren schätzt die Stärke besser ein? Beide sollten bei 431.091 Partien der Brettspielwelt vorab den Sieger nennen. Sie kannten nur die Partien davor.']),
        drawAgents(FORECAST, { title: 'Sieger richtig vorhergesagt', unit: ' %', keep: true, wide: true, digits: 1, value: (a) => a.won,
            text: ['Durch Raten wären es 50 %. Mehr als 61 % schafft keines der Verfahren, denn in einer einzelnen Partie entscheidet oft das Kartenglück.'] }),
        wide('Wie TrueSkill angepasst ist', [row('th', [['Einstellung', 'text'], ['Bedeutung', 'text'], 'wie bei ainze', 'angepasst']),
            row('td', [['Anfangs-Unsicherheit (Sigma)', 'text'], ['Wie weit könnte ein neuer Spieler vom Startwert 25 entfernt sein?', 'text'], '8,33', '2,2']),
            row('td', [['Veränderung je Partie (Tau)', 'text'], ['Wie stark kann sich die Spielstärke von Partie zu Partie ändern?', 'text'], '0,083', '0,046']),
            row('td', [['Unentschieden', 'text'], ['Wie oft endet eine Partie ohne Sieger?', 'text'], '10 %', '0 %'])]),
        drawText('Was die Anpassung bewirkt', ['Das Verfahren bleibt dasselbe, nur die Einstellwerte passen besser zu Tichu. ainze benutzt die Voreinstellungen, und die sind nicht für ein Spiel mit so viel Kartenglück gemacht.',
            'Sigma: Mit der Voreinstellung springt der Wert eines neuen Spielers nach wenigen Partien weit nach oben oder unten, obwohl oft nur die Karten gut oder schlecht waren. Mit 2,2 reagiert TrueSkill vorsichtiger. Sitzt jemand mit weniger als 20 Partien am Tisch, steigt die Trefferquote von 60,3 auf 62,0 %.',
            'Tau: Die Spielstärke gilt als beständiger, alte Partien zählen also länger mit.',
            'Unentschieden: In den ausgewerteten Partien gibt es immer einen Sieger.',
            'Gesucht wurden die Werte nur in älteren Partien, geprüft an den neuesten 431.091. Auch Tilo ist so an Tichu angepasst. Der Vergleich ist also fair: Der Vorsprung vor der Fassung von ainze kommt von den Einstellungen, nicht vom Verfahren.']),
        drawText('Wie sich die Werte mit der Erfahrung ändern', [`Verfolgt werden ${number(groups[0].players)} Spieler der Brettspielwelt mit mehr als 1.000 Partien, von ihrer ersten bis zur 1.000. Es sind immer dieselben Spieler, aufgeteilt nach ihrem Tilo am Ende.`,
            'Ein Wert ändert sich aus zwei Gründen: Der Spieler wird besser, und das Verfahren lernt ihn erst kennen. Beides lässt sich hier nicht trennen.']));
    course('Tilo nach Erfahrung', 'tilo', 'Neue Spieler beginnen hier bei 33,5, am Tisch bei 40.');
    course('TrueSkill nach Erfahrung', 'trueskill', 'Einstellungen wie bei ainze. Neue Spieler beginnen bei 25.');
    charts.append(
        wide('Beide Skalen nebeneinander: TrueSkill je nach Tilo und Erfahrung', [row('th', ['Tilo (± 2,5)', ...steps.map((games) => `nach ${number(games)} Partien`)]),
            ...table.map(([tilo, cells]) => row('td', [number(tilo), ...cells.map((cell) => (cell ? number(cell[0]) : '–'))]))]),
        drawText('Fazit', ['Tilo sagt den Sieger etwas besser vorher als TrueSkill mit den Einstellungen von ainze: 60,9 statt 60,3 %. Passt man TrueSkill an Tichu an, sind beide praktisch gleich gut.',
            'Die Erfahrung verändert beide Werte. Tilo bewegt sich am Anfang vorsichtig und steigt bei diesen Spielern ab etwa 50 Partien: im Schnitt von 33 auf 45. TrueSkill fällt in den ersten Partien stark, von 25 auf 22,8, und erholt sich dann langsam auf 24,6.',
            'Deshalb gibt es keine feste Umrechnung: 50 Tilo entsprechen nach 20 Partien 31 bei TrueSkill, nach 1.000 Partien 25. TrueSkill schlägt mit den Voreinstellungen bei Neulingen viel weiter aus. Erst ab etwa 200 bis 500 Partien bleibt die Zuordnung fast gleich.',
            'Beide bringen Spieler mit mindestens 200 Partien in fast dieselbe Reihenfolge (Gleichlauf 0,94, 1 wäre genau gleich).',
            'Wir bleiben bei Tilo: Es ist nicht schlechter, zeigt je Spieler nur eine Zahl, und 0 und 100 haben eine klare Bedeutung. Bei TrueSkill beginnt jeder neue Spieler bei 25, nach oben und unten gibt es keine feste Grenze.',
            'Vorbehalt: Ein Strich in der Tabelle heißt, dass es weniger als 30 solche Spieler gibt. Die Zuordnung gilt nur ungefähr: Wo der Durchschnitt der Brettspielwelt auf der Skala Tilo liegt (39), ist geschätzt. Die Werte, die ainze für seine eigenen KIs nennt, lassen sich damit nicht umrechnen, denn dort spielten andere Gegner.']));
}

/** Endbewertung: der Probespieler gegen dasselbe Netz ohne Probespiele. */
function drawFinal() {
    const box = element('div', { class: 'charts' });
    $('endbewertung').replaceChildren(box);
    if (!duel2) {
        box.append(drawText('Ziel', 'Finale KI bewerten'), drawText('Ergebnis', 'Noch keine Messung.'));
        return;
    }
    const labels = ['Netz allein', 'Probespieler'];
    const [won, error] = duel2.won;
    box.append(drawText('Ziel', ['Finale KI bewerten', `Herausforderer ist der Probespieler ${duel2.names[1]}. Titelverteidiger ist ${duel2.names[0]}, das als tichu-316k-v2 am Tisch spielt.`]),
        drawText('Idee & Motivation', ['Beide nutzen dasselbe Netz. Der Probespieler rechnet zusätzlich voraus, mit höchstens 30 Probespielen je Zug. Lohnt sich das?',
            'Mehr Probespiele wären stärker, am Tisch aber zu langsam. Schon mit 30 braucht er auf dem Entwicklungsrechner im Schnitt 1,4 Sekunden je Entscheidung. Auf dem Webspace ist das nicht gemessen.']),
        element('h2', { class: 'step' }, 'Turnier'), ...drawTournament(duel2, labels, 'verlauf'),
        ...(duel2.criteria ? [drawBehavior(duel2, labels, ['Ob das Unübliche dem Probespieler schadet, ist nicht gemessen (–).'])] : []),
        drawText('Fazit', [`Vorausrechnen macht das Netz stärker: Der Probespieler gewinnt ${number(won)} ± ${number(1.96 * error)} % von ${number(duel2.games)} Partien gegen dasselbe Netz ohne Probespiele.`,
            ...(duel2.criteria ? [`Er spielt etwas weniger menschlich: Sein Fehler liegt bei ${number(duel2.criteria[duel2.names[1]].error[0], 3)}, der des Netzes allein bei ${number(duel2.criteria[duel2.names[0]].error[0], 3)}.`] : []),
            'Vorläufig: Der Probespieler mit Kartenschätzer aus Generation 9 wird noch geprüft. Bewährt er sich, löst er diesen hier ab.',
            ['Sieger der Endbewertung: ', duel2.names[1], '. Er spielt als tichu-316k-v3 mit. Welche KI am Tisch sitzt, lässt sich in den Optionen wählen.']]));
    drawCourse(duel2, labels, 'verlauf');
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

showTraining(GENERATIONS, 'nnet-316k-v7-avg', [{ id: 'endbewertung', title: 'Endbewertung', draw: drawFinal }, { id: 'tilo', title: 'Skala', draw: drawScale }, { id: 'destillation', title: 'Destillation', draw: drawDistillation }], 'generation-8');
</script>
</body>
</html>
