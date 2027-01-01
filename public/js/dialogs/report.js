/**
 * Dialog "Fehlverhalten notieren": Der Spieler beschreibt, was die KI falsch gemacht hat. So lange ruht das Spiel für
 * alle (reporter in api/lib/tables.php).
 */

import {act} from '../lib/connection.js';
import {closeOverlay, openOverlay, showToast} from '../ui/overlay.js';

/** @typedef {import('../lib/api.js').Table} Table */

/** Kennung des Dialogs. */
export const REPORT_KEY = 'report';

/** Plätze aus Sicht des Spielers in der Reihenfolge der Auswahl; die eigene KI gibt es nur bei Automatik. */
const SIDES = [[3, 'linke KI'], [2, 'Partner-KI'], [1, 'rechte KI'], [0, 'eigene KI']];

/** Wahl für alles, was keine bestimmte KI betrifft. */
const GENERAL = 'general';

/** Eingaben; sie bleiben stehen, bis die Meldung angekommen oder abgebrochen ist. */
let draft = {text: '', about: ''};

/** Zählerstand der Züge, bei dem der Spieler zu schreiben begann. */
let move = 0;

/**
 * Öffnet den Dialog. Ist er schon offen, bleibt er stehen.
 * @param {Table} table Tisch, an dem der Spieler das Spiel angehalten hat
 * @param {function(): void} onClose läuft nach dem Schließen
 * @returns {void}
 */
export function openReport(table, onClose) {
    if (!draft.text) move = table.game.move;
    const text = document.createElement('textarea');
    text.maxLength = 2000;
    text.value = draft.text;
    text.addEventListener('input', () => {
        draft.text = text.value;
    });
    const choices = document.createElement('div');
    choices.className = 'choices';
    for (const [side, label] of SIDES) {
        const seat = (table.you + side) % 4;
        const {state, auto} = table.seats[seat];
        if (state !== 'here' || auto) choices.append(createChoice(String(seat), label));
    }
    choices.append(createChoice(GENERAL, 'allgemein'));
    openOverlay(REPORT_KEY, 'Fehlverhalten notieren', [choices, text], [
        {label: 'Abschicken', onClick: () => submit(table, onClose)},
        {
            label: 'Abbrechen', onClick: () => {
                draft = {text: '', about: ''};
                void send(false, onClose);
            },
        },
    ]);
}

/**
 * Schickt die Meldung. Fehlt etwas oder kommt sie nicht an, geht der Dialog mit den Eingaben wieder auf.
 * @param {Table} table Tisch
 * @param {function(): void} onClose läuft, wenn sie angekommen ist
 * @returns {Promise<void>}
 */
async function submit(table, onClose) {
    if (!draft.about || !draft.text.trim()) {
        showToast(draft.about ? 'Bitte beschreibe kurz, was falsch war.' : 'Bitte wähle aus, worum es geht.');
        openReport(table, onClose);
        return;
    }
    const about = draft.about === GENERAL ? null : Number(draft.about);
    if (await send({about, text: draft.text}, onClose)) draft = {text: '', about: ''};
    else openReport(table, onClose);
}

/**
 * Schickt die Aktion "report".
 * @param {boolean|{about: ?number, text: string}} value Wert
 * @param {function(): void} onClose läuft, wenn sie angekommen ist
 * @returns {Promise<boolean>} true, wenn sie angekommen ist
 */
async function send(value, onClose) {
    try {
        await act('report', value, move);
        closeOverlay(REPORT_KEY); // Ein neuer Stand kann ihn während des Schickens wieder geöffnet haben.
        onClose();
        return true;
    } catch (err) {
        showToast(err.message);
        return false;
    }
}

/**
 * Erzeugt eine Auswahlmöglichkeit.
 * @param {string} value Platz der KI oder GENERAL
 * @param {string} label Beschriftung
 * @returns {HTMLLabelElement} Element
 */
function createChoice(value, label) {
    const choice = document.createElement('label');
    choice.innerHTML = '<input name="about" type="radio"><span></span>';
    choice.lastChild.textContent = label;
    const input = choice.querySelector('input');
    input.checked = draft.about === value;
    input.addEventListener('change', () => {
        draft.about = value;
    });
    return choice;
}
