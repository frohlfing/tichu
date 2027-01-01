/**
 * Dialog "Drachen verschenken": welcher Gegner den Stich bekommt.
 */

import {openOverlay} from '../ui/overlay.js';

/** Kennung des Dialogs. */
export const DRAGON_KEY = 'dragon';

/**
 * Öffnet den Dialog.
 * @param {function(number): void} onGive bekommt die Seite des Beschenkten: 1 = rechts, 3 = links
 * @returns {void}
 */
export function openDragon(onGive) {
    openOverlay(DRAGON_KEY, 'Drachen verschenken', [], [
        {label: 'Links', onClick: () => onGive(3)},
        {label: 'Rechts', onClick: () => onGive(1)},
    ]);
}
