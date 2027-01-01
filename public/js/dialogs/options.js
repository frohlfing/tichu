/**
 * Dialog mit den Optionen. Ton und automatisches Ziehen gelten nur für diesen Browser, alles andere für den ganzen
 * Tisch: Der Server speichert es, und nur der Gastgeber kann es ändern (DEFAULT_OPTIONS in api/lib/tables.php).
 */

import {isAutoOffered, setAutoOffered} from '../lib/auto.js';
import {act} from '../lib/connection.js';
import {isMuted, setMuted} from '../lib/sound.js';
import {openOverlay, showToast} from '../ui/overlay.js';

/** @typedef {import('../lib/api.js').Table} Table */

/** Kennung des Dialogs. */
export const OPTIONS_KEY = 'options';

/** Schalter des Tischs: Name der Option, Beschriftung und Tooltip. */
const SWITCHES = [
    ['openHands', 'Offene Handkarten', 'Alle am Tisch sehen alle Handkarten. Die KI nutzt dieses Wissen nicht.'],
    ['forceWish', 'Wunsch erzwingen', 'Wer den Mah Jong spielt, muss sich eine Karte wünschen.'],
    ['blockTichu', 'Keine Doppelansage im Team',
        'Hat der Partner Tichu angesagt, ist der eigene Tichu-Knopf gesperrt. Sonst fragt er nur nach.'],
];

/**
 * Zeiten: Name, Beschriftung, größter Wert in Sekunden und Tooltip. Außer der ersten sind sie nur für die Entwicklung
 * gedacht.
 */
const TIMES = [
    ['think', 'KI-Verzögerung', 5,
        'So lange überlegt die KI im Mittel vor jedem Zug. Die wirkliche Zeit schwankt um diesen Wert.'],
    ['take', 'Stich bleibt liegen', 10,
        'So lange liegt ein gewonnener Stich noch auf dem Tisch. In dieser Zeit kann eine Bombe fallen.'],
    ['result', 'Rundenabrechnung', 60, 'So lange steht das Ergebnis, bevor die nächste Runde beginnt.'],
    ['play', 'Pause nach Zug', 3, 'So lange wartet die Anzeige, nachdem Karten gespielt wurden.'],
    ['dog', 'Pause nach Hund', 3, 'So lange bleibt der Hund liegen, bevor er zum Partner fliegt.'],
    ['flight', 'Karten fliegen', 3, 'So lange fliegen die Karten beim Schupfen und beim Abräumen eines Stichs.'],
    ['bomb', 'Bombe werfen', 3, 'So lange erscheint der Schriftzug, wenn eine Bombe fällt.'],
    ['score', 'Punktestand blinkt', 3, 'So lange blinkt der Punktestand nach einer Runde.'],
    ['hold', 'Tichu-Knopf halten', 3, 'So lange muss man den Tichu-Knopf für eine Ansage gedrückt halten.'],
];

/** Bedienelemente des offenen Dialogs je Option. @type {Object<string, HTMLInputElement|HTMLSelectElement>} */
let inputs = {};

/** Hinweis für alle außer dem Gastgeber, warum die Optionen gesperrt sind. */
const hint = document.createElement('p');
hint.className = 'optionhint';
hint.textContent = 'Die gesperrten Optionen stellt der Gastgeber ein.';

/** Gezeichneter Tisch. @type {Table} */
let table;

/**
 * Öffnet den Dialog.
 * @param {Table} current Tisch
 * @param {function(): void} onClose läuft nach dem Schließen
 * @returns {void}
 */
export function openOptions(current, onClose) {
    inputs = {};
    const sound = createSwitch('Ton', 'Töne in diesem Browser. Die Mitspieler betrifft das nicht.',
        isOn => setMuted(!isOn));
    sound.querySelector('input').checked = !isMuted();
    const auto = createSwitch('Button für automatisches Ziehen',
        'Zeigt oben den Knopf „Automatik“ (Roboter). Damit zieht die KI für dich, bis du ihn wieder drückst.', offerAuto);
    auto.querySelector('input').checked = isAutoOffered();
    const rows = [sound, auto];
    for (const [name, label, tooltip] of SWITCHES) {
        const row = createSwitch(label, tooltip, isOn => change({[name]: isOn}));
        inputs[name] = row.querySelector('input');
        rows.push(row);
    }
    const net = createSelect('KI-Spieler', 'So spielen alle KIs am Tisch. tichu-316k-v3 ist die stärkste, aber auch die langsamste: Sie probiert ihre Züge erst aus.\nEine Änderung gilt sofort.', current.nets,
        name => change({net: name}));
    inputs.net = net.querySelector('select');
    rows.push(net);
    for (const [name, label, max, tooltip] of TIMES) {
        const row = createSlider(label, tooltip, max, seconds => change({times: {[name]: seconds}}));
        inputs[name] = row.querySelector('input');
        rows.push(row);
    }
    updateOptions(current);
    openOverlay(OPTIONS_KEY, 'Optionen', [...rows, hint], [{label: 'Ok', onClick: onClose}]);
}

/**
 * Bringt den offenen Dialog auf den neuesten Stand.
 * @param {Table} current Tisch
 * @returns {void}
 */
export function updateOptions(current) {
    table = current;
    const {options, host, you} = table;
    const isHost = host === you;
    for (const [name] of SWITCHES) {
        inputs[name].checked = options[name];
        inputs[name].disabled = !isHost;
    }
    inputs.net.value = options.net;
    inputs.net.disabled = !isHost;
    for (const [name] of TIMES) {
        inputs[name].disabled = !isHost;
        // Einen Regler, der gerade gezogen wird, nicht unter dem Finger verschieben.
        if (inputs[name].matches(':active')) continue;
        inputs[name].value = String(options.times[name]);
        showSeconds(inputs[name]);
    }
    hint.hidden = isHost;
}

/**
 * Schaltet das automatische Ziehen frei oder ab. Beim Abschalten spielt der Spieler wieder selbst, denn der Knopf dafür
 * verschwindet.
 * @param {boolean} isOffered true = frei
 * @returns {void}
 */
function offerAuto(isOffered) {
    setAutoOffered(isOffered);
    if (!isOffered && table.seats[table.you].auto) void send('auto', false);
}

/**
 * Schickt geänderte Optionen des Tischs an den Server.
 * @param {Object} changes Option => neuer Wert
 * @returns {void}
 */
function change(changes) {
    void send('options', changes);
}

/**
 * Schickt eine Aktion. Lehnt der Server sie ab, zeigt der Dialog wieder den bisherigen Stand.
 * @param {string} action Aktion
 * @param {*} value Wert
 * @returns {Promise<void>}
 */
async function send(action, value) {
    try {
        await act(action, value);
    } catch (err) {
        showToast(err.message);
        updateOptions(table);
    }
}

/**
 * Erzeugt eine Zeile mit einem Schalter.
 * @param {string} label Beschriftung
 * @param {string} tooltip Erklärung
 * @param {function(boolean): void} onChange bekommt nach dem Umschalten den neuen Wert
 * @returns {HTMLLabelElement} Zeile
 */
function createSwitch(label, tooltip, onChange) {
    const row = document.createElement('label');
    row.className = 'option';
    row.title = tooltip;
    row.innerHTML = '<span></span><input type="checkbox">';
    row.firstChild.textContent = label;
    row.querySelector('input').addEventListener('change', e => onChange(e.target.checked));
    return row;
}

/**
 * Erzeugt eine Zeile mit einer Auswahlliste.
 * @param {string} label Beschriftung
 * @param {string} tooltip Erklärung
 * @param {string[]} values Werte zur Auswahl
 * @param {function(string): void} onChange bekommt den gewählten Wert
 * @returns {HTMLLabelElement} Zeile
 */
function createSelect(label, tooltip, values, onChange) {
    const row = document.createElement('label');
    row.className = 'option';
    row.title = tooltip;
    row.innerHTML = '<span></span><select></select>';
    row.firstChild.textContent = label;
    const select = row.querySelector('select');
    select.append(...values.map(value => new Option(value, value)));
    select.addEventListener('change', () => onChange(select.value));
    return row;
}

/**
 * Erzeugt eine Zeile mit einem Schieberegler für eine Zeit.
 * @param {string} label Beschriftung
 * @param {string} tooltip Erklärung
 * @param {number} max größter Wert in Sekunden
 * @param {function(number): void} onChange bekommt nach dem Loslassen den neuen Wert in Sekunden
 * @returns {HTMLLabelElement} Zeile
 */
function createSlider(label, tooltip, max, onChange) {
    const row = document.createElement('label');
    row.className = 'option';
    row.title = tooltip;
    row.innerHTML = '<span></span><input type="range" min="0"><output></output>';
    row.firstChild.textContent = label;
    const input = row.querySelector('input');
    input.step = max > 10 ? '1' : max > 3 ? '0.1' : '0.05';
    input.max = String(max);
    input.addEventListener('input', () => showSeconds(input));
    input.addEventListener('change', () => onChange(Number(input.value)));
    return row;
}

/**
 * Zeigt den Wert eines Reglers an.
 * @param {HTMLInputElement} input Regler
 * @returns {void}
 */
function showSeconds(input) {
    input.nextElementSibling.textContent = `${Number(input.value).toLocaleString('de-DE')} s`;
}
