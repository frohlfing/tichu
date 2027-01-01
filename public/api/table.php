<?php

/**
 * Der einzige Endpunkt des Spiels. Jede Antwort ist der ganze Tisch aus Sicht des Spielers (table_view() in
 * lib/tables.php).
 *
 * GET  /api/table.php?table=Skat&since=17   -> der Tisch, sobald er eine andere Version als 17 hat, spätestens nach 10 s
 * POST /api/table.php   {"table": "Skat", "action": "join", "name": "Frank"}
 *      -> Platz nehmen oder zurückbekommen; die Antwort enthält zusätzlich "session"
 * POST /api/table.php   {"table": "Skat", "action": "play", "value": ["S5"], "move": 12}
 *      -> alle übrigen Aktionen (act() in lib/tables.php, apply_action() in lib/game.php); move ist der Wert aus dem
 *         Tisch, auf den sich die Aktion bezieht
 *
 * Der Spieler weist sich mit seiner Session im Header X-Session aus.
 *
 * Fehler: 404 = Tisch oder Session gibt es nicht (neu setzen), 409 = jetzt nicht erlaubt (Meldung für den Spieler). Bei
 * allem anderen lohnt ein neuer Versuch.
 */

// JIT macht die KI etwa viermal so schnell. Es muss vor dem Laden ihrer Dateien an sein, sonst übersetzt der OPcache sie ohne.
// Steht opcache.jit auf dem Server auf disable, bleibt es aus.
@ini_set('opcache.jit', 'tracing');

require_once __DIR__ . '/../../config.php';
require_once __DIR__ . '/lib/http.php';
require_once __DIR__ . '/lib/tables.php';

header('Cache-Control: no-store');
$method = $_SERVER['REQUEST_METHOD'];
$session = $_SERVER['HTTP_X_SESSION'] ?? '';

try {
    switch ($method) {
        case 'GET':
            $name = $_GET['table'] ?? '';
            if (!is_string($name) || !preg_match(NAME_PATTERN, $name)) {
                json_error(400, 'Name des Tischs fehlt oder ist ungültig');
            }
            [$table, $seat] = wait_for_table($name, $session, (int)($_GET['since'] ?? 0));
            json_response(200, table_view($table, $seat));

        case 'POST':
            $body = read_json_body();
            $name = $body['table'] ?? '';
            $action = $body['action'] ?? '';
            if (!is_string($name) || !preg_match(NAME_PATTERN, $name) || !is_string($action)) {
                json_error(400, 'Name des Tischs oder Aktion fehlt oder ist ungültig');
            }
            if ($action === 'join') {
                $player = is_string($body['name'] ?? null) ? trim($body['name']) : '';
                [$table, $seat] = join_table($name, $player, $session, microtime(true));
                json_response(200, ['session' => $table['seats'][$seat]['session'], ...table_view($table, $seat)]);
            }
            [$table, $seat] = act($name, $session, $action, $body['value'] ?? null, $body['move'] ?? null,
                microtime(true));
            json_response(200, table_view($table, $seat));

        default:
            json_error(405, "Methode '$method' nicht erlaubt");
    }
} catch (UnknownSessionException $e) {
    json_error(404, $e->getMessage());
} catch (GameException $e) {
    json_error(409, $e->getMessage());
}
