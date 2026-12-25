/**
 * Hält den Bildschirm an (Screen Wake Lock). Das geht nur über HTTPS; kann oder will der Browser nicht (z. B. im
 * Energiesparmodus), schaltet sich der Bildschirm wie gewohnt ab.
 */

/** Ob der Bildschirm anbleiben soll. */
let isWanted = false;

/** Ob gerade eine Sperre angefordert wird. */
let isRequesting = false;

/** Aktive Sperre, null ohne. @type {?WakeLockSentinel} */
let lock = null;

// Im Hintergrund gibt der Browser die Sperre frei, beim Zurückkommen braucht es eine neue.
document.addEventListener('visibilitychange', update);

/**
 * Legt fest, ob der Bildschirm anbleiben soll.
 * @param {boolean} on true = anlassen
 * @returns {void}
 */
export function setKeepAwake(on) {
    isWanted = on;
    void update();
}

/**
 * Fordert die Sperre an oder gibt sie frei, je nachdem, was gewünscht ist.
 * @returns {Promise<void>}
 */
async function update() {
    if (!isWanted) {
        void lock?.release();
        lock = null;
        return;
    }
    if (!navigator.wakeLock || document.hidden || isRequesting || (lock && !lock.released)) return;
    isRequesting = true;
    try {
        lock = await navigator.wakeLock.request('screen');
    } catch {
        lock = null; // Abgelehnt; mit dem nächsten Stand des Tischs folgt ein neuer Versuch.
    } finally {
        isRequesting = false;
    }
    // Inzwischen kann die Partie zu Ende sein.
    if (!isWanted) void update();
}
