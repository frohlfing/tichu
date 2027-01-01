/**
 * Option "Button für automatisches Ziehen": ob es am Spieltisch den Knopf "Automatik" gibt. Das merkt sich der Browser; ob die KI
 * gerade zieht, weiß der Server (seats[].auto).
 */

/** Schlüssel der Einstellung im localStorage. */
const AUTO_KEY = 'tichu_auto';

/**
 * Ermittelt, ob die Option an ist.
 * @returns {boolean} true, wenn sie an ist
 */
export function isAutoOffered() {
    return localStorage.getItem(AUTO_KEY) === '1';
}

/**
 * Schaltet die Option an oder aus.
 * @param {boolean} isOffered true = an
 * @returns {void}
 */
export function setAutoOffered(isOffered) {
    localStorage.setItem(AUTO_KEY, isOffered ? '1' : '');
}
