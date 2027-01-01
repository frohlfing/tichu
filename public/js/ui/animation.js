/**
 * Animationen auf dem Spieltisch. Jede endet von selbst, auch wenn die Seite nicht sichtbar ist.
 *
 * Seiten des Tischs: 0 = unten (der Spieler selbst), 1 = rechts, 2 = oben (Partner), 3 = links.
 */

/** Spielfläche (1080 x 1920, auf das Fenster skaliert). */
const wrapper = document.getElementById('wrapper');

/** Drehung der Karten je Seite in Grad. */
const ANGLES = [0, -90, 180, 90];

/** Punkt außerhalb der Spielfläche je Seite, zu dem Karten fliegen. */
const EXITS = [[540, 2010], [1170, 900], [540, -90], [-90, 900]];

/**
 * Wartet.
 * @param {number} ms Millisekunden
 * @returns {Promise<void>}
 */
export function delay(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

/**
 * Lässt Elemente gleichzeitig zu einer Seite des Tischs fliegen und entfernt sie.
 * @param {{element: HTMLElement, from: number, to: number, target?: HTMLElement}[]} flights Element, Seite, von der es
 *     kommt, Seite, zu der es fliegt, und bei Bedarf das genaue Ziel
 * @param {number} duration Dauer in Millisekunden
 * @returns {Promise<void>}
 */
export async function fly(flights, duration) {
    if (document.hidden) {
        for (const {element} of flights) element.remove();
        return;
    }
    // Erst alle Punkte messen: Sobald ein Element umzieht, rücken die übrigen nach.
    const paths = flights.map(({element, target, to}) => ({
        start: center(element),
        end: target ? center(target) : EXITS[to],
    }));
    await Promise.all(flights.map(({element, from, to}, i) => {
        const {start, end} = paths[i];
        const [width, height] = [element.offsetWidth, element.offsetHeight];
        wrapper.append(element);
        element.classList.add('flying');
        element.style.left = `${start[0] - width / 2}px`;
        element.style.top = `${start[1] - height / 2}px`;
        // Auf dem kürzeren Weg drehen.
        let turn = ANGLES[to] - ANGLES[from];
        if (Math.abs(turn) > 180) turn -= Math.sign(turn) * 360;
        return animate(element, [
            {transform: `rotate(${ANGLES[from]}deg)`},
            {transform: `translate(${end[0] - start[0]}px, ${end[1] - start[1]}px) rotate(${ANGLES[from] + turn}deg)`},
        ], duration).then(() => element.remove());
    }));
}

/**
 * Zeigt den Schriftzug einer Bombe.
 * @param {number} duration Dauer in Millisekunden
 * @returns {Promise<void>}
 */
export async function explode(duration) {
    const text = document.createElement('div');
    text.className = 'bombtext';
    text.textContent = 'BOMBE!';
    wrapper.append(text);
    await animate(text, [
        {transform: 'translate(-50%, -50%) scale(.6)', opacity: .5},
        {transform: 'translate(-50%, -50%) scale(1)', opacity: 1, offset: .7},
        {transform: 'translate(-50%, -50%) scale(3)', opacity: 0},
    ], duration);
    text.remove();
}

/**
 * Lässt ein Element kurz aufblinken.
 * @param {HTMLElement} element Element
 * @param {number} duration Dauer in Millisekunden
 * @returns {Promise<void>}
 */
export function flash(element, duration) {
    return animate(element, [{scale: .2}, {scale: 1.3, color: 'yellow'}, {scale: 1}], duration);
}

/**
 * Spielt eine Animation ab. Hält der Browser sie an (Seite im Hintergrund), geht es nach ihrer Dauer trotzdem weiter.
 * @param {HTMLElement} element Element
 * @param {Keyframe[]} frames Schritte
 * @param {number} duration Dauer in Millisekunden
 * @returns {Promise<void>}
 */
async function animate(element, frames, duration) {
    if (document.hidden) return;
    const animation = element.animate(frames, {duration, easing: 'ease-in-out', fill: 'forwards'});
    await Promise.race([animation.finished.catch(() => {}), delay(duration + 200)]);
    animation.cancel();
}

/**
 * Mittelpunkt eines Elements in Koordinaten der Spielfläche.
 * @param {HTMLElement} element Element
 * @returns {number[]} x und y
 */
function center(element) {
    const outer = wrapper.getBoundingClientRect();
    const inner = element.getBoundingClientRect();
    const scale = outer.width / wrapper.offsetWidth;
    return [(inner.left + inner.width / 2 - outer.left) / scale, (inner.top + inner.height / 2 - outer.top) / scale];
}
