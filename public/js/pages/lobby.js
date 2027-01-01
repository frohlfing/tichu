/**
 * Lobby: wer am Tisch sitzt. Der Gastgeber kann die Mitspieler umsetzen und die Partie starten.
 */

import {act, leave} from '../lib/connection.js';
import {formatRating} from '../lib/score.js';
import {showToast} from '../ui/overlay.js';

/** @typedef {import('../lib/api.js').Table} Table */

/** Bezeichnung der Plätze aus Sicht des Spielers: er selbst, rechts, gegenüber, links. */
const ROLES = ['Du', 'Gegner rechts', 'Partner', 'Gegner links'];

/** Überschrift mit dem Namen des Tischs. */
const title = document.getElementById('lobbyTitle');

/** Liste der Plätze. */
const list = document.getElementById('lobbySeats');

/** Hinweis unter der Liste. */
const hint = document.getElementById('lobbyHint');

/** Knopf „Spiel starten“, nur für den Gastgeber. */
const startButton = document.getElementById('startBtn');

startButton.addEventListener('click', () => send('start'));
document.getElementById('lobbyLeaveBtn').addEventListener('click', () => {
    leave();
    dispatchEvent(new Event('tichu:left'));
});

/**
 * Zeigt die Lobby.
 * @param {Table} table Tisch
 * @returns {void}
 */
export function showLobby(table) {
    const isHost = table.host === table.you;
    title.textContent = table.name;
    startButton.hidden = !isHost;
    startButton.disabled = false;
    hint.textContent = isHost ? 'Freie Plätze spielt die KI.' : 'Der Gastgeber startet das Spiel.';
    list.replaceChildren(...ROLES.map((role, side) => {
        const seatOf = s => (table.you + s) % 4;
        const seat = table.seats[seatOf(side)];
        const item = document.createElement('li');
        const label = document.createElement('span');
        const small = document.createElement('small');
        label.textContent = seat.name || 'KI';
        small.textContent = role + (seatOf(side) === table.host ? ', Gastgeber' : '')
            + (seat.state === 'away' ? ', nicht verbunden' : '');
        if (seat.rating) small.append(document.createElement('br'), formatRating(seat.rating));
        label.append(small);
        item.append(label);
        if (isHost && side > 0) {
            item.append(
                swapButton('▲', 'Nach oben', side > 1 && [seatOf(side), seatOf(side - 1)]),
                swapButton('▼', 'Nach unten', side < 3 && [seatOf(side), seatOf(side + 1)]),
            );
        }
        return item;
    }));
}

/**
 * Erzeugt einen Knopf, der zwei Plätze tauscht.
 * @param {string} text Beschriftung
 * @param {string} label Bezeichnung für Vorleseprogramme
 * @param {number[]|false} seats die beiden Plätze, false = nicht möglich
 * @returns {HTMLButtonElement} Knopf
 */
function swapButton(text, label, seats) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = text;
    button.ariaLabel = label;
    button.disabled = !seats;
    button.addEventListener('click', () => send('swap', seats));
    return button;
}

/**
 * Schickt eine Aktion und meldet, wenn der Server sie ablehnt.
 * @param {string} action Aktion
 * @param {*} [value] Wert
 * @returns {Promise<void>}
 */
async function send(action, value) {
    startButton.disabled = true;
    try {
        await act(action, value);
    } catch (err) {
        showToast(err.message);
    } finally {
        startButton.disabled = false;
    }
}
