/**
 * Spieltisch. showGame() zeigt erst, was seit dem letzten Stand geschah (Animation und Ton aus dem Protokoll der
 * Runde), und zeichnet dann den ganzen Tisch neu. Was gespielt werden darf, sagt der Server (playable).
 *
 * Seiten des Tischs: 0 = unten (der Spieler selbst), 1 = rechts, 2 = oben (Partner), 3 = links.
 */

import {act} from '../lib/connection.js';
import {isMuted, playSound, setMuted} from '../lib/sound.js';
import {delay, explode, flash, fly} from '../ui/animation.js';
import {createBacks, createCard} from '../ui/cards.js';
import {closeOverlay, openOverlay, showToast} from '../ui/overlay.js';

/** @typedef {import('../lib/api.js').Table} Table */
/** @typedef {import('../lib/api.js').Game} Game */

/** Beschriftung der Wünsche ab Rang 2. */
const WISHES = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A'];

/** Haben sich mehr Züge angesammelt (Rückkehr nach einer Störung), entfallen die Animationen. */
const MAX_REPLAY = 10;

const scoreDisplay = document.getElementById('score');
const muteButton = document.getElementById('muteBtn');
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

sides[0].hand.addEventListener('click', e => selectCard(e.target.dataset.card));
sides[0].schupf.addEventListener('click', e => useSchupfPlace(e.target.closest('.schupfplace')));
muteButton.addEventListener('click', () => {
    setMuted(!isMuted());
    drawMuteButton();
});
passButton.addEventListener('click', () => runButton(passButton));
tichuButton.addEventListener('click', () => runButton(tichuButton));
playButton.addEventListener('click', () => runButton(playButton));
bombButton.addEventListener('click', () => selectCards(table.game.bomb));
drawMuteButton();

/**
 * Zeigt den Spieltisch.
 * @param {Table} next neuer Stand mit laufender oder beendeter Partie
 * @returns {Promise<void>} erfüllt, wenn die Animationen fertig sind
 */
export async function showGame(next) {
    const before = table?.name === next.name && table.you === next.you ? table.game : null;
    const game = next.game;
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
    table = next;
    draw();
    if (isSameRound && before.score.length < game.score.length) {
        playSound('score');
        await flash(scoreDisplay);
    }
}

/**
 * Vergisst den Tisch, damit beim nächsten Mal nichts Altes animiert wird.
 * @returns {void}
 */
export function resetGame() {
    table = null;
    for (const key of ['wish', 'dragon', 'result']) closeOverlay(key);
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
 * @returns {{name: HTMLElement, icon: HTMLImageElement, hand: HTMLElement, trick: HTMLElement, schupf: HTMLElement}}
 */
function createSide(side) {
    const area = document.createElement('div');
    area.className = `side side${side}`;
    area.innerHTML = '<div class="trick"></div>'
        + '<div class="schupf"><div class="schupfplace"></div><div class="schupfplace"></div>'
        + '<div class="schupfplace"></div></div>'
        + '<div class="player"><img class="tichuicon" alt="" hidden><span class="playername"></span></div>'
        + '<div class="hand"></div>';
    document.getElementById('area').append(area);
    return {
        name: area.querySelector('.playername'),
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
            addTurn(side, value);
            if (isBomb(value)) {
                playSound('bomb');
                await explode();
            } else {
                playSound(`play${side}`);
                await delay(250);
            }
            if (value[0] === 'Hu') {
                await delay(400);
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
    await fly(flights);
}

/**
 * Räumt den Stich ab.
 * @param {number} to Seite, die ihn bekommt
 * @returns {Promise<void>}
 */
async function takeTrick(to) {
    playSound('take');
    await fly(sides.flatMap(({trick}, from) => [...trick.children].map(element => ({element, from, to}))));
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
    sides.forEach(({name, icon, trick}, side) => {
        const player = (you + side) % 4;
        const seat = seats[player];
        name.textContent = seat.state === 'here' ? seat.name : (seat.name ? `${seat.name} (KI)` : 'KI');
        name.classList.toggle('current', game.pending[player] !== '');
        icon.hidden = !game.announcements[player];
        icon.src = `images/${game.announcements[player] === 2 ? 'grandtichuicon' : 'tichuicon'}.webp`;
        trick.replaceChildren();
        if (side) sides[side].hand.replaceChildren(...createBacks(game.counts[player]));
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
    const {you, game} = table;
    const pending = game.pending[you];
    const isGrand = pending === 'grand';
    const isMyTurn = pending === 'play';
    const cards = game.hand.filter(card => selected.has(card));
    const isPlayable = cards.length > 0 && game.playable.some(entry => isSameSet(entry.split(' '), cards));

    setButton(passButton, isGrand ? 'Weiter' : 'Passen', isGrand || (isMyTurn && !isReceivedOpen
        && game.playable.includes('')), () => send(isGrand ? 'grand' : 'play', isGrand ? false : []));
    setButton(tichuButton, isGrand ? 'Großes Tichu' : 'Tichu', isGrand || game.canTichu,
        () => (isGrand ? send('grand', true) : send('tichu')));
    bombButton.hidden = !game.bomb.length || isReceivedOpen;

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
    const {you, game} = table;
    if (game.pending[you] === 'wish') {
        openOverlay('wish', 'Wunsch', [], WISHES.map((label, i) => ({label, onClick: () => send('wish', i + 2)})));
    } else {
        closeOverlay('wish');
    }
    if (game.pending[you] === 'dragon') {
        openOverlay('dragon', 'Drachen verschenken', [], [
            {label: 'Links', onClick: () => send('dragon', (you + 3) % 4)},
            {label: 'Rechts', onClick: () => send('dragon', (you + 1) % 4)},
        ]);
    } else {
        closeOverlay('dragon');
    }
    if (game.phase === 'roundover') {
        openOverlay('result', 'Runde beendet', [
            `Diese Runde: ${formatScore(game.score.at(-1), you)}`,
            `Gesamt: ${formatScore(total(game.score), you)}`,
            'Gleich geht es weiter.',
        ], [{label: 'Ok', onClick: () => {}}]);
    } else if (game.phase === 'gameover') {
        const [ours, theirs] = ownFirst(total(game.score), you);
        openOverlay('result', ours > theirs ? 'Gewonnen!' : 'Verloren', [
            `Diese Runde: ${formatScore(game.score.at(-1), you)}`,
            `Endstand: ${ours} : ${theirs}`,
        ], [{label: 'Zur Lobby', onClick: () => dispatchEvent(new Event('tichu:lobby'))}]);
    } else {
        closeOverlay('result');
    }
}

/**
 * Beschriftet den Knopf für die Töne.
 * @returns {void}
 */
function drawMuteButton() {
    muteButton.textContent = isMuted() ? 'Ton an' : 'Ton aus';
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
    for (const button of [passButton, tichuButton, playButton]) button.disabled = true;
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

/**
 * Summe aller Runden.
 * @param {number[][]} score Ergebnis je Runde
 * @returns {number[]} Punkte von Team 0 und Team 1
 */
function total(score) {
    return score.reduce(([a, b], [c, d]) => [a + c, b + d], [0, 0]);
}

/**
 * Stellt das eigene Team nach vorn.
 * @param {number[]} points Punkte von Team 0 und Team 1
 * @param {number} you eigener Platz
 * @returns {number[]} eigene Punkte und die der Gegner
 */
function ownFirst([team0, team1], you) {
    return you % 2 ? [team1, team0] : [team0, team1];
}

/**
 * Formatiert Punkte, das eigene Team zuerst.
 * @param {number[]} points Punkte von Team 0 und Team 1
 * @param {number} you eigener Platz
 * @returns {string} z. B. "440 : 300"
 */
function formatScore(points, you) {
    return ownFirst(points, you).join(' : ');
}
