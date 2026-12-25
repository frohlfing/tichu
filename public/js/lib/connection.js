/**
 * Verbindung zum Tisch: fragt laufend nach dem neuesten Stand und schickt Aktionen. Bei einer Störung wird so lange neu
 * versucht, bis es klappt oder der Spieler abbricht (disconnect()). Der Platz bleibt im Browser gespeichert; so führt
 * auch ein Neustart zurück an den Tisch.
 */

import {apiWrite, waitForTable} from './api.js';

/** @typedef {import('./api.js').Table} Table */
/** @typedef {import('./api.js').Seat} Seat */

/** Schlüssel des Platzes im localStorage. */
const SEAT_KEY = 'tichu_seat';

/** Längster Abstand zwischen zwei Versuchen in Millisekunden. */
const MAX_RETRY_DELAY = 5000;

/** So lange wird ein Zug wiederholt, in Millisekunden; danach spielt ohnehin die KI. */
const ACTION_LIFETIME = 15000;

/**
 * Empfänger der Ereignisse.
 * @type {{onTable: function(Table): void, onStatus: function(boolean): void, onLost: function(string): void}}
 */
let handlers;

/** Aktueller Platz, null ohne Tisch. @type {?Seat} */
let seat = null;

/** Neueste bekannte Version des Tischs. */
let version = 0;

/** Bricht alles ab, was zur aktuellen Verbindung gehört. */
let connection = new AbortController();

/** Bricht nur die gerade wartende Anfrage ab. */
let waiting = new AbortController();

/** Beendet die laufende Pause zwischen zwei Versuchen. */
let wake = () => {};

/**
 * Richtet die Verbindung ein.
 * @param {Object} callbacks
 * @param {function(Table): void} callbacks.onTable neuer Stand des Tischs
 * @param {function(boolean): void} callbacks.onStatus true = Verbindung steht, false = gestört
 * @param {function(string): void} callbacks.onLost Platz gibt es nicht mehr, mit Meldung
 * @returns {void}
 */
export function initConnection(callbacks) {
    handlers = callbacks;
    // Nach dem Ruhezustand oder einem Netzwechsel hängt die wartende Anfrage oft: sofort neu fragen.
    addEventListener('online', refresh);
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) refresh();
    });
}

/**
 * Liest den gespeicherten Platz.
 * @returns {Seat} Platz; leere Felder, wenn nichts gespeichert ist
 */
export function savedSeat() {
    try {
        return {table: '', name: '', session: '', ...JSON.parse(localStorage.getItem(SEAT_KEY))};
    } catch {
        return {table: '', name: '', session: ''};
    }
}

/**
 * Setzt sich an einen Tisch und bleibt verbunden.
 * @param {string} table Name des Tischs
 * @param {string} name Name des Spielers
 * @returns {Promise<void>}
 * @throws {Error} wenn der Server ablehnt (z. B. Tisch voll)
 */
export async function join(table, name) {
    disconnect();
    const {signal} = connection;
    const saved = savedSeat();
    const isSame = saved.table === table && saved.name === name;
    const wanted = {table, name, session: isSame ? saved.session : ''};
    const joined = await retry(() => apiWrite(wanted, 'join', {name}, signal), signal);
    if (signal.aborted) return;
    connect({table, name, session: joined.session});
    receive(joined);
}

/**
 * Verbindet sich mit einem Platz, den der Spieler schon hat.
 * @param {Seat} newSeat Platz
 * @returns {void}
 */
export function connect(newSeat) {
    disconnect();
    seat = newSeat;
    version = 0;
    localStorage.setItem(SEAT_KEY, JSON.stringify(seat));
    void poll(connection.signal);
}

/**
 * Trennt die Verbindung, ohne aufzustehen. Der Platz bleibt gespeichert.
 * @returns {void}
 */
export function disconnect() {
    connection.abort();
    waiting.abort();
    connection = new AbortController();
    seat = null;
    wake();
}

/**
 * Steht vom Tisch auf. Die Namen bleiben für die Anmeldung gespeichert, zurück geht es mit demselben Namen.
 * @returns {void}
 */
export function leave() {
    const left = seat;
    disconnect();
    if (!left) return;
    localStorage.setItem(SEAT_KEY, JSON.stringify({...left, session: ''}));
    // Einmal genügt: Kommt es nicht an, bemerkt der Server das Fehlen nach kurzer Zeit selbst.
    apiWrite(left, 'leave', {}, connection.signal).catch(() => {});
}

/**
 * Schickt eine Aktion und wiederholt sie bei einer Störung.
 * @param {string} action Aktion
 * @param {*} [value] Wert zur Aktion
 * @param {number} [move] Zählerstand der Züge, auf den sich die Aktion bezieht
 * @returns {Promise<void>}
 * @throws {Error} wenn der Server ablehnt
 */
export async function act(action, value, move) {
    if (!seat) return;
    const {signal} = connection;
    const current = seat;
    const giveUpAt = Date.now() + ACTION_LIFETIME;
    let attempts = 0;
    try {
        const table = await retry(() => {
            attempts++;
            return apiWrite(current, action, {value, move}, signal);
        }, signal, giveUpAt);
        if (!signal.aborted) receive(table);
    } catch (err) {
        // Nach einer Wiederholung heißt eine Ablehnung meist, dass schon der erste Versuch ankam.
        if (attempts === 1 && !signal.aborted) throw err;
    }
}

/**
 * Fragt laufend nach dem neuesten Stand, bis die Verbindung getrennt wird oder der Platz weg ist.
 * @param {AbortSignal} signal Ende der Verbindung
 * @returns {Promise<void>}
 */
async function poll(signal) {
    while (!signal.aborted) {
        try {
            const table = await retry(() => {
                waiting = new AbortController();
                return waitForTable(seat, version, waiting.signal);
            }, signal);
            if (!signal.aborted) receive(table);
        } catch (err) {
            if (signal.aborted) return;
            const message = err.message;
            disconnect();
            localStorage.setItem(SEAT_KEY, JSON.stringify({...savedSeat(), session: ''}));
            handlers.onLost(message);
        }
    }
}

/**
 * Nimmt einen Stand entgegen; ältere, die eine neuere Antwort überholt hat, fallen weg.
 * @param {Table} table Tisch
 * @returns {void}
 */
function receive(table) {
    if (table.version <= version) return;
    version = table.version;
    handlers.onTable(table);
}

/**
 * Wiederholt eine Anfrage, bis der Server antwortet: das erste Mal sofort, dann mit wachsendem Abstand. Meldet, ob die
 * Verbindung steht.
 * @param {function(): Promise<Table>} send schickt die Anfrage
 * @param {AbortSignal} signal beendet die Versuche
 * @param {number} [giveUpAt] Zeitpunkt, ab dem nicht mehr wiederholt wird
 * @returns {Promise<Table>} Antwort
 * @throws {Error} wenn der Server ablehnt oder die Versuche beendet wurden
 */
async function retry(send, signal, giveUpAt = Infinity) {
    for (let failures = 0; ; failures++) {
        try {
            const table = await send();
            if (!signal.aborted) handlers.onStatus(true);
            return table;
        } catch (err) {
            const isRefused = err.status === 404 || err.status === 409;
            if (isRefused || signal.aborted || Date.now() > giveUpAt) throw err;
            if (failures === 0) continue;
            handlers.onStatus(false);
            await pause(Math.min(MAX_RETRY_DELAY, 250 * 2 ** failures));
            if (signal.aborted) throw err;
        }
    }
}

/**
 * Wartet; refresh() und disconnect() beenden die Pause vorzeitig.
 * @param {number} ms Millisekunden
 * @returns {Promise<void>}
 */
function pause(ms) {
    return new Promise(resolve => {
        const timer = setTimeout(resolve, ms);
        wake = () => {
            clearTimeout(timer);
            resolve();
        };
    });
}

/**
 * Fragt sofort neu.
 * @returns {void}
 */
function refresh() {
    waiting.abort();
    wake();
}
