/**
 * Dialoge über der Spielfläche und kurze Meldungen. Es ist höchstens ein Dialog offen.
 */

/** Behälter des Dialogs. */
const dialog = document.getElementById('dialog');

/** Kurze Meldung. */
const toast = document.getElementById('toast');

/** So lange steht eine Meldung, in Millisekunden. */
const TOAST_TIME = 4000;

/** Kennung des offenen Dialogs, '' ohne. */
let openKey = '';

/** Blendet die Meldung aus. */
let toastTimer = 0;

toast.addEventListener('click', () => {
    toast.hidden = true;
});

/**
 * Zeigt einen Dialog; ein anderer wird ersetzt. Ist derselbe schon offen, bleibt er stehen.
 * @param {string} key Kennung, z. B. "wish"
 * @param {string} title Überschrift
 * @param {(string|HTMLElement)[]} lines Textzeilen oder fertige Elemente
 * @param {{label: string, onClick: function(): void}[]} buttons Knöpfe; jeder schließt den Dialog
 * @returns {void}
 */
export function openOverlay(key, title, lines, buttons) {
    if (openKey === key) return;
    openKey = key;
    const heading = document.createElement('h3');
    heading.textContent = title;
    const paragraphs = lines.map(line => {
        if (typeof line !== 'string') return line;
        const p = document.createElement('p');
        p.textContent = line;
        return p;
    });
    const bar = document.createElement('div');
    bar.className = 'dialogbuttons';
    for (const {label, onClick} of buttons) {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = label;
        button.addEventListener('click', () => {
            closeOverlay(key);
            onClick();
        });
        bar.append(button);
    }
    dialog.replaceChildren(heading, ...paragraphs, bar);
    dialog.hidden = false;
}

/**
 * Ermittelt, ob ein Dialog offen ist.
 * @param {string} key Kennung
 * @returns {boolean} true, wenn er offen ist
 */
export function isOverlayOpen(key) {
    return openKey === key;
}

/**
 * Schließt einen Dialog, wenn er offen ist.
 * @param {string} key Kennung
 * @returns {void}
 */
export function closeOverlay(key) {
    if (openKey !== key) return;
    openKey = '';
    dialog.hidden = true;
}

/**
 * Zeigt eine kurze Meldung.
 * @param {string} message Meldung
 * @returns {void}
 */
export function showToast(message) {
    clearTimeout(toastTimer);
    toast.textContent = message;
    toast.hidden = false;
    toastTimer = setTimeout(() => {
        toast.hidden = true;
    }, TOAST_TIME);
}
