/**
 * Punktestand: Runden zusammenzählen und aus Sicht des Spielers anzeigen. Dazu die Spielstärke in Tilo.
 */

/** @typedef {import('./api.js').Rating} Rating */

/**
 * Summe aller Runden.
 * @param {number[][]} score Ergebnis je Runde
 * @returns {number[]} Punkte von Team 0 und Team 1
 */
export function total(score) {
    return score.reduce(([a, b], [c, d]) => [a + c, b + d], [0, 0]);
}

/**
 * Stellt das eigene Team nach vorn.
 * @param {number[]} points Punkte von Team 0 und Team 1
 * @param {number} you eigener Platz
 * @returns {number[]} eigene Punkte und die der Gegner
 */
export function ownFirst([team0, team1], you) {
    return you % 2 ? [team1, team0] : [team0, team1];
}

/**
 * Formatiert Punkte, das eigene Team zuerst.
 * @param {number[]} points Punkte von Team 0 und Team 1
 * @param {number} you eigener Platz
 * @returns {string} z. B. "440 : 300"
 */
export function formatScore(points, you) {
    return ownFirst(points, you).join(' : ');
}

/**
 * Formatiert die Spielstärke.
 * @param {Rating} rating Spielstärke
 * @returns {string} z. B. "62 Tilo · Profi"
 */
export function formatRating({tilo, level, provisional}) {
    return `${tilo} Tilo · ${level}${provisional ? ' (vorläufig)' : ''}`;
}

/**
 * Formatiert eine Änderung der Spielstärke.
 * @param {{before: number, after: number}} change Tilo vorher und nachher
 * @returns {string} z. B. "41,3 → 42,9 Tilo"
 */
export function formatChange({before, after}) {
    const format = tilo => tilo.toLocaleString('de', {minimumFractionDigits: 1, maximumFractionDigits: 1});
    return `${format(before)} → ${format(after)} Tilo`;
}
