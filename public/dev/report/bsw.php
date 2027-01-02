<?php

/**
 * Zeigt die Auswertung der Partien der Brettspielwelt, erklärt in docs/Brettspielwelt.md. Berechnet wird sie auf der
 * Kommandozeile (ai/bsw/report.py), hier wird nur die Kopie in data/report/bsw.json gelesen.
 *
 * GET /dev/report/bsw.php        -> die Seite
 * GET /dev/report/bsw.php?data   -> {<Teil>: {"time": berechnet um, "blocks": [Tabellen, Texte und Kurven]}}
 */

require_once __DIR__ . '/report_data.php';
require_once __DIR__ . '/../../api/lib/http.php';

/**
 * Teile der Auswertung: Überschrift und Erklärung.
 * @var array[]
 */
const PARTS = [
    'auswahl' => ['Auswahl: Wie viel Erfahrung ist nötig?',
        'Was übrig bleibt, wenn alle vier Spieler mindestens so viele Partien hinter sich haben.'],
    'ziehung' => ['Ziehung: Wie viele Runden je Vorbild?',
        'Vorbilder sind erfahrene Spieler mit mehr als 50 % Gewinnquote. Je Vorbild werden zufällig gleich viele seiner Runden gezogen.'],
    'training' => ['Stichprobe zum Lernen', 'Was in data/training/bsw-sample-v3.npz steckt.'],
    'vergleich' => ['Vergleich: Passt die Stichprobe zur Gesamtheit?',
        'Gezählt wird, was die Vorbilder tun. Abstand: Stichprobe gegen die Gesamtheit, in der alle Vorbilder gleich zählen; ± ist der Zufall.'],
    'bestand' => ['Bestand', 'Alles, was in der Datenbank steht.'],
    'spieler' => ['Spieler',
        'Erfahrung: fehlerfreie Partien ohne Spielerwechsel vor der letzten Partie des Spielers.'],
    'punkte' => ['Punkte', 'Punktdifferenz je Runde und Punktestand der Partie.'],
];

header('Cache-Control: no-store');
if (isset($_GET['data'])) {
    json_response(200, read_result(REPORT_DIR . '/bsw.json') ?? []);
}
?>
<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Brettspielwelt: Auswertung</title>
<link rel="stylesheet" href="report.css">
<style>
h2 { font-size: 17px; margin: 0; }
h3 { font-size: 14px; margin: 20px 0 4px; }
section { background: var(--surface); border-radius: 12px; padding: 14px 16px; margin-bottom: 12px; }
th, td { text-align: right; padding: 4px 12px 4px 0; border-bottom: 1px solid var(--line); white-space: nowrap; }
th { white-space: normal; vertical-align: bottom; min-width: 90px; max-width: 170px; }
th:first-child, td:first-child { text-align: left; }
td i { display: inline-block; height: 12px; margin-left: 10px; background: var(--blue); border-radius: 0 4px 4px 0; vertical-align: middle; }
td span { display: inline-block; width: 130px; text-align: left; }
svg { display: block; width: 100%; max-width: 700px; }
svg text { fill: var(--muted); font-size: 12px; }
svg line { stroke: var(--line); }
svg .fit { stroke: var(--muted); stroke-dasharray: 5 4; }
svg .bend { stroke: var(--text); }
svg polyline { fill: none; stroke: var(--blue); stroke-width: 2; }
svg circle { fill: var(--blue); stroke: var(--surface); stroke-width: 2; }
</style>
</head>
<body>
<main>
    <header><h1>Brettspielwelt: Auswertung der Partien</h1><a href="./">Übersicht</a></header>
    <div class="tabs"></div>
<?php foreach (PARTS as $name => [$title, $text]): ?>
    <section id="<?= $name ?>" hidden><h2><?= $title ?></h2><p><?= $text ?></p><div><p>wird geladen …</p></div></section>
<?php endforeach ?>
</main>
<script type="module">
import { createTabs } from './tabs.js';

/** Je Kartenreiter der Name des Teils und sein Titel. */
const PARTS = <?= json_encode(array_map(fn($name, $part) => [$name, explode(':', $part[0])[0]], array_keys(PARTS), PARTS), JSON_UNESCAPED_UNICODE) ?>;

/** Erzeugt ein Element mit Text und Attributen, für SVG mit Namensraum. */
function element(tag, attributes = {}, text = '', svg = false) {
    const node = svg ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
    Object.entries(attributes).forEach(([name, value]) => node.setAttribute(name, value));
    node.textContent = text;
    return node;
}

/** Tabelle; eine Spalte kann zusätzlich Balken zeigen. */
function drawTable({ head, rows, column, bars }) {
    const table = element('table');
    const box = element('div', { class: 'scroll' });
    const line = (tag, cells) => {
        const row = element('tr');
        row.append(...cells.map((cell) => element(tag, {}, cell)));
        table.append(row);
        return row;
    };
    line('th', head);
    rows.forEach((cells, i) => {
        const row = line('td', cells);
        if (column !== null) {
            const space = element('span');
            space.append(element('i', { style: `width: ${Math.max(1, 110 * bars[i] / Math.max(...bars))}px` }));
            row.children[column].append(space);
        }
    });
    box.append(table);
    return box;
}

/** Kurve der Gewinnquote mit den beiden Geraden und ihrem Schnittpunkt. */
function drawCurve({ points, lines, bend }) {
    const [width, height, left, bottom] = [700, 260, 48, 40];
    const most = points.at(-1)[0];
    const low = Math.floor(points[0][1]);
    const high = Math.ceil(points.at(-1)[1]);
    const x = (value) => left + value / most * (width - left - 20);
    const y = (value) => height - bottom - (value - low) / (high - low) * (height - bottom - 20);
    const svg = element('svg', { viewBox: `0 0 ${width} ${height}` }, '', true);
    const add = (tag, attributes, text) => svg.appendChild(element(tag, attributes, text, true));
    const connect = (x1, y1, x2, y2, name = '') => add('line', { x1: x(x1), y1: y(y1), x2: x(x2), y2: y(y2), class: name });
    for (let value = low; value <= high; value++) {
        connect(0, value, most, value);
        add('text', { x: left - 8, y: y(value) + 4, 'text-anchor': 'end' }, `${value} %`);
    }
    for (let value = 0; value <= most; value += 200) {
        add('text', { x: x(value), y: height - bottom + 18, 'text-anchor': 'middle' }, value.toLocaleString('de'));
    }
    add('text', { x: x(most / 2), y: height - 4, 'text-anchor': 'middle' }, 'Partien, die jeder der vier Spieler mindestens hinter sich hat');
    const [[slope, base], [endSlope, endBase]] = lines;
    connect(0, base, (high - base) / slope, high, 'fit');
    connect(0, endBase, most, endBase + endSlope * most, 'fit');
    connect(bend, low, bend, high, 'bend');
    add('text', { x: x(bend) + 6, y: y(low) - 6 }, `${Math.round(bend)} Partien`);
    add('polyline', { points: points.map(([a, b]) => `${x(a)},${y(b)}`).join(' ') });
    points.forEach(([a, b]) => {
        const dot = add('circle', { cx: x(a), cy: y(b), r: 5 });
        dot.append(element('title', {}, `ab ${a} Partien: ${b.toLocaleString('de', { maximumFractionDigits: 1 })} %`, true));
    });
    return svg;
}

/** Zeigt einen Teil. */
function drawPart(box, part) {
    box.replaceChildren();
    if (!part) {
        box.append(element('p', {}, 'Noch nicht berechnet. Aufruf im Projektordner: ai\\.venv\\Scripts\\python ai/bsw/report.py'));
        return;
    }
    part.blocks.forEach((block) => {
        block.title && box.append(element('h3', {}, block.title));
        block.head && box.append(drawTable(block));
        block.points && box.append(drawCurve(block));
        block.text && box.append(element('p', {}, block.text));
    });
    box.append(element('p', {}, `Berechnet am ${new Date(part.time * 1000).toLocaleString('de')}`));
}

createTabs(document.querySelector('.tabs'), PARTS, PARTS[0][0]);

const report = await (await fetch('?data')).json();
document.querySelectorAll('section').forEach((section) => drawPart(section.querySelector('div'), report[section.id]));
</script>
</body>
</html>
