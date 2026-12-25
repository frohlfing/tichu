/**
 * Anmeldung: Name und Tisch.
 */

import {join, savedSeat} from '../lib/connection.js';
import {showToast} from '../ui/overlay.js';

/** Formular der Anmeldung. */
const form = document.getElementById('loginForm');

/** Eingabefeld für den Namen des Spielers. */
const nameInput = document.getElementById('playerName');

/** Eingabefeld für den Namen des Tischs. */
const tableInput = document.getElementById('tableName');

/** Knopf „Betreten“. */
const submitButton = document.getElementById('loginBtn');

form.addEventListener('submit', async e => {
    e.preventDefault();
    submitButton.disabled = true;
    try {
        await join(tableInput.value.trim(), nameInput.value.trim());
    } catch (err) {
        showToast(err.message);
    } finally {
        submitButton.disabled = false;
    }
});

/**
 * Füllt die Felder mit den zuletzt benutzten Namen.
 * @returns {void}
 */
export function showLogin() {
    const seat = savedSeat();
    nameInput.value = seat.name;
    tableInput.value = seat.table;
    submitButton.disabled = false;
}
