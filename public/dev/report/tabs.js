/**
 * Kartenreiter der Berichte. Der offene Reiter steht in der Adresse (#name), so bleibt er beim Neuladen und lässt sich verlinken.
 */

/**
 * Baut die Kartenreiter auf und zeigt den aus der Adresse, sonst den angegebenen.
 * @param {HTMLElement} bar Leiste für die Knöpfe
 * @param {Array<[string, string]>} tabs Je Reiter die id seines Bereichs und der Titel
 * @param {string} first Reiter ohne Angabe in der Adresse
 * @param {function(string): void} [onShow] Bekommt die id des Reiters, sobald sein Bereich sichtbar ist
 */
export function createTabs(bar, tabs, first, onShow = () => {}) {
    const buttons = tabs.map(([id, title]) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.id = `tab-${id}`;
        button.textContent = title;
        button.setAttribute('role', 'tab');
        button.setAttribute('aria-controls', id);
        button.addEventListener('click', () => {
            history.replaceState(null, '', `#${id}`);
            show();
        });
        const panel = document.getElementById(id);
        panel.setAttribute('role', 'tabpanel');
        panel.setAttribute('aria-labelledby', button.id);
        return button;
    });

    function show() {
        const wanted = location.hash.slice(1);
        const open = tabs.some(([id]) => id === wanted) ? wanted : first;
        tabs.forEach(([id], i) => {
            document.getElementById(id).hidden = id !== open;
            buttons[i].setAttribute('aria-selected', String(id === open));
            buttons[i].tabIndex = id === open ? 0 : -1;
        });
        onShow(open);
    }

    bar.setAttribute('role', 'tablist');
    bar.append(...buttons);
    bar.addEventListener('keydown', (event) => {
        const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
        if (step) {
            const next = buttons.at((buttons.indexOf(document.activeElement) + step) % buttons.length);
            next.focus();
            next.click();
        }
    });
    addEventListener('hashchange', show);
    show();
}
