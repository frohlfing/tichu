/**
 * Karten als Elemente. Eine Karte ist überall ihr Kürzel ("S5", "Ph"), so heißen auch die Bilder.
 */

/** Ordner der Kartenbilder. */
const CARDS_URL = new URL('../../images/cards/', import.meta.url).href;

/**
 * Lädt alle Kartenbilder vor, damit beim Spielen keine Karte verspätet erscheint.
 * @returns {void}
 */
export function preloadCards() {
    const names = ['back', 'Hu', 'Ma', 'Dr', 'Ph'];
    for (const suit of 'SBGR') {
        for (const rank of '23456789ZBDKA') names.push(suit + rank);
    }
    for (const name of names) new Image().src = `${CARDS_URL}${name}.webp`;
}

/**
 * Erzeugt eine Karte.
 * @param {string} [card] Kürzel, ohne Angabe die Rückseite
 * @returns {HTMLDivElement} Element mit dem Kürzel in dataset.card
 */
export function createCard(card) {
    const element = document.createElement('div');
    element.className = 'card';
    element.style.backgroundImage = `url("${CARDS_URL}${card || 'back'}.webp")`;
    if (card) element.dataset.card = card;
    return element;
}

/**
 * Erzeugt mehrere verdeckte Karten.
 * @param {number} count Anzahl
 * @returns {HTMLDivElement[]} Elemente
 */
export function createBacks(count) {
    return Array.from({length: count}, () => createCard());
}
