/**
 * Dialog mit dem Ergebnis einer Runde oder der ganzen Partie.
 */

import {formatChange, formatScore, ownFirst, total} from '../lib/score.js';
import {openOverlay} from '../ui/overlay.js';

/** @typedef {import('../lib/api.js').Table} Table */

/** Kennung des Dialogs. */
export const RESULT_KEY = 'result';

/**
 * Öffnet den Dialog.
 * @param {Table} table Tisch nach der Runde (roundover) oder der Partie (gameover)
 * @param {function(): void} onLobby läuft nach der Partie, wenn der Spieler zur Lobby will
 * @returns {void}
 */
export function openResult({game, you, rated}, onLobby) {
    const round = `Diese Runde: ${formatScore(game.score.at(-1), you)}`;
    if (game.phase === 'roundover') {
        openOverlay(RESULT_KEY, 'Runde beendet', [
            round,
            `Gesamt: ${formatScore(total(game.score), you)}`,
            'Gleich geht es weiter.',
        ], [{label: 'Ok', onClick: () => {}}]);
        return;
    }
    const [ours, theirs] = ownFirst(total(game.score), you);
    openOverlay(RESULT_KEY, ours > theirs ? 'Gewonnen!' : 'Verloren', [
        round,
        `Endstand: ${ours} : ${theirs}`,
        ...describeRating(rated),
    ], [{label: 'Zur Lobby', onClick: onLobby}]);
}

/**
 * Beschreibt, wie sich die Spielstärke der Menschen geändert hat.
 * @param {Table['rated']} rated Wertung, null ohne (die Partie begann vor ihrer Einführung)
 * @returns {string[]} Zeilen für den Dialog
 */
function describeRating(rated) {
    if (!rated) return [];
    if (rated.reason) return [`Ohne Wertung: ${rated.reason}`];
    return rated.changes.filter(Boolean).map(change => `${change.name}: ${formatChange(change)}`);
}
