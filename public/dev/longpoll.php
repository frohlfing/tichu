<?php

/**
 * Gegenstelle zu longpoll.html: prüft, ob der Server Long Polling verträgt.
 *
 * GET  /dev/longpoll.php?mode=info               -> PHP-Version, Anbindung und Laufzeitgrenze
 * GET  /dev/longpoll.php?mode=hold&seconds=5     -> antwortet erst nach der angegebenen Zeit (höchstens 170 s)
 * GET  /dev/longpoll.php?mode=wait&since=12      -> antwortet, sobald eine neuere Nachricht vorliegt, spätestens nach 25 s
 * POST /dev/longpoll.php?id=abc                  -> legt eine Nachricht ab
 */

require_once __DIR__ . '/../../config.php';
require_once __DIR__ . '/../api/lib/http.php';

/**
 * Datei mit der letzten Nachricht.
 * @var string Absoluter Pfad
 */
const MESSAGE_FILE = DATA_DIR . '/longpoll.json';

/**
 * Längste Wartezeit im Modus "wait".
 * @var int Sekunden
 */
const WAIT_SECONDS = 25;

/**
 * Abstand, in dem "wait" nach einer neuen Nachricht schaut.
 * @var int Mikrosekunden
 */
const CHECK_INTERVAL = 200_000;

/**
 * Liest die letzte Nachricht unter Sperre und ersetzt sie auf Wunsch durch die nächste.
 * @param string|null $newId Kennung der neuen Nachricht oder null, um nur zu lesen
 * @return array{count: int, id: string, sent: float} die (neue) letzte Nachricht
 */
function message(?string $newId = null): array
{
    $fh = fopen(MESSAGE_FILE, 'c+');
    if (!$fh) {
        json_error(500, 'Daten-Ordner fehlt oder ist nicht beschreibbar');
    }
    flock($fh, $newId === null ? LOCK_SH : LOCK_EX);
    $message = json_decode(stream_get_contents($fh), true) ?: ['count' => 0, 'id' => '', 'sent' => 0.0];
    if ($newId !== null) {
        $message = ['count' => $message['count'] + 1, 'id' => $newId, 'sent' => microtime(true)];
        ftruncate($fh, 0);
        rewind($fh);
        fwrite($fh, json_encode($message));
        fflush($fh);
    }
    flock($fh, LOCK_UN);
    fclose($fh);
    return $message;
}

header('Cache-Control: no-store');
$start = microtime(true);

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    json_response(200, message(substr((string)($_GET['id'] ?? ''), 0, 40)));
}

switch ($_GET['mode'] ?? '') {
    case 'info':
        json_response(200, [
            'php' => PHP_VERSION,
            'sapi' => PHP_SAPI,
            'maxExecutionTime' => (int)ini_get('max_execution_time'),
            'count' => message()['count'],
        ]);

    case 'hold':
        $seconds = max(1, min(170, (int)($_GET['seconds'] ?? 5)));
        set_time_limit($seconds + 10);
        // In kleinen Schritten, denn ein Signal kann sleep() vorzeitig beenden.
        while (microtime(true) - $start < $seconds) {
            usleep(CHECK_INTERVAL);
        }
        json_response(200, ['start' => $start, 'end' => microtime(true)]);

    case 'wait':
        $since = (int)($_GET['since'] ?? 0);
        set_time_limit(WAIT_SECONDS + 10);
        $message = message();
        while ($message['count'] <= $since && microtime(true) - $start < WAIT_SECONDS) {
            usleep(CHECK_INTERVAL);
            $message = message();
        }
        json_response(200, $message);

    default:
        json_error(400, 'Unbekannter Modus');
}
