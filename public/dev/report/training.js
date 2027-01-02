/**
 * Gemeinsamer Teil der Trainingsseiten training.php, training2.php und training3.php: Kurven, Balken und Tabellen.
 * Die Seiten selbst enthalten nur ihre Generationen und Texte.
 */

import { createTabs } from './tabs.js';

/** Verlauf im Training; value: Messung gegen den Gegner => [Wert, Fehler] oder undefined. */
const COURSES = [
    { title: 'Gewonnene Partien', unit: '%', base: 50, limit: 100, value: (m) => m.won, exact: 'Ganze Partien bis 1000 Punkte, genau gemessen.',
        text: ['Ganze Partien bis 1000 Punkte, 800 je Messung.', 'X-Achse: gespielte Trainingsrunden (Überwachtes Lernen zählt nicht mit).'] },
    { title: 'Punkte je Runde', unit: 'Punkte', sign: true, base: 0, value: (m) => m.points, exact: 'Mittlerer Vorsprung je Runde, genau gemessen.',
        text: ['Mittlerer Vorsprung je Runde.', 'X-Achse: gespielte Trainingsrunden (Überwachtes Lernen zählt nicht mit).'] },
];

/** Weitere Balken am Ende eines Schritts, nur wenn gemessen; value: Eintrag aus versions.json => [Wert, Fehler]. */
const EXTRAS = [
    { title: 'Gewonnene Partien gegen den Menschenkenner', unit: ' %', value: (v) => v.human,
        text: ['Der Menschenkenner spielt wie gute Menschen der Brettspielwelt. 50 % = gleich stark.'] },
    { title: 'Fehler', unit: '', digits: 3, value: (v) => v.error && [v.error],
        text: ['0 = wählt immer wie gute Menschen, wo sie sich einig sind, 1 = nie. Kleiner ist besser. Ein Unterschied von 0,01 kann Zufall sein.'] },
];

/** Erklärung über der Tabelle der Agenten */
const NAMING = [
    'Die Zahl im Namen eines Netzes ist die Zahl der gelernten Werte in Tausend. v1, v2 usw. zählen die aufeinander aufbauenden Läufe. Ändert sich die Zahl der Werte, beginnt die Version wieder bei v1.',
    'Gesamt: Runden und Zeit samt allen Läufen davor, unabhängig von der Version. Ein Vortraining mit menschlichen Partien wird nicht mitgezählt.',
];

const RELOAD = 5000;

/** Farbe je Art und Größe, z. B. behavior-selfplay-144k. */
const COLORS = ['--blue', '--orange', '--aqua', '--yellow', '--magenta', '--green', '--violet', '--red'];
/** Farbe der Kontrolle, in allen Diagrammen dieselbe. */
const CONTROL = '--gray';

export const $ = (id) => document.getElementById(id);
export const number = (value, digits = 1) => value.toLocaleString('de-DE', { maximumFractionDigits: digits });
export const signed = (value) => (value > 0 ? '+' : value < 0 ? '−' : '') + number(Math.abs(value));
const million = (rounds) => `${number(rounds / 1e6, 2)} Mio.`;

/**
 * Je Generation ein Kartenreiter: Verlauf im Training, Vergleich am Ende, einzelne Entscheidungen.
 *
 * number: Nummer der Generation; goal: Ziel, darunter text; key: Messwerte gegen diesen Gegner (heuristic oder match);
 * opponent: Gegner aller Messungen, steht in der Kachel Referenz;
 * steps: Schritte mit eigener Überschrift, je Schritt names = seine Netze, compare = Netze zum Vergleich, from, control = Netz der Kontrolle (graue Linie), follows = { Netz: Lauf, den seine Linie fortsetzt }, games = Partien je Messung (sonst 800), short = Gegner der Kurven, falls anders, conclusion und bei Bedarf info = [Titel, Text], learner = { name: Menschenkenner, dessen Lernkurve gezeigt wird, text: warum es eine neue Version gibt }, und criteria = Werte für drawCriteria() (auch für die ganze Generation); ein neuer Lauf erscheint erst, wenn er hier steht;
 * untrained = true: Agenten, die nicht lernen, also ohne Kurven und nur mit Punkten je Runde;
 * way: der Kandidat nach jedem Schritt;
 * notes: Erklärungen unter den einzelnen Entscheidungen; duel: direkter Vergleich zweier Netze; conclusion: Fazit am Ende;
 * limit: Alles nur bis zu so vielen gelernten Runden zeigen, gemessen mit --rounds (early in versions.json);
 * sameBombs: Am Ende gemessen mit der Referenz als Entscheider über Bomben bei allen Netzen (sameBombs in versions.json);
 * from: Die Kurven beginnen bei so vielen Runden und zählen die Runden der früheren Versionen mit;
 * compare: Netze aus einer anderen Generation, die in den Balken zum Vergleich stehen.
 * parts: Unterkapitel mit eigener Überschrift (title), aufgebaut wie eine Generation ohne Schritte; Ziel und Referenz stehen nur einmal oben;
 * motive: Idee & Motivation, dead: Sackgassen, je Versuch [Versuch, Idee, Ergebnis]; beides je Schritt, Unterkapitel oder Generation;
 * steps darf leer sein, dann ist die Generation erst geplant (state = anderer Text dazu); ohne conclusion läuft der Schritt oder die Generation noch.
 */
let generations = [];
/** Gegner der Messungen */
let reference = '';
/** Weitere Kartenreiter: { id, title, draw } */
let others = [];

let runs = [];
/** Alle Agenten mit den Messwerten am Ende */
let versions = [];
/** Versäumte Tichus je Agent und für gute Spieler der Brettspielwelt */
let missed = [];
/** Name => Messwerte, für alle Läufe */
let loaded = {};
/** Endbewertung an gemischten Tischen (arena.py) */
export let arena = null;
/** Endbewertung von Teil 2 */
export let arena2 = null;

/** Direktes Duell der KI am Tisch gegen den Anwärter, samt Spielverhalten beider */
export let duel = null;

/** Turnier des Probespielers gegen dasselbe Netz ohne Probespiele */
export let duel2 = null;

/** Skala von Zufall bis Hellseher */
export let scale = null;
let answer = '';
/** Offener Kartenreiter */
let open = '';

/** Erzeugt ein Element mit Text und Attributen, für SVG mit Namensraum. */
export function element(tag, attributes = {}, text = '', svg = false) {
    const node = svg ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
    Object.entries(attributes).forEach(([name, value]) => node.setAttribute(name, value));
    node.textContent = text;
    return node;
}

/** Ein Absatz je Text; texts: Text oder Liste von Texten, [Text, Text, ...] = jeder zweite ist fett. */
export function paragraphs(texts) {
    return [texts].flat().map((text) => {
        const paragraph = element('p');
        paragraph.append(...[text].flat().map((part, i) => (i % 2 ? element('b', {}, part) : part)));
        return paragraph;
    });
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
 * Eine Linie je Netz: Läufe derselben Art und Größe, die aufeinander aufbauen, hängen aneinander.
 * In einem Schritt (names) zeigt jede Linie nur den eigenen Lauf, damit alle an derselben Stelle beginnen, außer follows nennt den Lauf davor.
 * Reichen die Farben nicht, geht es mit denselben Farben gestrichelt weiter. Gezeigt werden höchstens doppelt so viele Netze, wie es Farben gibt,
 * die jüngsten zuerst; am Ende gemessene Netze stehen alle in den Balken.
 *
 * generation: Eintrag aus generations
 */
function allNets({ number, names: own, key, from, limit = Infinity, follows, control }) {
    const before = (name) => {
        if (own) {
            return follows?.[name] ?? null;
        }
        const start = runs.find((r) => r.name === name)?.config.start;
        return start && kind(start) === kind(name) && (from || generationOf(start) === generationOf(name)) && loaded[start] ? start : null;
    };
    const names = Object.keys(loaded).filter((name) => loaded[name].some((m) => m[key]) && (own ? own.includes(name) : generationOf(name) === number));
    const ends = names.filter((name) => !names.some((other) => before(other) === name));
    const nets = ends.map((end) => {
        const chain = [end];
        while (before(chain[0])) {
            chain.unshift(before(chain[0]));
        }
        // Ein erweitertes Netz zählt ab den Runden des Netzes weiter, aus dem es entstanden ist
        let played = from ? totals(chain[0]).rounds - loaded[chain[0]].at(-1).rounds : 0;
        const points = chain.flatMap((name) => {
            const first = played;
            played += loaded[name].at(-1).rounds;
            return loaded[name].filter((m) => m[key]).map((m) => ({ ...m[key], rounds: first + m.rounds }));
        }).filter((m) => m.rounds >= (from ?? 0) && m.rounds <= limit);
        // Die Version steht dabei, wenn es mehrere Linien derselben Art gibt oder v1 in einer anderen Generation ist
        const single = ends.filter((other) => kind(other) === kind(end)).length === 1;
        return { name: !from && single && chain[0].endsWith('-v1') ? kind(end) : end, runs: chain, kind: kind(end), control: end === control, dash: !single && end !== ends.find((other) => kind(other) === kind(end)),
            time: loaded[chain[0]][0].time, points };
    }).sort((a, b) => a.time - b.time); // nach Alter, damit ein neues Netz die Farben der übrigen nicht ändert
    const kinds = [...new Set(nets.filter((net) => !net.control).map((net) => net.kind))];
    const shown = kinds.slice(-2 * COLORS.length);
    return nets.filter((net) => net.control || shown.includes(net.kind))
        .map((net) => ({ ...net, dash: net.dash || kinds.indexOf(net.kind) >= COLORS.length,
            color: net.control ? CONTROL : COLORS[kinds.indexOf(net.kind) % COLORS.length] }));
}

/** Name ohne Version. */
function kind(name) {
    return name.replace(/-v\d+$/, '');
}

/** Generation eines Laufs; ein neuer, noch nicht beschriebener Lauf gehört zur jüngsten. */
function generationOf(name) {
    return versions.find((v) => v.name === name)?.generation ?? generations.at(-1).number;
}

/** Muster für Legende und Hinweis. */
function key(series) {
    return element('span', { class: 'key', style: `border-top: 3px ${series.dash ? 'dashed' : 'solid'} var(${series.color})` });
}

/**
 * Kurven.
 *
 * chart: Eintrag aus COURSES, dazu zero = Beschriftung des Gegners und from wie in generations, bei Bedarf wide = ganze Breite und label = Beschriftung eines Werts der X-Achse;
 * others: Agenten ohne Training als waagerechte Linien. parent muss schon auf der Seite stehen, sonst fehlt die Breite.
 */
export function drawChart(parent, chart, nets, others = []) {
    const lines = nets.map((net) => ({ ...net, points: net.points.filter((m) => chart.value(m)), value: (m) => m[net.name] }))
        .filter((net) => net.points.length);
    // Eine Zeile je Messung, mit dem Wert unter dem Namen des Netzes
    const rows = lines.flatMap(({ name, points }) => points.map((m) => ({ rounds: m.rounds, [name]: chart.value(m) })))
        .sort((a, b) => a.rounds - b.rounds);
    const box = element('section', { class: chart.wide ? 'chart wide' : 'chart' });
    box.append(element('h2', {}, chart.title), ...paragraphs(chart.text));
    const legend = element('div', { class: 'legend' });
    lines.toSorted((a, b) => a.name.localeCompare(b.name)).forEach((s) => {
        const item = element('span');
        item.append(key(s), s.control ? `${s.name} (Kontrolle)` : s.name);
        legend.append(item);
    });
    box.append(legend);
    const plot = element('div', { class: 'plot' });
    box.append(plot);
    parent.append(box);

    if (!rows.length) {
        plot.append(element('p', {}, 'Noch keine Messung.'));
        return;
    }
    const [width, height] = [plot.clientWidth, 320];
    const [left, right, top, bottom] = [44, 52, 12, 28];
    // Die ersten Messungen ungelernter Netze sind sehr schlecht; sie sollen den Rest nicht zusammendrücken.
    const bounds = rows.flatMap((m) => lines.map((s) => s.value(m)).filter(Boolean))
        .flatMap(([v, e = 0]) => [v - 2 * e, v + 2 * e]);
    const last = lines.map((s) => rows.findLast((m) => s.value(m))).map((m, i) => m && lines[i].value(m)[0])
        .filter((v) => v !== undefined);
    const base = chart.base ?? 0;
    let low = Math.min(...bounds, ...others.map(({ value }) => value), chart.zero ? base : Infinity);
    const high = Math.min(Math.max(...bounds, chart.zero ? base + 5 : -Infinity), chart.limit ?? Infinity);
    low = chart.sign ? Math.max(low, Math.min(-60, ...last.map((v) => v - 20))) : Math.max(low, 0);
    const lastX = rows.at(-1).rounds;
    const firstX = chart.from ?? 0;
    const x = (rounds) => left + ((rounds - firstX) / (lastX - firstX)) * (width - left - right);
    const y = (value) => top + ((high - Math.min(Math.max(value, low), high)) / (high - low || 1)) * (height - top - bottom);
    const svg = element('svg', { viewBox: `0 0 ${width} ${height}`, height, role: 'img', 'aria-label': chart.title }, '', true);
    const add = (tag, attributes, text) => svg.appendChild(element(tag, attributes, text, true));

    ticks(low, high, 7).forEach((value) => {
        add('line', { class: 'grid', x1: left, x2: width - right, y1: y(value), y2: y(value) });
        add('text', { x: left - 8, y: y(value) + 4, 'text-anchor': 'end' }, chart.sign ? signed(value) : number(value));
    });
    ticks(firstX, lastX, Math.max(2, Math.floor(width / 140))).forEach((value) => {
        add('text', { x: x(value), y: height - 6, 'text-anchor': 'middle' }, chart.label ? chart.label(value) : value ? million(value) : '0 Runden');
    });
    if (chart.zero) {
        add('line', { class: 'zero', x1: left, x2: width - right, y1: y(base), y2: y(base) });
        add('text', { x: width - right, y: y(base) + (others.length || y(base) > height - bottom - 20 ? -6 : 16), 'text-anchor': 'end' }, chart.zero);
    }
    others.forEach(({ name, value }) => {
        const [py, sign] = [y(value), chart.sign ? signed : number];
        add('line', { class: 'other', x1: left, x2: width - right, y1: py, y2: py });
        add('text', { x: width - right, y: py + (py > height - bottom - 20 ? -6 : 16), 'text-anchor': 'end' },
            `${name}: ${sign(value)}${value < low ? ' (außerhalb)' : ''}`);
    });
    lines.forEach((s) => {
        const points = rows.filter((m) => s.value(m)).map((m) => [x(m.rounds), ...s.value(m)]);
        if (!points.length) {
            return;
        }
        const path = (list) => list.map(([px, value]) => `${px.toFixed(1)},${y(value).toFixed(1)}`).join(' ');
        add('polyline', { points: path(points), style: `fill: none; stroke: var(${s.color}); stroke-width: 2;
            stroke-dasharray: ${s.dash ? '7 5' : 'none'}; stroke-linejoin: round; stroke-linecap: round` });
        const [px, value] = points.at(-1);
        add('circle', { cx: px, cy: y(value), r: 4, style: `fill: var(${s.color}); stroke: var(--surface); stroke-width: 2` });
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
        tip.replaceChildren(element('div', {}, chart.label ? chart.label(row.rounds) : `${million(row.rounds)} Runden`));
        // Gemessen wird nicht überall nach denselben Runden: je Linie die nächste Messung, aber nicht über ihr Ende hinaus
        const found = lines.map((s) => [s, rows.filter((m) => s.value(m))])
            .filter(([, own]) => own.length && row.rounds <= own.at(-1).rounds).map(([s, own]) => [s, ...s.value(nearest(own))]);
        found.sort((a, b) => b[1] - a[1]).forEach(([s, value, error]) => {
            const line = element('div');
            const text = (chart.sign ? signed(value) : number(value)) + (error ? ` ± ${number(1.96 * error)}` : '');
            line.append(key(s), element('b', {}, `${text} ${chart.unit}`), ` ${s.name}${s.control ? ' (Kontrolle)' : ''}`);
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

/** Zeichnet den offenen Kartenreiter; verborgen hätten die Kurven keine Breite. */
function draw() {
    const running = runs.filter((r) => r.running).map((r) => r.name);
    $('state').textContent = running.length ? `${running.join(', ')} rechnet.` : 'Es läuft kein Training.';

    const other = others.find((tab) => tab.id === open);
    if (other) {
        other.draw();
        return;
    }
    const generation = generations.find((g) => open === `generation-${g.number}`);
    if (generation.steps) {
        drawSteps(generation);
        return;
    }
    $(open).replaceChildren();
    if (!generation.parts) {
        drawWhole(generation);
        return;
    }
    const start = element('div', { class: 'charts' });
    start.append(drawText('Ziel', generation.goal), drawText('Referenz', generation.opponent));
    $(open).append(start);
    generation.parts.forEach((part) => {
        $(open).append(element('h2', { class: 'step' }, part.title));
        drawWhole(part);
    });
}

/** Zeichnet eine Generation ohne Schritte oder ein Unterkapitel unter das, was im offenen Reiter schon steht. */
function drawWhole(generation) {
    const { goal, text = [], number: current, key, opponent, short, from, limit, sameBombs, notes, duel, conclusion, compare = [], motive, dead } = generation;
    const nets = allNets(generation);
    const box = element('div', { class: 'charts' });
    $(open).append(box);
    if (goal) {
        box.append(drawText('Ziel', [goal, ...text]));
    }
    box.append(...drawMotive(motive));
    // Agenten ohne Lauf haben keinen Verlauf; der heuristik-v1 ist selbst der Gegner
    const withReference = (name) => name === reference && key === 'match';
    const agents = versions.filter((v) => v[key] && (v.generation === current || withReference(v.name) || compare.includes(v.name)))
        .map((v) => ({ ...v, [key]: (limit && v.early) || (sameBombs && v.sameBombs) || v[key] }));
    const untrained = agents.filter((v) => v[key].won && !loaded[v.name] && !v.name.startsWith('heuristik'));
    box.append(describeAgents(versions.filter((v) => v.generation === current), nets, limit));
    if (opponent) {
        box.append(drawText('Referenz', opponent));
    }
    const curveNote = sameBombs ? ['Im Training entschied bei den drei Netzen der heuristik-v1 über Bomben. Deshalb enden die Kurven etwas höher als die Balken darunter.'] : [];
    const barNote = sameBombs ? ['Über Bomben außer der Reihe entscheidet bei allen Netzen die Referenz. So zeigt sich, was die neuen Eingaben allein bringen.'] : [];
    COURSES.forEach((chart) => drawChart(box, { ...chart, text: [...chart.text, ...curveNote], from, 
        zero: `${short}: ${chart.base}${chart.sign ? '' : ' %'}` }, nets, untrained.map((v) => ({ name: v.name, value: chart.value(v[key])[0] }))));
    // Lange Namen lassen neben sich keinen Platz für die Balken
    const wide = agents.some((v) => v.name.length > 40);
    COURSES.forEach((chart) => box.append(drawAgents(agents, { ...chart, wide, title: `${limit ? `Nach ${million(limit)} Runden` : 'Am Ende des Trainings'}: ${chart.title}`,
        text: [chart.exact, ...barNote],
        unit: chart.sign ? '' : ' %', value: (v) => chart.value(v[key]) })));
    if (duel) {
        box.append(drawAgents(Object.entries(duel.won).map(([name, won]) => ({ name, won, note: '' })), { title: 'Direkter Vergleich', wide: true, unit: ' %',
            text: `${number(duel.games)} ganze Partien gegeneinander. Gewonnene Partien je Netz, bei 50 % sind beide gleich stark.`, value: (v) => v.won }));
    }
    // Agenten ohne Netz haben keinen Lauf, ihre Messung steht in versions.json; Reihenfolge wie in der Tabelle der Agenten
    const measured = versions.map((v) => runs.find((r) => r.name === v.name) ?? v);
    box.append(drawDecisions(measured.filter((r) => generationOf(r.name) === current || withReference(r.name)), key === 'match' ? reference : 'heuristik-v1', limit, notes, sameBombs));
    box.append(drawMissed(agents.map((v) => v.name), limit), ...drawDead(dead));
    if (conclusion) {
        box.append(drawText('Fazit', conclusion));
    }
}

/** Zeichnet eine Generation in Schritten und am Ende den Weg vom Ausgangsnetz zum ausgewählten Netz. */
function drawSteps({ goal, text, opponent, steps, state, way, criteria, conclusion, motive, dead, ...generation }) {
    const start = element('div', { class: 'charts' });
    start.append(drawText('Ziel', [goal, ...text]), ...drawMotive(motive), drawText('Referenz', opponent));
    $(open).replaceChildren(start);
    if (!steps.length) {
        start.append(drawText('Stand', state ?? 'Geplant, noch kein Training.'));
        return;
    }

    const find = (list) => versions.filter((v) => list.includes(v.name));
    const bars = (box, agents, title, keep = false) => {
        COURSES.filter((chart) => agents.some((v) => v.match && chart.value(v.match))).forEach((chart) => box.append(drawAgents(agents.filter((v) => v.match), { ...chart, keep, title: `${title}: ${chart.title}`, text: chart.exact,
            unit: chart.unit === '%' ? ' %' : '', value: (v) => chart.value(v.match) })));
        EXTRAS.filter((chart) => agents.some((v) => chart.value(v)))
            .forEach((chart) => box.append(drawAgents(agents, { ...chart, keep, wide: true, title: `${title}: ${chart.title}` })));
    };
    steps.forEach((step) => {
        const box = element('div', { class: 'charts' });
        $(open).append(element('h2', { class: 'step' }, step.title), box);
        box.append(...drawMotive(step.motive));
        if (step.info) {
            const tile = drawText(...step.info);
            tile.classList.toggle('wide', !step.learner || Boolean(step.learner.text)); // Ohne eigenen Text steht die Lernkurve daneben
            box.append(tile);
        }
        if (step.learner) {
            const { name, text } = step.learner;
            if (text) {
                const tile = drawText('Neue Version des Menschenkenners', text);
                tile.classList.remove('wide');
                box.append(tile);
            }
            drawLearning(box, name);
        }
        if (!find(step.names).length) {
            return; // Das Netz lernt noch nicht
        }
        const nets = step.curve ? step.names.filter((name) => loaded[name]).map((name, i) => ({ name, runs: [name], color: COLORS[i], points: loaded[name] }))
            : allNets({ ...generation, ...step });
        box.append(describeAgents(find(step.names), nets, undefined, []));
        if (step.curve) {
            drawChart(box, { ...step.curve, wide: true }, nets);
        }
        (step.untrained || step.curve ? [] : COURSES).forEach((chart) => drawChart(box, { ...chart, text: chart.text.map((text) => text.replace('800 je', `${number(step.games ?? 800)} je`)), from: step.from, zero: `${step.short ?? generation.short}: ${chart.base}${chart.sign ? '' : ' %'}` }, nets));
        if (find(step.names).some((v) => v.match)) {
            bars(box, find([...step.compare, ...step.names]), step.untrained ? 'Messung' : 'Am Ende');
        }
        box.append(...(step.bars ?? []).map(({ agents, ...chart }) => drawAgents(agents.map(([name, ...value]) => ({ name, note: '', value })), { keep: true, ...chart, value: (v) => v.value })));
        if (step.criteria) {
            box.append(drawCriteria(...step.criteria));
        }
        box.append(...drawDead(step.dead));
        if (step.conclusion) {
            box.append(drawText('Fazit', step.conclusion));
        }
    });

    if (!conclusion) {
        return;
    }
    const box = element('div', { class: 'charts' });
    $(open).append(element('h2', { class: 'step' }, 'Zusammenfassung'), box);
    bars(box, find(way), 'Kandidaten', true);
    box.append(drawDecisions(way.map((name) => runs.find((r) => r.name === name)).filter(Boolean), reference), drawMissed([reference, ...way]),
        ...(criteria ? [drawCriteria(...criteria)] : []), drawText('Fazit', conclusion));
}

/** Lernkurve beim überwachten Lernen: Wie oft wählte der Mensch in zurückgehaltenen Partien etwas anderes, als das Netz am höchsten bewertet? */
function drawLearning(parent, name) {
    drawChart(parent, { title: 'Lernkurve des Menschenkenners', unit: '%', value: (m) => [100 - m.agree],
        text: ['Y-Achse: Fehler in Prozent (0 % ist unerreichbar, weil die Spieler oft uneinig sind).',
            'X-Achse: menschliche Runden, aus denen das Netz gelernt hat.'] },
        [{ name, color: COLORS[0], points: loaded[name]?.filter((m) => m.agree) ?? [] }]);
}

/** Kachel nur mit Überschrift und Text. */
export function drawText(title, text) {
    const box = element('section', { class: 'chart wide' });
    box.append(element('h2', {}, title), ...paragraphs(text));
    return box;
}

/** Kachel: warum es diesen Schritt gab; leer, wenn nichts angegeben ist. */
function drawMotive(motive) {
    return motive ? [drawText('Idee & Motivation', motive)] : [];
}

/** Kachel mit den Versuchen, die nicht weiterverfolgt wurden; dead: je Versuch [Versuch, Idee, Ergebnis]. */
function drawDead(dead) {
    if (!dead) {
        return [];
    }
    const table = element('table');
    table.append(row('th', ['Versuch', 'Idee', 'Ergebnis'].map((title) => [title, 'text'])), ...dead.map((cells) => row('td', cells.map((cell) => [cell, 'text']))));
    const scroll = element('div', { class: 'scroll dead' });
    scroll.append(table);
    const box = element('section', { class: 'chart wide' });
    box.append(element('h2', {}, 'Sackgassen und Fehlversuche'), scroll);
    return [box];
}

/** Tabellenzeile; cells: Text oder [Text, Klasse]. */
export function row(tag, cells) {
    const tr = element('tr');
    tr.append(...cells.map((cell) => (Array.isArray(cell) ? element(tag, { class: cell[1] }, cell[0]) : element(tag, {}, cell))));
    return tr;
}

/** Zelle für [Wert, Standardfehler]: farbig, wenn der Unterschied kein Zufall ist. */
function effect([value, error]) {
    const text = error || value ? `${signed(value)} ± ${number(1.96 * error)}` : '0';
    const sure = Math.abs(value) > 1.96 * error && error > 0;
    return [text, sure ? (value > 0 ? 'good' : 'bad') : ''];
}

/**
 * Gelernte Runden und Rechenzeit samt allen Läufen davor, unabhängig von der Version. Ein Vortraining (behavior-144k-v1)
 * zählt nicht mit. limit: nur bis zu so vielen Runden; null = hat nicht gelernt.
 */
function totals(name, limit = Infinity) {
    if (!loaded[name]) {
        return null;
    }
    const start = runs.find((r) => r.name === name)?.config.start;
    const before = (start && !/^(behavior-\d|cheater-402k-v1$)/.test(start) && totals(start)) || { rounds: 0, seconds: 0 };
    const last = loaded[name].findLast((m) => before.rounds + m.rounds <= limit) ?? loaded[name][0];
    return { rounds: before.rounds + last.rounds, seconds: before.seconds + last.seconds };
}

/** Tabelle: was jeder Agent ist, wie sein Netz aufgebaut ist und wie lange es gelernt hat; nets: Linien der Kurven, ihre Farbe steht vor dem Namen. */
function describeAgents(agents, nets, limit, texts = NAMING) {
    const table = element('table');
    table.append(row('th', ['Agent', ['Beschreibung', 'text'], 'Schichten', 'Runden gesamt', 'Rechenzeit gesamt']), ...agents.map((v) => {
        const last = totals(v.name, limit);
        const line = nets.find((net) => net.runs.includes(v.name));
        const tr = row('td', [v.name, [v.note, 'text'], (runs.find((r) => r.name === v.name)?.config.sizes ?? v.sizes)?.join(' – ') ?? '–',
            last ? million(last.rounds) : '–',
            !last ? '–' : last.seconds < 3600 ? `${number(last.seconds / 60, 0)} min` : `${number(last.seconds / 3600)} h`]);
        tr.cells[0].prepend(line ? key(line) : element('span', { class: 'key', style: 'visibility: hidden' })); // Ohne Linie bleibt der Platz frei
        return tr;
    }));
    const scroll = element('div', { class: 'scroll' });
    scroll.append(table);
    const box = element('section', { class: 'chart wide' });
    box.append(element('h2', {}, 'Die Agenten'), ...paragraphs(texts), scroll);
    return box;
}

/** Einzelne Entscheidungen: eine Zeile je Netz, eine Spalte je Art der Entscheidung; by = der Vergleich, limit, notes und sameBombs wie in generations. */
function drawDecisions(list, by, limit, notes = [], sameBombs = false) {
    // Mit limit gilt der ältere Stand (--rounds), falls er gemessen ist
    const pick = (measured) => {
        const all = measured.filter((d) => d.by === by);
        const early = all.filter((d) => d.rounds);
        return limit && early.length ? early : all.filter((d) => !d.rounds);
    };
    const rows = list.flatMap((r) => pick(r.decisions ?? []).map((d) => ({ name: r.name, ...d })));
    // Reihenfolge der Spalten vom Agenten mit den meisten Entscheidungen
    const kinds = Object.keys(rows.toSorted((a, b) => Object.keys(b.kinds).length - Object.keys(a.kinds).length)[0]?.kinds ?? {})
        .filter((kind) => !sameBombs || kind !== 'Bombe außer der Reihe');
    const table = element('table');
    table.append(row('th', ['Agent', ...kinds]), ...rows.map((d) => row('td', [d.name,
        ...kinds.map((kind) => (d.kinds[kind] ? effect(d.kinds[kind].points) : '–'))])));
    const scroll = element('div', { class: 'scroll' });
    scroll.append(rows.length ? table : element('p', {}, 'Noch keine Messung.'));
    const box = element('section', { class: 'chart wide' });
    box.append(element('h2', {}, 'Einzelne Entscheidungen'), ...paragraphs([`Wie viele Punkte je Runde es bringt, dass der Agent diese
        Entscheidung trifft und nicht ${by}.`, `Grün: Der Agent entscheidet besser, rot: schlechter.`]), scroll, ...paragraphs(notes));
    return box;
}

/** Versäumte Tichus: eine Zeile je Agent, zuerst gute Menschen zum Vergleich; limit wie in generations. */
function drawMissed(names, limit) {
    const find = (name) => missed.find((m) => m.name === name && (m.rounds ?? undefined) === (loaded[name] ? limit : undefined));
    const value = ([mean, error], digits = 1) => `${number(mean, digits)} ± ${number(1.96 * error, digits)}`;
    const table = element('table');
    table.append(row('th', ['Agent', 'Ansagen', 'davon geschafft', 'Erster ohne Ansage', 'davon klar versäumt', 'Verlust je versäumtem Tichu']),
        ...['menschen', ...names].map(find).filter(Boolean).map((m) => row('td', [m.name === 'menschen' ? 'gute Menschen' : m.name, value(m.announced),
            m.made === null ? '–' : `${number(m.made, 0)} %`, value(m.first), value(m.missed), `${value(m.loss, 0)} Punkte`])));
    const scroll = element('div', { class: 'scroll' });
    scroll.append(table);
    const box = element('section', { class: 'chart wide' });
    box.append(element('h2', {}, 'Versäumte Tichus'), ...paragraphs(['Je 100 Runden, alle vier Spieler zusammen. Jeder Agent spielt gegen sich selbst.',
        `Klar versäumt: Ein Spieler wird ohne Ansage Erster, und mit seinem Blatt hätte er ein Tichu in mindestens 60 % der Fälle geschafft, auch wenn die Karten der
            anderen neu gemischt werden. Sonst war es eher Glück.`]), scroll);
    return box;
}

/**
 * Zwei Spalten je Netz, eine Zeile je Kriterium; bei zwei Netzen dazu, welche das zweite gezielt geübt hat.
 * @param {string[]} names Ein oder zwei Läufe, der letzte bestimmt die Zeilen
 * @param {string[]} titles Überschrift über den Spalten der beiden Läufe; bei nur einem Lauf leer
 * @param {string} text Was verglichen wird, darf leer sein
 * @param {string[]} intro Steht vor der Erklärung der Spalten
 * @param {string[]} notes Deutung, steht unter der Tabelle
 * @param {{title: string, rename: Object<string, string>}} options Überschrift; Lauf => Name in der Tabelle
 */
export function drawCriteria(names, titles, text, intro = [], notes = [], { title = 'Wann spielt das Netz unüblich?', rename = {}, source = runs, between = false } = {}) {
    const list = names.map((name) => source.find((r) => r.name === name && r.criteria)).filter(Boolean);
    const last = list.at(-1);
    // Die ersten 26 Kriterien gab es schon bei 3.3, geübte spätere kamen mit 3.8 dazu
    const trained = (i) => (last.config.cases?.includes(i) ? `seit ${i < 26 ? '3.3' : '3.8'}` : '');
    const groups = element('tr');
    groups.append(element('th', { colspan: 2 }), ...titles.map((title) => element('th', { colspan: 2, class: 'group' }, title)), element('th'));
    const share = (value) => (value === null ? '–' : `${number(value)} %`);
    // Größte Abweichung zuerst: zwischen den beiden Netzen (between) oder zwischen Mensch und dem letzten Netz
    const find = (r, odd) => r.criteria.criteria.find((other) => other.odd === odd);
    const gap = (s) => {
        const from = between ? find(list[0], s.odd)?.share : s.human;
        return from === null || from === undefined ? -1 : Math.abs(s.share - from);
    };
    const ordered = (last?.criteria.criteria ?? []).map((s, i) => [s, i]).sort(([a], [b]) => gap(b) - gap(a));
    const table = element('table');
    table.append(...(titles.length ? [groups] : []), row('th', [['Unüblich', 'text'], 'Mensch', ...list.flatMap((r) => [rename[r.name] ?? r.name, 'Wirkung']), ...(titles.length ? ['Gezielt geübt'] : [])]),
        ...ordered.map(([s, i]) => {
            const same = list.map((r) => find(r, s.odd));
            return row('td', [[s.odd, 'text'], share(s.human),
                ...same.flatMap((o) => (o ? [share(o.share), o.points ? effect(o.points) : '–'] : ['–', '–'])), ...(titles.length ? [trained(i)] : [])]);
        }));
    const scroll = element('div', { class: 'scroll' });
    scroll.append(table);
    const box = element('section', { class: 'chart wide' });
    box.append(element('h2', {}, title), ...paragraphs([...intro,
        'Spalte „Mensch“: Die Werte stammen aus der Stichprobe der Brettspielwelt-Datenbank.',
        'Wirkung: Punkte, die dieses Spielverhalten bringt (gegenüber es nicht zu tun), geprüft durch zweimaliges Zuendespielen derselben Runde. Rot heißt: Das Unübliche schadet.',
        `Sortiert nach dem Unterschied zwischen ${between ? names.map((name) => rename[name] ?? name).join(' und ') : `Mensch und ${titles.at(-1) ?? 'KI'}`}, der größte zuerst.`,
        text].filter(Boolean)), scroll, ...paragraphs(notes));
    return box;
}

/**
 * Balken je Agent am Ende seines Trainings.
 *
 * chart: value = [Wert, Fehler], sign = mit Vorzeichen, wide = über die ganze Breite, keep = Reihenfolge behalten statt nach Wert.
 */
export function drawAgents(agents, chart) {
    const list = agents.map((v) => [v, ...(chart.value(v) ?? [])]).filter(([, value]) => value !== undefined)
        .sort((a, b) => (chart.keep ? 0 : a[1] - b[1]));
    const least = Math.min(...list.map(([, value]) => value), 0);
    const range = Math.max(...list.map(([, value]) => value), chart.digits ? 0 : 1) - least;
    const size = (value) => `calc((100% - 100px) * ${value / range})`; // 100px für die Zahl rechts
    const bars = element('div', { class: 'bars' });
    list.forEach(([v, value, error]) => {
        const bar = element('div', { class: 'bar', title: v.note });
        bar.append(element('i', { class: value < 0 ? 'minus' : '',
            style: `margin-left: ${size(Math.min(value, 0) - least)}; width: ${size(Math.abs(value))}` }),
            (chart.sign ? signed(value) : number(value, chart.digits)) + (error ? ` ± ${number(1.96 * error)}` : '') + chart.unit);
        bars.append(element('span', {}, v.name), bar);
    });
    const box = element('section', { class: chart.wide ? 'chart wide' : 'chart' });
    box.append(element('h2', {}, chart.title), ...paragraphs(chart.text), bars);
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
    versions = data.versions;
    missed = data.missed;
    arena = data.arena;
    arena2 = data.arena2;
    duel = data.duel;
    duel2 = data.duel2;
    scale = data.scale;
    const y = scrollY; // beim Neuzeichnen ist die Seite kurz leer und spränge sonst nach oben
    draw();
    scrollTo(0, y);
}

/** Spielverhalten beider Seiten eines Turniers nebeneinander; notes steht unter den Zahlen. */
export function drawBehavior(match, labels, notes) {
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
export function drawTournament(match, labels, id) {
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

/** Verlauf eines Turniers: gewonnene Partien beider Seiten, aufaddiert. */
export function drawCourse(match, labels, id) {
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

/**
 * Zeigt die Seite: je Generation ein Kartenreiter, dahinter die übrigen.
 * @param {Object[]} list Generationen
 * @param {string} name Referenz, Gegner der Messungen
 * @param {Array<{id: string, title: string, draw: function(): void}>} [more] Weitere Kartenreiter
 * @param {string} [first] Reiter ohne Angabe in der Adresse, sonst die letzte Generation
 */
export function showTraining(list, name, more = [], first = `generation-${list.at(-1).number}`) {
    generations = list;
    reference = name;
    others = more;
    const tabs = [...list.map((g) => [`generation-${g.number}`, g.title]), ...more.map((tab) => [tab.id, tab.title])];
    const bar = document.querySelector('.tabs');
    bar.after(...tabs.map(([id]) => element('div', { id, hidden: '' })));
    createTabs(bar, tabs, first, (id) => {
        open = id;
        draw();
    });
    addEventListener('resize', draw);
    (async function loop() {
        try {
            await reload();
        } catch {
            // Seite nicht erreichbar; gleich noch einmal
        }
        setTimeout(loop, RELOAD);
    })();
}
