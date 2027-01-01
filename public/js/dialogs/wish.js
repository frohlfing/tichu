/**
 * Dialog "Wunsch" nach dem Mah Jong.
 */

import {openOverlay} from '../ui/overlay.js';

/** Kennung des Dialogs. */
export const WISH_KEY = 'wish';

/** Beschriftung der Wünsche ab Rang 2. */
export const WISHES = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A'];

/**
 * Öffnet den Dialog.
 * @param {boolean} isForced ob man sich etwas wünschen muss (Hausregel)
 * @param {function(number): void} onWish bekommt den gewünschten Rang, 0 = kein Wunsch
 * @returns {void}
 */
export function openWish(isForced, onWish) {
    const buttons = WISHES.map((label, i) => ({label, onClick: () => onWish(i + 2)}));
    if (!isForced) buttons.push({label: 'Kein Wunsch', onClick: () => onWish(0)});
    openOverlay(WISH_KEY, 'Wunsch', [], buttons);
}
