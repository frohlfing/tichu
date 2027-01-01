/**
 * Spieltisch. showGame() zeigt erst, was seit dem letzten Stand geschah (Animation und Ton aus dem Protokoll der
 * Runde), und zeichnet dann den ganzen Tisch neu. Was gespielt werden darf, sagt der Server (playable).
 *
 * Seiten des Tischs: 0 = unten (der Spieler selbst), 1 = rechts, 2 = oben (Partner), 3 = links.
 */

import {DRAGON_KEY, openDragon} from '../dialogs/dragon.js';
import {OPTIONS_KEY, openOptions, updateOptions} from '../dialogs/options.js';
import {openReport, REPORT_KEY} from '../dialogs/report.js';
import {openResult, RESULT_KEY} from '../dialogs/result.js';
import {openWish, WISH_KEY, WISHES} from '../dialogs/wish.js';
import {isAutoOffered} from '../lib/auto.js';
import {act} from '../lib/connection.js';
import {formatRating, formatScore, total} from '../lib/score.js';
import {playSound} from '../lib/sound.js';
import {delay, explode, flash, fly} from '../ui/animation.js';
import {createBacks, createCard} from '../ui/cards.js';
import {closeOverlay, isOverlayOpen, showToast} from '../ui/overlay.js';

/** @typedef {import('../lib/api.js').Table} Table */
/** @typedef {import('../lib/api.js').Game} Game */

/** Haben sich mehr Züge angesammelt (Rückkehr nach einer Störung), entfallen die Animationen. */
const MAX_REPLAY = 10;

/** So lange wartet der Tichu-Knopf auf das zweite Drücken, in Millisekunden. */
const ASK_TIME = 5000;

const scoreDisplay = document.getElementById('score');
const autoButton = document.getElementById('autoBtn');
const reportButton = document.getElementById('reportBtn');
const pauseHint = document.getElementById('pause');
const optionsButton = document.getElementById('optionsBtn');
const passButton = document.getElementById('passBtn');
const tichuButton = document.getElementById('tichuBtn');
const playButton = document.getElementById('playBtn');
const bombButton = document.getElementById('bombBtn');
const wishIcon = document.getElementById('wish');

/**
 * Elemente je Seite des Tischs.
 * @type {{name: HTMLElement, icon: HTMLImageElement, hand: HTMLElement, trick: HTMLElement, schupf: HTMLElement}[]}
 */
const sides = [0, 1, 2, 3].map(createSide);

/** Gezeichneter Tisch, null vor der ersten Anzeige. @type {?Table} */
let table = null;

/** Ausgewählte Handkarten. @type {Set<string>} */
const selected = new Set();

/** Karten auf den Schupfplätzen [für links, für den Partner, für rechts]. @type {?string[]} */
let schupf = [null, null, null];

/** Ob die erhaltenen Karten noch offen liegen, bis der Spieler sie aufnimmt. */
let isReceivedOpen = false;

/** Läuft, solange der Tichu-Knopf nachfragt, weil der Partner schon angesagt hat; sonst 0. */
let askTimer = 0;

/** Läuft, solange der Tichu-Knopf gehalten wird; sonst 0. */
let holdTimer = 0;

/** Zeiten des Tischs in Sekunden. @type {Object<string, number>} */
let times = {};

sides[0].hand.addEventListener('click', e => selectCard(e.target.dataset.card));
sides[0].schupf.addEventListener('click', e => useSchupfPlace(e.target.closest('.schupfplace')));
autoButton.addEventListener('click', () => send('auto', !table.seats[table.you].auto));
reportButton.addEventListener('click', () => send('report', true));
optionsButton.addEventListener('click', () => openOptions(table, () => {
    if (!table) return;
    drawButtons();
    drawDialogs();
}));
passButton.addEventListener('click', () => runButton(passButton));
tichuButton.addEventListener('pointerdown', startHold);
tichuButton.addEventListener('keydown', e => {
    if (!e.repeat && (e.key === ' ' || e.key === 'Enter')) startHold();
});
for (const type of ['pointerup', 'pointerleave', 'pointercancel', 'keyup', 'blur']) {
    tichuButton.addEventListener(type, releaseHold);
}
tichuButton.addEventListener('contextmenu', e => e.preventDefault()); // Langes Drücken öffnet es auf Handys.
playButton.addEventListener('click', () => runButton(playButton));
bombButton.addEventListener('click', () => selectCards(table.game.bomb));

/**
 * Zeigt den Spieltisch.
 * @param {Table} next neuer Stand mit laufender oder beendeter Partie
 * @returns {Promise<void>} erfüllt, wenn die Animationen fertig sind
 */
export async function showGame(next) {
    const before = table?.name === next.name && table.you === next.you ? table.game : null;
    const game = next.game;
    times = next.options.times;
    const isSameRound = before && roundOf(before) === roundOf(game) && before.log.length <= game.log.length;
    if (!isSameRound) {
        selected.clear();
        schupf = [null, null, null];
        isReceivedOpen = false;
        if (game.phase === 'schupf') playSound('shuffle');
    }
    if (isSameRound && !document.hidden) {
        const news = game.log.slice(before.log.length);
        if (before.phase === 'schupf' && game.phase !== 'schupf') {
            await exchange();
            isReceivedOpen = game.received.every(card => game.hand.includes(card));
        }
        if (news.length <= MAX_REPLAY) {
            for (const entry of news) await replay(entry, next.you);
        }
    }
    if (next.seats[next.you].auto) {
        schupf = [null, null, null];
        isReceivedOpen = false;
    }
    table = next;
    draw();
    if (isSameRound && before.score.length < game.score.length) {
        playSound('score');
        await flash(scoreDisplay, times.score * 1000);
    }
}

/**
 * Vergisst den Tisch, damit beim nächsten Mal nichts Altes animiert wird.
 * @returns {void}
 */
export function resetGame() {
    table = null;
    stopHold();
    for (const key of [WISH_KEY, DRAGON_KEY, RESULT_KEY, OPTIONS_KEY, REPORT_KEY]) closeOverlay(key);
}

/**
 * Nummer der Runde, zu der das Protokoll gehört.
 * @param {Game} game Spielstand
 * @returns {number} ab 0
 */
function roundOf(game) {
    return game.score.length - (game.phase === 'roundover' || game.phase === 'gameover' ? 1 : 0);
}

/**
 * Baut den Bereich eines Spielers auf.
 * @param {number} side Seite des Tischs
 * @returns {{name: HTMLElement, tilo: HTMLElement, icon: HTMLImageElement, hand: HTMLElement, trick: HTMLElement, schupf: HTMLElement}}
 */
function createSide(side) {
    const area = document.createElement('div');
    area.className = `side side${side}`;
    area.innerHTML = '<div class="trick"></div>'
        + '<div class="schupf"><div class="schupfplace"></div><div class="schupfplace"></div>'
        + '<div class="schupfplace"></div></div>'
        + '<div class="player"><img class="tichuicon" alt="" hidden><div class="playerlabel">'
        + '<span class="playername"></span><small class="tilo"></small></div></div>'
        + '<div class="hand"></div>';
    document.getElementById('area').append(area);
    return {
        name: area.querySelector('.playername'),
        tilo: area.querySelector('.tilo'),
        icon: area.querySelector('.tichuicon'),
        hand: area.querySelector('.hand'),
        trick: area.querySelector('.trick'),
        schupf: area.querySelector('.schupf'),
    };
}

// --- Animationen ---

/**
 * Zeigt einen Eintrag des Protokolls.
 * @param {{player: number, action: string, value: *}} entry Eintrag
 * @param {number} you eigener Platz
 * @returns {Promise<void>}
 */
async function replay({player, action, value}, you) {
    const side = (player - you + 4) % 4;
    switch (action) {
        case 'grand':
        case 'tichu':
            playSound('announce');
            break;

        case 'take':
            await takeTrick((value - you + 4) % 4);
            break;

        case 'play':
            if (!value.length) break;
            removeFromHand(side, value); // zuerst, sonst wären die Karten kurz doppelt zu sehen
            addTurn(side, value);
            if (isBomb(value)) {
                playSound('bomb');
                await explode(times.bomb * 1000);
            } else {
                playSound(`play${side}`);
                await delay(times.play * 1000);
            }
            if (value[0] === 'Hu') {
                await delay(times.dog * 1000);
                await takeTrick((side + 2) % 4);
            }
    }
}

/**
 * Tauscht die geschupften Karten sichtbar unter den Spielern aus.
 * @returns {Promise<void>}
 */
async function exchange() {
    playSound('schupf');
    const flights = [];
    for (const [from, {schupf: zone}] of sides.entries()) {
        zone.hidden = false;
        [...zone.children].forEach((place, i) => {
            const card = createCard();
            place.replaceChildren(card);
            // Von links nach rechts liegen dort die Karten für links, für den Partner und für rechts.
            const to = (from + 3 - i) % 4;
            flights.push({element: card, from, to, target: to ? undefined : sides[0].schupf.children[3 - from]});
        });
    }
    await fly(flights, times.flight * 1000);
}

/**
 * Räumt den Stich ab.
 * @param {number} to Seite, die ihn bekommt
 * @returns {Promise<void>}
 */
async function takeTrick(to) {
    playSound('take');
    await fly(sides.flatMap(({trick}, from) => [...trick.children].map(element => ({element, from, to}))),
        times.flight * 1000);
}

/**
 * Ermittelt, ob gespielte Karten eine Bombe sind: vier Gleiche oder eine Straße in einer Farbe.
 * @param {string[]} cards Karten eines erlaubten Zugs
 * @returns {boolean} true bei einer Bombe
 */
function isBomb(cards) {
    return cards.length >= 4 && (cards.every(card => card[0] === cards[0][0])
        || (cards.length === 4 && cards.every(card => card[1] === cards[0][1])));
}

// --- Zeichnen ---

/**
 * Zeichnet den ganzen Tisch.
 * @returns {void}
 */
function draw() {
    const {you, seats, game} = table;
    for (const card of selected) {
        if (!game.hand.includes(card)) selected.delete(card);
    }
    scoreDisplay.textContent = formatScore(total(game.score), you);
    sides.forEach(({name, tilo, icon, trick}, side) => {
        const player = (you + side) % 4;
        const seat = seats[player];
        const isHuman = seat.state === 'here' && !seat.auto;
        name.textContent = isHuman ? seat.name : (seat.name ? `${seat.name} (KI)` : 'KI');
        name.classList.toggle('current', game.pending[player] !== '');
        tilo.textContent = seat.rating ? formatRating(seat.rating) : '';
        icon.hidden = !game.announcements[player];
        icon.src = `images/${game.announcements[player] === 2 ? 'grandtichuicon' : 'tichuicon'}.webp`;
        trick.replaceChildren();
        if (side) {
            const cards = game.hands?.[player].map(createCard) ?? createBacks(game.counts[player]);
            sides[side].hand.replaceChildren(...cards);
        }
    });
    for (const {player, cards} of game.trick) {
        if (cards.length) addTurn((player - you + 4) % 4, cards);
    }
    wishIcon.hidden = !game.wish;
    wishIcon.textContent = WISHES[game.wish - 2] ?? '';
    drawSchupf();
    drawHand();
    drawDialogs();
}

/**
 * Legt einen Zug auf den Tisch und hebt ihn hervor.
 * @param {number} side Seite des Spielers
 * @param {string[]} cards Karten
 * @returns {void}
 */
function addTurn(side, cards) {
    document.querySelector('.turn.last')?.classList.remove('last');
    const turn = document.createElement('div');
    turn.className = 'turn last';
    turn.append(...cards.map(createCard));
    sides[side].trick.append(turn);
}

/**
 * Nimmt gespielte Karten aus der gezeichneten Hand, verdeckte vom Ende.
 * @param {number} side Seite des Spielers
 * @param {string[]} cards Karten
 * @returns {void}
 */
function removeFromHand(side, cards) {
    const inHand = [...sides[side].hand.children];
    const played = inHand.filter(({dataset}) => cards.includes(dataset.card));
    for (const element of played.length ? played : inHand.slice(-cards.length)) element.remove();
}

/**
 * Zeichnet die Schupfplätze aller Spieler.
 * @returns {void}
 */
function drawSchupf() {
    const {you, game} = table;
    sides.forEach(({schupf: zone}, side) => {
        const player = (you + side) % 4;
        const isChoosing = game.phase === 'schupf' && game.pending[player] !== 'grand';
        zone.hidden = !(isChoosing || (side === 0 && isReceivedOpen));
        [...zone.children].forEach((place, i) => {
            let card = null;
            if (isChoosing && game.pending[player] === '') card = createCard();
            else if (side === 0 && isReceivedOpen) card = createCard(game.received[2 - i]);
            else if (side === 0 && schupf[i]) card = createCard(schupf[i]);
            place.replaceChildren(...(card ? [card] : []));
        });
    });
}

/**
 * Zeichnet die eigene Hand und die Knöpfe, die von der Auswahl abhängen.
 * @returns {void}
 */
function drawHand() {
    const {game} = table;
    const aside = isReceivedOpen ? game.received : schupf;
    sides[0].hand.replaceChildren(...game.hand.filter(card => !aside.includes(card)).map(card => {
        const element = createCard(card);
        element.classList.toggle('selected', selected.has(card));
        return element;
    }));
    drawButtons();
}

/**
 * Beschriftet die Knöpfe und legt fest, was sie tun.
 * @returns {void}
 */
function drawButtons() {
    const {you, game, options} = table;
    const isAuto = table.seats[you].auto;
    const isWaiting = isAuto || table.reporter !== null; // Die Knöpfe zum Spielen sind gesperrt.
    const pending = isWaiting ? '' : game.pending[you];
    const isGrand = pending === 'grand';
    const isMyTurn = pending === 'play';
    const cards = game.hand.filter(card => selected.has(card));
    const isPlayable = !isWaiting && cards.length > 0 && game.playable.some(entry => isSameSet(entry.split(' '), cards));

    setButton(passButton, isGrand ? 'Weiter' : 'Passen', isGrand || (isMyTurn && !isReceivedOpen
        && game.playable.includes('')), () => send(isGrand ? 'grand' : 'play', isGrand ? false : []));
    const hasPartnerAnnounced = game.announcements[(you + 2) % 4] > 0;
    const canAnnounce = !isWaiting && (isGrand || game.canTichu) && !(hasPartnerAnnounced && options.blockTichu);
    const mustAsk = canAnnounce && hasPartnerAnnounced;
    if (!mustAsk) stopAsking();
    setButton(tichuButton, askTimer ? 'Trotzdem?' : isGrand ? 'Großes Tichu' : 'Tichu', canAnnounce, () => {
        if (mustAsk && !askTimer) {
            askAgain();
            return;
        }
        stopAsking();
        void (isGrand ? send('grand', true) : send('tichu'));
    });
    if (!canAnnounce) stopHold();
    bombButton.hidden = isWaiting || !game.bomb.length || isReceivedOpen;
    // An einem zweiten Gerät kann die Automatik laufen, ohne dass die Option dort an ist.
    autoButton.hidden = !isAutoOffered() && !isAuto;
    autoButton.ariaPressed = String(isAuto);
    autoButton.disabled = false;
    reportButton.disabled = table.reporter !== null;

    if (pending === 'schupf') {
        setButton(playButton, 'Schupfen', schupf.every(Boolean), () => send('schupf', schupf.toReversed()));
    } else if (isReceivedOpen) {
        setButton(playButton, 'Aufnehmen', true, () => {
            isReceivedOpen = false;
            drawSchupf();
            drawHand();
        });
    } else if (isMyTurn && !cards.length) {
        const canPlay = game.suggestion.length > 0;
        setButton(playButton, canPlay ? 'Auswählen' : 'Kein Zug', canPlay, () => selectCards(game.suggestion));
    } else {
        setButton(playButton, !isMyTurn && isPlayable ? 'Bomben' : 'Spielen', isPlayable, () => send('play', cards));
    }
}

/**
 * Lässt den Tichu-Knopf nachfragen: Der Partner hat schon angesagt, und nur einer kann als Erster fertig werden.
 * Ohne zweites Drücken gilt nach ein paar Sekunden wieder die gewöhnliche Beschriftung.
 * @returns {void}
 */
function askAgain() {
    askTimer = setTimeout(() => {
        stopAsking();
        if (table) drawButtons();
    }, ASK_TIME);
    showToast('Dein Partner hat schon Tichu angesagt. Zum Ansagen noch einmal länger drücken.');
    drawButtons();
}

/**
 * Beendet die Nachfrage am Tichu-Knopf.
 * @returns {void}
 */
function stopAsking() {
    clearTimeout(askTimer);
    askTimer = 0;
}

/**
 * Beginnt das Halten des Tichu-Knopfs. Erst wenn er lange genug gedrückt ist, gilt die Ansage; so sagt niemand aus
 * Versehen Tichu.
 * @returns {void}
 */
function startHold() {
    if (tichuButton.disabled) return;
    stopHold();
    tichuButton.style.setProperty('--hold', `${times.hold}s`);
    tichuButton.classList.add('holding');
    holdTimer = setTimeout(() => {
        stopHold();
        runButton(tichuButton);
    }, times.hold * 1000);
}

/**
 * Der Tichu-Knopf wurde losgelassen: War es zu früh, erscheint ein Hinweis.
 * @returns {void}
 */
function releaseHold() {
    if (!holdTimer) return;
    stopHold();
    showToast('Bitte länger drücken, um Tichu anzusagen.');
}

/**
 * Beendet das Halten des Tichu-Knopfs.
 * @returns {void}
 */
function stopHold() {
    clearTimeout(holdTimer);
    holdTimer = 0;
    tichuButton.classList.remove('holding');
}

/**
 * Setzt Beschriftung und Aktion eines Knopfs.
 * @param {HTMLButtonElement} button Knopf
 * @param {string} label Beschriftung
 * @param {boolean} isEnabled ob er sich drücken lässt
 * @param {function(): void} onClick Aktion
 * @returns {void}
 */
function setButton(button, label, isEnabled, onClick) {
    button.textContent = label;
    button.disabled = !isEnabled;
    button.action = onClick;
}

/**
 * Führt die Aktion eines Knopfs aus.
 * @param {HTMLButtonElement} button Knopf
 * @returns {void}
 */
function runButton(button) {
    button.action?.();
}

/**
 * Öffnet und schließt die Dialoge passend zum Stand.
 * @returns {void}
 */
function drawDialogs() {
    const {you, game, options} = table;
    const isReporter = table.reporter === you;
    pauseHint.hidden = table.reporter === null || isReporter;
    if (!pauseHint.hidden) {
        pauseHint.textContent = `${table.seats[table.reporter].name} notiert ein Fehlverhalten der KI. `
            + 'Danach geht es weiter.';
    }
    if (isReporter) {
        openReport(table, () => {
            if (table && table.reporter !== you) drawDialogs();
        });
    }
    if (isOverlayOpen(OPTIONS_KEY)) {
        updateOptions(table); // Die übrigen Dialoge warten, bis er geschlossen ist.
        return;
    }
    // Der Dialog bleibt auch offen, wenn das Spiel inzwischen weiterging, weil die Verbindung weg war.
    if (isOverlayOpen(REPORT_KEY)) return;
    const pending = table.seats[you].auto || table.reporter !== null ? '' : game.pending[you];
    if (pending === 'wish') openWish(options.forceWish, rank => send('wish', rank));
    else closeOverlay(WISH_KEY);
    if (pending === 'dragon') openDragon(side => send('dragon', (you + side) % 4));
    else closeOverlay(DRAGON_KEY);
    if (game.phase === 'roundover' || game.phase === 'gameover') {
        openResult(table, () => dispatchEvent(new Event('tichu:lobby')));
    } else {
        closeOverlay(RESULT_KEY);
    }
}

// --- Bedienung ---

/**
 * Wählt eine Handkarte aus oder ab. Beim Schupfen ist höchstens eine ausgewählt.
 * @param {string} [card] angetippte Karte
 * @returns {void}
 */
function selectCard(card) {
    if (!card || isReceivedOpen) return;
    playSound('select');
    const isSelected = selected.has(card);
    if (table.game.phase === 'schupf') selected.clear();
    if (isSelected) selected.delete(card);
    else selected.add(card);
    drawHand();
}

/**
 * Wählt genau diese Handkarten aus.
 * @param {string[]} cards Karten
 * @returns {void}
 */
function selectCards(cards) {
    playSound('select');
    selected.clear();
    for (const card of cards) selected.add(card);
    drawHand();
}

/**
 * Legt die ausgewählte Karte auf einen Schupfplatz oder nimmt die dort liegende zurück.
 * @param {?HTMLElement} place angetippter Platz
 * @returns {void}
 */
function useSchupfPlace(place) {
    if (!place || table.game.pending[table.you] !== 'schupf') return;
    const i = [...place.parentElement.children].indexOf(place);
    const [card = null] = selected;
    if (!card && !schupf[i]) return;
    playSound('play0');
    schupf[i] = card;
    selected.clear();
    drawSchupf();
    drawHand();
}

/**
 * Schickt eine Aktion zum gezeichneten Stand. Bis zur Antwort sind die Knöpfe gesperrt.
 * @param {string} action Aktion
 * @param {*} [value] Wert
 * @returns {Promise<void>}
 */
async function send(action, value) {
    for (const button of [passButton, tichuButton, playButton, autoButton, reportButton]) button.disabled = true;
    const sentFrom = table;
    try {
        await act(action, value, table.game.move);
    } catch (err) {
        showToast(err.message);
        // Ohne neuen Stand kommt sonst niemand mehr dazu, die Knöpfe und Dialoge wieder freizugeben.
        if (table === sentFrom) draw();
    }
}

// --- Hilfen ---

/**
 * Vergleicht zwei Kartenlisten ohne Rücksicht auf die Reihenfolge.
 * @param {string[]} a Karten
 * @param {string[]} b Karten
 * @returns {boolean} true bei denselben Karten
 */
function isSameSet(a, b) {
    return a.length === b.length && a.every(card => b.includes(card));
}
