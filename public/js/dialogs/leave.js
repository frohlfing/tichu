/**
 * Dialog "Tisch verlassen?".
 */

import {openOverlay} from '../ui/overlay.js';

/**
 * Öffnet den Dialog.
 * @param {function(): void} onLeave läuft bei "Ja"
 * @param {function(): void} onStay läuft bei "Nein"
 * @returns {void}
 */
export function openLeave(onLeave, onStay) {
    openOverlay('leave', 'Tisch verlassen?', ['Die KI spielt für dich weiter. Mit demselben Namen kommst du zurück.'], [
        {label: 'Ja', onClick: onLeave},
        {label: 'Nein', onClick: onStay},
    ]);
}
