/**
 * Töne. Ob sie an sind, merkt sich der Browser.
 */

/** Schlüssel der Einstellung im localStorage. */
const MUTED_KEY = 'tichu_muted';

/** Lautstärke (0 bis 1). */
const VOLUME = 0.5;

/** Name => geladener Ton. @type {Object<string, HTMLAudioElement>} */
const sounds = {};
for (const name of ['announce', 'bomb', 'play0', 'play1', 'play2', 'play3', 'schupf', 'score', 'select', 'shuffle',
    'take']) {
    sounds[name] = new Audio(new URL(`../../sounds/${name}.mp3`, import.meta.url).href);
    sounds[name].volume = VOLUME;
}

/**
 * Spielt einen Ton, wenn Töne an sind und die Seite sichtbar ist.
 * @param {string} name Name des Tons
 * @returns {void}
 */
export function playSound(name) {
    if (isMuted() || document.hidden) return;
    sounds[name].currentTime = 0;
    // Vor dem ersten Antippen der Seite verbietet der Browser Töne.
    sounds[name].play().catch(() => {});
}

/**
 * Ermittelt, ob die Töne aus sind.
 * @returns {boolean} true, wenn sie aus sind
 */
export function isMuted() {
    return localStorage.getItem(MUTED_KEY) === '1';
}

/**
 * Schaltet die Töne an oder aus.
 * @param {boolean} muted true = aus
 * @returns {void}
 */
export function setMuted(muted) {
    localStorage.setItem(MUTED_KEY, muted ? '1' : '');
}
