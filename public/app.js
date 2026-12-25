/**
 * Einstieg des Frontends: zeigt je nach Stand des Tischs die Anmeldung, die Lobby oder den Spieltisch und meldet, wenn
 * die Verbindung gestört ist.
 */

import {connect, disconnect, initConnection, leave, savedSeat} from './js/lib/connection.js';
import {setKeepAwake} from './js/lib/wakelock.js';
import {preloadCards} from './js/ui/cards.js';
import {openOverlay, showToast} from './js/ui/overlay.js';
import {showLobby} from './js/pages/lobby.js';
import {showLogin} from './js/pages/login.js';
import {resetGame, showGame} from './js/pages/table.js';

/** @typedef {import('./js/lib/api.js').Table} Table */

/** Größe der Spielfläche in CSS-Pixeln; sie wird als Ganzes auf das Fenster skaliert. */
const [WIDTH, HEIGHT] = [1080, 1920];

/** Rahmen in Fenstergröße um die Spielfläche. */
const stage = document.getElementById('stage');

/** Hinweis auf eine gestörte Verbindung. */
const offline = document.getElementById('offline');

/** Neuester Stand, der noch nicht gezeigt ist. @type {?Table} */
let next = null;

/** Zuletzt gezeigter Stand. @type {?Table} */
let shown = null;

/** Ob gerade ein Stand gezeigt wird (mit Animationen dauert das). */
let isShowing = false;

/** Ob der Spieler die beendete Partie schon weggeklickt hat. */
let isResultClosed = false;

initConnection({
    onTable: table => {
        next = table;
        void showNext();
    },
    onStatus: isOnline => {
        offline.hidden = isOnline;
    },
    onLost: message => {
        backToLogin();
        showToast(message);
    },
});

new ResizeObserver(fitWindow).observe(stage);
addEventListener('tichu:left', backToLogin);
addEventListener('tichu:lobby', () => {
    isResultClosed = true;
    showAgain();
});
document.getElementById('cancelBtn').addEventListener('click', () => {
    disconnect();
    backToLogin();
});
document.getElementById('leaveBtn').addEventListener('click', () => {
    openOverlay('leave', 'Tisch verlassen?', ['Die KI spielt für dich weiter. Mit demselben Namen kommst du zurück.'], [
        {
            label: 'Ja', onClick: () => {
                leave();
                backToLogin();
            },
        },
        {label: 'Nein', onClick: showAgain},
    ]);
});

fitWindow();
preloadCards();
const seat = savedSeat();
if (seat.session) {
    connect(seat);
} else {
    backToLogin();
}

/**
 * Zeigt den neuesten Stand. Kommen während der Animationen weitere, zählt danach nur der letzte.
 * @returns {Promise<void>}
 */
async function showNext() {
    if (isShowing) return;
    isShowing = true;
    while (next) {
        const table = next;
        next = null;
        shown = table;
        const isRunning = table.game !== null && table.game.phase !== 'gameover';
        if (isRunning) isResultClosed = false;
        setKeepAwake(isRunning);
        try {
            if (table.game && !isResultClosed) {
                showPage('table');
                await showGame(table);
            } else {
                resetGame();
                showPage('lobby');
                showLobby(table);
            }
        } catch (err) {
            // Ein Fehler in der Anzeige darf die folgenden Stände nicht aufhalten.
            console.error(err);
        }
    }
    isShowing = false;
}

/**
 * Zeigt den aktuellen Stand noch einmal, z. B. weil ein Dialog einen anderen verdrängt hat.
 * @returns {void}
 */
function showAgain() {
    next ??= shown;
    void showNext();
}

/**
 * Zeigt die Anmeldung.
 * @returns {void}
 */
function backToLogin() {
    next = shown = null;
    setKeepAwake(false);
    offline.hidden = true;
    resetGame();
    showLogin();
    showPage('login');
}

/**
 * Blendet eine Seite ein und die übrigen aus.
 * @param {string} name loading, login, lobby oder table
 * @returns {void}
 */
function showPage(name) {
    for (const page of document.querySelectorAll('.page')) page.hidden = page.id !== `${name}Page`;
}

/**
 * Passt die Spielfläche in das Fenster ein. Maßgeblich ist der Rahmen: innerWidth ist auf Handys nicht verlässlich.
 * @returns {void}
 */
function fitWindow() {
    const scale = Math.min(stage.clientWidth / WIDTH, stage.clientHeight / HEIGHT);
    document.getElementById('wrapper').style.transform = `translate(-50%, -50%) scale(${scale})`;
}
