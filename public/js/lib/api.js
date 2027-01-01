/**
 * Zugriff auf api/table.php. Jede Antwort ist der ganze Tisch aus Sicht des Spielers.
 */

/**
 * Tisch, wie ihn api/table.php liefert (table_view() in api/lib/tables.php).
 * @typedef {Object} Table
 * @property {number} version zählt jede Änderung
 * @property {string} name Name des Tischs
 * @property {number} you eigener Platz (0 bis 3)
 * @property {number} host Platz des Gastgebers
 * @property {{name: string, state: string, auto: boolean, rating: ?Rating}[]} seats Plätze; state: here, away, left oder
 *     free; auto: die KI zieht für den Spieler
 * @property {?{reason: string, changes: ?{name: string, before: number, after: number}[]}} rated Wertung nach der Partie: Tilo vorher und
 *     nachher je Platz (null = nicht gewertet) oder der Grund, warum sie nicht zählt
 * @property {{openHands: boolean, forceWish: boolean, blockTichu: boolean, net: string, times: Object<string, number>}} options
 *     Einstellungen (DEFAULT_OPTIONS in api/lib/tables.php), Zeiten in Sekunden
 * @property {string[]} nets Namen der KIs, aus denen der Gastgeber wählen kann (options.net)
 * @property {?number} reporter Platz des Spielers, der gerade ein Fehlverhalten notiert; so lange ruht das Spiel
 * @property {?Game} game Spielstand, null vor der ersten Partie
 * @property {string} [session] nur nach "join": weist den Spieler künftig aus
 */

/**
 * Spielstärke (api/lib/ratings.php).
 * @typedef {Object} Rating
 * @property {number} tilo 0 bis 100
 * @property {string} level Name der Stufe
 * @property {boolean} provisional ob erst wenige Partien gewertet sind
 */

/**
 * Spielstand; die Felder beschreiben api/lib/game.php und table_view() in api/lib/tables.php.
 * @typedef {Object} Game
 * @property {string} phase
 * @property {number} turn
 * @property {number} move
 * @property {string[]} pending
 * @property {string[]} hand
 * @property {string[]} given
 * @property {string[]} received
 * @property {number[]} counts
 * @property {number[]} announcements
 * @property {{player: number, type: string, rank: number, cards: string[]}[]} trick
 * @property {number} wish
 * @property {number[]} points
 * @property {number[]} finished
 * @property {{player: number, action: string, value: *}[]} log
 * @property {number[][]} score
 * @property {string[]} playable
 * @property {string[]} suggestion
 * @property {string[]} bomb
 * @property {boolean} canTichu
 * @property {?string[][]} hands alle Handkarten, null ohne offene Handkarten
 */

/**
 * Platz eines Spielers, wie ihn der Browser sich merkt.
 * @typedef {Object} Seat
 * @property {string} table Name des Tischs
 * @property {string} name Name des Spielers
 * @property {string} session Session, '' ohne
 */

/** Adresse des Endpunkts, relativ zu diesem Modul. */
const TABLE_URL = new URL('../../api/table.php', import.meta.url).href;

/** Nach dieser Zeit gilt eine Anfrage als verloren (der Server antwortet spätestens nach 10 s), in Millisekunden. */
const TIMEOUT = 20000;

/** Der Server hat geantwortet, aber abgelehnt; status ist der HTTP-Status, 0 ohne Antwort. */
export class ApiError extends Error {
    /**
     * @param {number} status HTTP-Status
     * @param {string} message Meldung
     */
    constructor(status, message) {
        super(message);
        this.status = status;
    }
}

/**
 * Wartet auf einen neueren Stand des Tischs.
 * @param {Seat} seat Platz des Spielers
 * @param {number} since bekannte Version
 * @param {AbortSignal} signal bricht die Anfrage ab
 * @returns {Promise<Table>} der Tisch, nach spätestens 10 s auch unverändert
 * @throws {ApiError}
 */
export function waitForTable(seat, since, signal) {
    return request(`${TABLE_URL}?${new URLSearchParams({table: seat.table, since: String(since)})}`, seat, {signal});
}

/**
 * Schreibender API-Aufruf: schickt eine Aktion.
 *
 * Der Aufruf weicht bewusst von der Vorlage ab, dort heißt er apiWrite(url, options) und schickt das API-Token mit:
 * Hier gibt es nur einen Endpunkt, und ein Spieler weist sich mit der Session seines Platzes aus.
 * @param {Seat} seat Platz des Spielers
 * @param {string} action Aktion
 * @param {Object} fields weitere Felder (name, value, move)
 * @param {AbortSignal} signal bricht die Anfrage ab
 * @returns {Promise<Table>} der Tisch nach der Aktion
 * @throws {ApiError}
 */
export function apiWrite(seat, action, fields, signal) {
    return request(TABLE_URL, seat, {
        method: 'POST',
        body: JSON.stringify({table: seat.table, action, ...fields}),
        signal,
    });
}

/**
 * fetch() mit Session, Zeitgrenze und einheitlichem Fehler.
 * @param {string} url Adresse
 * @param {Seat} seat Platz des Spielers
 * @param {RequestInit} options fetch()-Optionen mit signal
 * @returns {Promise<Table>} dekodierte Antwort
 * @throws {ApiError}
 */
async function request(url, seat, options) {
    const controller = new AbortController();
    const abort = () => controller.abort();
    const timer = setTimeout(abort, TIMEOUT);
    options.signal.addEventListener('abort', abort);
    try {
        const res = await fetch(url, {...options, signal: controller.signal, headers: {'X-Session': seat.session}});
        const body = await res.json().catch(() => null);
        if (!res.ok || !body) throw new ApiError(res.ok ? 0 : res.status, body?.error || `HTTP ${res.status}`);
        return body;
    } catch (err) {
        throw err instanceof ApiError ? err : new ApiError(0, 'Keine Verbindung zum Server.');
    } finally {
        clearTimeout(timer);
        options.signal.removeEventListener('abort', abort);
    }
}
