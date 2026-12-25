<?php

/**
 * Zeigt das Training der KI als Diagramme, gelesen aus data/training/. Solange ein Training rechnet, wachsen die Kurven
 * mit. Gestartet, fortgesetzt und angehalten wird es nur auf der Kommandozeile (ai/training/train.py).
 *
 * GET /dev/training.php        -> die Seite
 * GET /dev/training.php?data   -> {"versions": alle Agenten im Vergleich, "runs": [{name, running, config, metrics}]}
 */

require_once __DIR__ . '/../../config.php';
require_once __DIR__ . '/../api/lib/http.php';

/**
 * Ordner aller Läufe.
 * @var string
 */
const TRAINING_DIR = DATA_DIR . '/training';

/**
 * Liest alle Läufe.
 * @return array[] Je Lauf name, running, config und metrics (jede Messung, dazu der letzte Durchlauf)
 */
function read_runs(): array
{
    $runs = [];
    foreach (glob(TRAINING_DIR . '/*/config.json') ?: [] as $file) {
        $dir = dirname($file);
        $lines = is_file("$dir/metrics.jsonl") ? file("$dir/metrics.jsonl") : [];
        // Die letzte Zeile kann gerade erst halb geschrieben sein.
        $metrics = array_values(array_filter(array_map(fn($line) => json_decode($line, true), $lines)));
        $last = array_key_last($metrics);
        $runs[] = [
            'name' => basename($dir),
            // train.py erneuert diese Datei alle zwei Sekunden
            'running' => time() - (int)@filemtime("$dir/running") < 10,
            'config' => json_decode(file_get_contents($file), true),
            'metrics' => array_values(array_filter($metrics, fn($entry, $i) => isset($entry['h1']) || $i === $last,
                ARRAY_FILTER_USE_BOTH)),
        ];
    }
    return $runs;
}

header('Cache-Control: no-store');
if (isset($_GET['data'])) {
    $versions = TRAINING_DIR . '/versions.json';
    json_response(200, [
        'versions' => is_file($versions) ? json_decode(file_get_contents($versions), true) : [],
        'runs' => read_runs(),
    ]);
}
?>
<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tichu-KI: Training</title>
<style>
:root {
    color-scheme: light dark;
    --page: light-dark(#f5f5f4, #111111);
    --surface: light-dark(#ffffff, #191919);
    --text: light-dark(#191919, #efefef);
    --muted: light-dark(#666666, #9c9c9c);
    --line: light-dark(#e6e6e6, #2e2e2e);
    --blue: light-dark(#257de0, #338ced);
    --orange: light-dark(#f47230, #e76624);
    --aqua: light-dark(#00b894, #00a888);
    --yellow: light-dark(#f2a600, #d28e05);
    --magenta: light-dark(#ee7fac, #e24d8b);
    --green: light-dark(#008a17, #0aac23);
    --violet: light-dark(#6a4ce2, #9887ef);
    --red: light-dark(#ec4647, #eb6263);
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--text); font: 15px/1.45 system-ui, sans-serif; }
main { max-width: 1180px; margin: 0 auto; padding: 24px 16px 48px; }
header { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-bottom: 20px; }
h1 { font-size: 20px; margin: 0 auto 0 0; }
h2 { font-size: 15px; margin: 0; }
p { margin: 2px 0 8px; color: var(--muted); font-size: 13px; }
.chart { background: var(--surface); border-radius: 12px; padding: 14px 16px; }
.charts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
#state { color: var(--muted); font-size: 14px; }
#charts { margin: 12px 0; }
.chart.wide { grid-column: 1 / -1; }
@media (max-width: 760px) { .charts { grid-template-columns: minmax(0, 1fr); } }
.plot { position: relative; }
svg { display: block; width: 100%; overflow: visible; }
svg text { fill: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }
.grid { stroke: var(--line); }
.zero { stroke: var(--muted); stroke-width: 1.5; stroke-dasharray: 6 4; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 13px; color: var(--muted); }
.key { display: inline-block; width: 24px; height: 0; border-top: 3px solid; vertical-align: middle; margin-right: 6px; }
.tip { position: absolute; top: 0; pointer-events: none; background: var(--surface); border: 1px solid var(--line);
    border-radius: 8px; padding: 6px 10px; font-size: 13px; white-space: nowrap; box-shadow: 0 2px 8px #0002; }
.tip div { color: var(--muted); }
.tip b { color: var(--text); }
.bars { display: grid; grid-template-columns: max-content 1fr; gap: 8px 12px; align-items: center; font-size: 14px; }
.bar { white-space: nowrap; display: flex; align-items: center; gap: 8px; font-variant-numeric: tabular-nums; }
.bar i { height: 20px; background: var(--blue); border-radius: 0 4px 4px 0; min-width: 2px; flex-shrink: 0; }
.bar i.minus { border-radius: 4px 0 0 4px; }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; width: 100%; }
th:first-child, td:first-child { text-align: left; }
th, td { text-align: right; padding: 4px 10px; border-bottom: 1px solid var(--line); white-space: nowrap; }
</style>
</head>
<body>
<main>
    <header>
        <h1>Tichu-KI: Training</h1>
        <span id="state"></span>
    </header>
    <div class="charts" id="agents"></div>
    <div class="charts" id="charts"></div>
    <section class="chart"><h2>Alle Läufe</h2><p>Stand der letzten Messung im Training, der stärkste zuerst.</p>
        <div class="scroll"><table id="table"></table></div></section>
</main>
<script type="module">
/**
 * Die Diagramme, das wichtigste zuerst. Jedes zeigt alle Netze; value: Messwert => [Wert, Fehler] oder undefined.
 */
const CHARTS = [
    { title: 'Gewonnene Partien gegen den heuristik-agent', wide: true, unit: '%', zero: 'gleich stark: 50 %', base: 50, limit: 100,
        text: 'Wichtigste Kurve: ganze Partien bis 1000 Punkte, 800 je Messung. Baut ein Lauf auf einem anderen auf, geht die Linie weiter; das Vortraining mit menschlichen Partien zählt nicht mit.',
        value: (m) => m.won },
    { title: 'Punkte je Runde gegen den heuristik-agent', wide: true, unit: 'Punkte', sign: true, zero: 'heuristik-agent (H1): 0',
        text: 'Mittlerer Vorsprung je Runde. Zeigt Fortschritte auch dann noch, wenn fast alle Partien gewonnen werden.',
        value: (m) => m.h1 },
    { title: 'Kleines Tichu: geschafft', unit: '%', text: 'Anteil der Ansagen, die gelingen. Über 50 % lohnt sich eine Ansage.',
        value: (m) => rate(m, 0) },
    { title: 'Großes Tichu: geschafft', unit: '%', text: 'Dasselbe für das große Tichu nach acht Karten.',
        value: (m) => rate(m, 2) },
    { title: 'Kleines Tichu: Ansagen je 100 Runden', unit: 'Ansagen', text: 'So oft sagt das Team des Netzes an, also zwei Spieler.',
        value: (m) => often(m, 0) },
    { title: 'Großes Tichu: Ansagen je 100 Runden', unit: 'Ansagen', text: 'Selten angesagt heißt: Das Netz ist vorsichtig.',
        value: (m) => often(m, 2) },
    { title: 'Vorhersage des Rundenergebnisses', wide: true, unit: '%',
        text: 'Wie viel der Schwankung im Ergebnis neuer Runden das Netz erklärt. Nur Selbstspiel, denn menschliche Runden sind nicht vergleichbar.',
        value: (m) => m.learned !== undefined && m.h1 && [m.unseen] },
];
const RELOAD = 5000;

/** Farbe je Art und Größe, z. B. behavior-selfplay-144k. */
const COLORS = ['--blue', '--orange', '--aqua', '--yellow', '--magenta', '--green', '--violet', '--red'];

/** Geschaffte Ansagen in Prozent (i: 0 = klein, 2 = groß); bei sehr wenigen Ansagen sagt der Anteil nichts. */
function rate(m, i) {
    const count = m.tichus?.[i];
    if (!count || count < 20) {
        return undefined;
    }
    const share = m.tichus[i + 1] / count;
    return [100 * share, 100 * Math.sqrt((share * (1 - share)) / count)];
}

/** Ansagen je 100 Runden; jede Verteilung wird zweimal gespielt. */
function often(m, i) {
    return m.tichus && [(100 * m.tichus[i]) / (2 * m.deals)];
}

const $ = (id) => document.getElementById(id);
const number = (value, digits = 1) => value.toLocaleString('de-DE', { maximumFractionDigits: digits });
const signed = (value) => (value > 0 ? '+' : value < 0 ? '−' : '') + number(Math.abs(value));
const million = (rounds) => `${number(rounds / 1e6, 2)} Mio.`;

let runs = [];
/** Name => Messwerte, für alle Läufe */
let loaded = {};
let answer = '';

/** Erzeugt ein Element mit Text und Attributen, für SVG mit Namensraum. */
function element(tag, attributes = {}, text = '', svg = false) {
    const node = svg ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
    Object.entries(attributes).forEach(([name, value]) => node.setAttribute(name, value));
    node.textContent = text;
    return node;
}

/** Runde Achsenwerte, die den Bereich abdecken. */
function ticks(min, max, count) {
    const raw = (max - min) / count || 1;
    const power = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= raw);
    const result = [];
    for (let value = Math.ceil(min / step - 1e-9) * step; value <= max + step * 1e-6; value += step) {
        result.push(value || 0); // ohne -0
    }
    return result;
}

/**
 * Eine Linie je Netz: Läufe derselben Art und Größe, die aufeinander aufbauen, hängen aneinander. Rechnet gerade ein
 * Lauf, ist seine Linie dick und kommt zuletzt, damit sie oben liegt.
 */
function allNets() {
    const kind = (name) => name.replace(/-v\d+$/, '');
    const before = (name) => {
        const start = runs.find((r) => r.name === name)?.config.start;
        return start && kind(start) === kind(name) && loaded[start] ? start : null;
    };
    const names = Object.keys(loaded).filter((name) => loaded[name].some((m) => m.h1));
    const ends = names.filter((name) => !names.some((other) => before(other) === name));
    const nets = ends.map((end) => {
        const chain = [end];
        while (before(chain[0])) {
            chain.unshift(before(chain[0]));
        }
        let played = 0;
        const points = chain.flatMap((name) => {
            const first = played;
            played += loaded[name].at(-1).rounds;
            return loaded[name].map((m) => ({ ...m, rounds: first + m.rounds }));
        });
        // Gibt es mehrere Linien derselben Art, unterscheidet sie erst die Version
        const single = ends.filter((other) => kind(other) === kind(end)).length === 1;
        return { name: single ? kind(end) : end, kind: kind(end), dash: !single && end !== ends.find((other) => kind(other) === kind(end)),
            time: loaded[chain[0]][0].time, thin: !runs.some((r) => r.running && chain.includes(r.name)), points };
    }).sort((a, b) => a.time - b.time); // nach Alter, damit ein neues Netz die Farben der übrigen nicht ändert
    const kinds = [...new Set(nets.map((net) => net.kind))];
    return nets.map((net) => ({ ...net, color: COLORS[kinds.indexOf(net.kind)] ?? '--muted' }))
        .sort((a, b) => b.thin - a.thin);
}

/** Muster für Legende und Hinweis. */
function key(series) {
    return element('span', { class: 'key', style: `border-top: 3px ${series.dash ? 'dashed' : 'solid'} var(${series.color})` });
}

function drawChart(chart, nets) {
    const lines = nets.map((net) => ({ ...net, points: net.points.filter((m) => chart.value(m)), value: (m) => m[net.name] }))
        .filter((net) => net.points.length);
    // Eine Zeile je Messung, mit dem Wert unter dem Namen des Netzes
    const rows = lines.flatMap(({ name, points }) => points.map((m) => ({ rounds: m.rounds, [name]: chart.value(m) })))
        .sort((a, b) => a.rounds - b.rounds);
    const box = element('section', { class: chart.wide ? 'chart wide' : 'chart' });
    box.append(element('h2', {}, chart.title), element('p', {}, chart.text));
    const legend = element('div', { class: 'legend' });
    lines.toSorted((a, b) => a.name.localeCompare(b.name)).forEach((s) => {
        const item = element('span');
        item.append(key(s), s.thin ? s.name : element('b', {}, s.name));
        legend.append(item);
    });
    box.append(legend);
    const plot = element('div', { class: 'plot' });
    box.append(plot);
    $('charts').append(box);

    if (!rows.length) {
        plot.append(element('p', {}, 'Noch keine Messung.'));
        return;
    }
    const [width, height] = [plot.clientWidth, chart.wide ? 420 : 220];
    const [left, right, top, bottom] = [44, 52, 12, 28];
    // Die ersten Messungen ungelernter Netze sind sehr schlecht; sie sollen den Rest nicht zusammendrücken.
    const bounds = rows.flatMap((m) => lines.map((s) => s.value(m)).filter(Boolean))
        .flatMap(([v, e = 0]) => [v - 2 * e, v + 2 * e]);
    const last = lines.map((s) => rows.findLast((m) => s.value(m))).map((m, i) => m && lines[i].value(m)[0])
        .filter((v) => v !== undefined);
    const base = chart.base ?? 0;
    let low = Math.min(...bounds, chart.zero ? base : Infinity);
    const high = Math.min(Math.max(...bounds, chart.zero ? base + 5 : -Infinity), chart.limit ?? Infinity);
    low = chart.sign ? Math.max(low, Math.min(-60, ...last.map((v) => v - 20))) : Math.max(low, 0);
    const lastX = rows.at(-1).rounds;
    const x = (rounds) => left + (rounds / lastX) * (width - left - right);
    const y = (value) => top + ((high - Math.min(Math.max(value, low), high)) / (high - low || 1)) * (height - top - bottom);
    const svg = element('svg', { viewBox: `0 0 ${width} ${height}`, height, role: 'img', 'aria-label': chart.title }, '', true);
    const add = (tag, attributes, text) => svg.appendChild(element(tag, attributes, text, true));

    ticks(low, high, chart.wide ? 8 : 5).forEach((value) => {
        add('line', { class: 'grid', x1: left, x2: width - right, y1: y(value), y2: y(value) });
        add('text', { x: left - 8, y: y(value) + 4, 'text-anchor': 'end' }, chart.sign ? signed(value) : number(value));
    });
    ticks(0, lastX, Math.max(2, Math.floor(width / 140))).forEach((value) => {
        add('text', { x: x(value), y: height - 6, 'text-anchor': 'middle' }, value ? million(value) : '0 Runden');
    });
    if (chart.zero) {
        add('line', { class: 'zero', x1: left, x2: width - right, y1: y(base), y2: y(base) });
        add('text', { x: width - right, y: y(base) + (y(base) > height - bottom - 20 ? -6 : 16), 'text-anchor': 'end' }, chart.zero);
    }
    lines.forEach((s) => {
        const points = rows.filter((m) => s.value(m)).map((m) => [x(m.rounds), ...s.value(m)]);
        if (!points.length) {
            return;
        }
        const path = (list) => list.map(([px, value]) => `${px.toFixed(1)},${y(value).toFixed(1)}`).join(' ');
        if (points[0][2] !== undefined && !s.thin) {
            const upper = points.map(([px, v, e]) => [px, v + 1.96 * e]);
            const lower = points.map(([px, v, e]) => [px, v - 1.96 * e]).reverse();
            add('polygon', { points: path([...upper, ...lower]), style: `fill: var(${s.color}); opacity: .14` });
        }
        add('polyline', { points: path(points), style: `fill: none; stroke: var(${s.color}); stroke-width: ${s.thin ? 2 : 3.5};
            stroke-dasharray: ${s.dash ? '7 5' : 'none'}; stroke-linejoin: round; stroke-linecap: round` });
        const [px, value] = points.at(-1);
        add('circle', { cx: px, cy: y(value), r: 4, style: `fill: var(${s.color}); stroke: var(--surface); stroke-width: 2` });
    });
    // Endwerte nur, wenn sie sich nicht überdecken
    const ends = lines.filter((s) => !s.thin).map((s) => rows.findLast((m) => s.value(m)) && [rows.findLast((m) => s.value(m)).rounds,
        s.value(rows.findLast((m) => s.value(m)))[0]]).filter(Boolean);
    ends.forEach(([rounds, value], i) => {
        if (ends.every(([, other], k) => k >= i || Math.abs(y(other) - y(value)) > 14)) {
            add('text', { x: x(rounds) + 8, y: y(value) + 4 }, chart.sign ? signed(value) : number(value));
        }
    });

    const hair = add('line', { class: 'grid', y1: top, y2: height - bottom, visibility: 'hidden' });
    const tip = element('div', { class: 'tip', hidden: '' });
    svg.addEventListener('pointermove', (event) => {
        const px = event.clientX - svg.getBoundingClientRect().left;
        const nearest = (list) => list.reduce((a, b) => (Math.abs(x(b.rounds) - px) < Math.abs(x(a.rounds) - px) ? b : a));
        const row = nearest(rows);
        hair.setAttribute('x1', x(row.rounds));
        hair.setAttribute('x2', x(row.rounds));
        hair.setAttribute('visibility', 'visible');
        tip.replaceChildren(element('div', {}, `${million(row.rounds)} Runden`));
        // Gemessen wird nicht überall nach denselben Runden: je Linie die nächste Messung, aber nicht über ihr Ende hinaus
        const found = lines.map((s) => [s, rows.filter((m) => s.value(m))])
            .filter(([, own]) => own.length && row.rounds <= own.at(-1).rounds).map(([s, own]) => [s, ...s.value(nearest(own))]);
        found.sort((a, b) => b[1] - a[1]).forEach(([s, value, error]) => {
            const line = element('div');
            const text = (chart.sign ? signed(value) : number(value)) + (error ? ` ± ${number(1.96 * error)}` : '');
            line.append(key(s), element('b', {}, `${text} ${chart.unit}`), ` ${s.name}`);
            tip.append(line);
        });
        tip.hidden = false;
        const place = x(row.rounds) + 12;
        tip.style.left = `${place + tip.offsetWidth > width ? place - tip.offsetWidth - 24 : place}px`;
    });
    svg.addEventListener('pointerleave', () => {
        tip.hidden = true;
        hair.setAttribute('visibility', 'hidden');
    });
    plot.append(svg, tip);
}

function draw() {
    const running = runs.filter((r) => r.running).map((r) => r.name);
    $('state').textContent = running.length ? `${running.join(', ')} rechnet.` : 'Es läuft kein Training.';

    $('charts').replaceChildren();
    const nets = allNets();
    CHARTS.forEach((chart) => drawChart(chart, nets));

    const range = (value, unit = '', sign = number) => (value ? `${sign(value[0])}${value[1] ? ` ± ${number(1.96 * value[1])}` : ''}${unit}` : '–');
    const line = (tag, cells) => {
        const row = element('tr');
        row.append(...cells.map((cell) => element(tag, {}, cell)));
        return row;
    };
    const rows = runs.map((r) => [r, loaded[r.name]?.at(-1), loaded[r.name]?.findLast((m) => m.h1)]).filter(([, , m]) => m)
        .sort(([, , a], [, , b]) => (b.won?.[0] ?? 0) - (a.won?.[0] ?? 0));
    $('table').replaceChildren(line('th', ['Lauf', 'gewonnene Partien', 'Punkte je Runde', 'kleines Tichu geschafft',
        'großes Tichu geschafft', 'Runden', 'Rechenzeit', 'Knoten je Schicht']), ...rows.map(([r, last, m]) => line('td', [r.name,
        range(m.won, ' %'), range(m.h1, '', signed), range(rate(m, 0), ' %'), range(rate(m, 2), ' %'), million(last.rounds),
        last.seconds < 3600 ? `${number(last.seconds / 60, 0)} min` : `${number(last.seconds / 3600)} h`, r.config.sizes.join(' · ')])));
}

/**
 * Balken je Agent am Ende seines Trainings.
 *
 * chart: value = [Wert, Fehler], base = Wert des heuristik-agent, sign = mit Vorzeichen.
 */
function drawAgents(versions, chart) {
    const list = versions.map((v) => [v, ...(chart.value(v) ?? [])]).filter(([, value]) => value !== undefined)
        .sort((a, b) => a[1] - b[1]);
    const least = Math.min(...list.map(([, value]) => value), 0);
    const range = Math.max(...list.map(([, value]) => value), 1) - least;
    const size = (value) => `calc((100% - 100px) * ${value / range})`; // 100px für die Zahl rechts
    const bars = element('div', { class: 'bars' });
    list.forEach(([v, value, error]) => {
        const bar = element('div', { class: 'bar', title: v.note });
        bar.append(element('i', { class: value < 0 ? 'minus' : '',
            style: `margin-left: ${size(Math.min(value, 0) - least)}; width: ${size(Math.abs(value))}` }),
            (chart.sign ? signed(value) : number(value)) + (error ? ` ± ${number(1.96 * error)}` : '') + chart.unit);
        bars.append(element('span', {}, v.name), bar);
    });
    const box = element('section', { class: 'chart' });
    box.append(element('h2', {}, chart.title), element('p', {}, chart.text), bars);
    return box;
}

/** Holt den Stand; zeichnet nur, wenn sich etwas geändert hat. */
async function reload() {
    const text = await (await fetch('?data')).text();
    if (text === answer) {
        return;
    }
    const data = JSON.parse(text);
    answer = text;
    runs = data.runs;
    loaded = Object.fromEntries(runs.filter((r) => r.metrics.length).map((r) => [r.name, r.metrics]));
    $('agents').replaceChildren(drawAgents(data.versions, { title: 'Alle Agenten: gewonnene Partien gegen den heuristik-agent',
        unit: ' %', text: 'Ganze Partien bis 1000 Punkte, 4000 je Agent.', value: (v) => v.won }),
    drawAgents(data.versions, { title: 'Alle Agenten: Punkte je Runde gegen den heuristik-agent', unit: '', sign: true,
        text: 'Mittlerer Vorsprung je Runde.', value: (v) => [v.points, v.error] }));
    draw();
}

addEventListener('resize', draw);

(async function loop() {
    try {
        await reload();
    } catch {
        // Seite nicht erreichbar; gleich noch einmal
    }
    setTimeout(loop, RELOAD);
})();
</script>
</body>
</html>
