<?php

/**
 * Prüft den Endpunkt table.php über HTTP: An mehreren Tischen spielen je vier Clients gleichzeitig, wie der Browser mit
 * einer dauernd wartenden Anfrage. Zwischendurch reißt die Verbindung ab, Clients gehen und kommen zurück. Gestörte
 * Anfragen (Verbindung weg, HTTP 5xx) wiederholt der Client wie der Browser und zählt sie. Hinterlässt
 * auf dem Server Tische namens "test …"; sie verschwinden von selbst (TABLE_LIFETIME).
 * Beendete Partien werden wie echte aufgezeichnet und für „Spieler 0“ bis „Spieler 3“ gewertet (data/online/).
 *
 * Aufruf: php tests/apitest.php <URL von table.php> [Sekunden] [Tische]
 *         Ausgabe: Fehler, am Ende die Zahlen; Rückgabewert 1 bei Fehlern.
 */

const DATA_DIR = __DIR__; // Nur für tables.php, gespeichert wird hier nichts.
require_once __DIR__ . '/../public/api/lib/tables.php';
require_once __DIR__ . '/check.php';

[, $url, $seconds, $tables] = [...$argv, ...array_slice([null, '', 50, 3], count($argv))];
if (!$url) {
    exit("Aufruf: php tests/apitest.php <URL von table.php> [Sekunden] [Tische]\n");
}
$multi = curl_multi_init();
curl_multi_setopt($multi, CURLMOPT_PIPELINING, CURLPIPE_NOTHING);
$requests = []; // Laufende Anfragen: Nummer des Handles => [Handle, Client, Art, Beginn, Felder]

/**
 * Schickt eine Anfrage los; die Antwort kommt in der Hauptschleife an.
 * @param array $client Client
 * @param string $kind wait (warten) oder die Aktion
 * @param array $body Felder der Aktion
 * @return void
 */
function send(array $client, string $kind, array $body = []): void
{
    global $multi, $requests, $url;
    $handle = curl_init($kind === 'wait'
        ? $url . '?' . http_build_query(['table' => $client['table'], 'since' => $client['version']]) : $url);
    curl_setopt_array($handle, [CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 30,
        CURLOPT_HTTPHEADER => ["X-Session: {$client['session']}", 'Content-Type: application/json']]);
    if ($kind !== 'wait') {
        curl_setopt($handle, CURLOPT_POSTFIELDS,
            json_encode(['table' => $client['table'], 'action' => $kind, ...$body]));
    }
    curl_multi_add_handle($multi, $handle);
    $requests[spl_object_id($handle)] = [$handle, $client['id'], $kind, microtime(true), $body];
}

/**
 * Beendet eine Anfrage.
 * @param CurlHandle $handle Handle der Anfrage
 * @return void
 */
function close(CurlHandle $handle): void
{
    global $multi, $requests;
    curl_multi_remove_handle($multi, $handle);
    unset($requests[spl_object_id($handle)]);
}

/**
 * Bricht alle Anfragen eines Clients ab, wie bei einem Verbindungsabbruch.
 * @param int $id Nummer des Clients
 * @return void
 */
function disconnect(int $id): void
{
    global $requests;
    foreach ($requests as [$handle, $owner]) {
        if ($owner === $id) {
            close($handle);
        }
    }
}

$clients = [];
$run = dechex(random_int(4096, 65535));
for ($id = 0; $id < $tables * 4; $id++) {
    $clients[$id] = ['id' => $id, 'table' => "test $run " . intdiv($id, 4), 'name' => 'Spieler ' . $id % 4,
        'session' => '', 'version' => 0, 'seat' => null, 'backAt' => 0.0, 'left' => false, 'started' => false];
}
$start = microtime(true);
$counts = ['Antworten' => 0, 'Züge' => 0, 'überholte Züge' => 0, 'Ausfälle' => 0, 'Abgänge' => 0, 'Rückkehrer' => 0,
    'Störungen' => 0];
$changes = [];  // Tisch => Version => Zeit, zu der sie zuerst ankam
$delays = [];
$replies = [];
$longest = 0.0;
$lastAnswer = array_fill(0, count($clients), $start);

foreach ($clients as $client) {
    send($client, 'join', ['name' => $client['name']]);
}

while (microtime(true) - $start < $seconds) {
    curl_multi_exec($multi, $active);
    curl_multi_select($multi, 0.05);
    $now = microtime(true);

    while ($info = curl_multi_info_read($multi)) {
        $handle = $info['handle'];
        [, $id, $kind, $sentAt, $body] = $requests[spl_object_id($handle)];
        $status = curl_getinfo($handle, CURLINFO_RESPONSE_CODE);
        $view = json_decode((string)curl_multi_getcontent($handle), true);
        close($handle);
        $client = &$clients[$id];
        $counts['Antworten']++;
        $longest = max($longest, $now - $lastAnswer[$id]);
        $lastAnswer[$id] = $now;
        if ($kind !== 'wait') {
            $replies[] = $now - $sentAt;
        }

        if ($status === 0 || $status >= 500) {
            $counts['Störungen']++; // Wie der Browser: noch einmal versuchen.
            send($client, $kind, $body);
            continue;
        }
        if ($status === 409 && $kind !== 'join') {
            $counts['überholte Züge']++; // Eine Bombe oder die KI war schneller.
            continue;
        }
        check("Status von $kind: " . ($view['error'] ?? curl_strerror($info['result'])), 200, $status);
        if ($status !== 200) {
            if ($kind === 'wait') {
                send($client, 'wait');
            }
            continue;
        }

        if ($kind === 'join') {
            $client['session'] = $view['session'];
            $client['seat'] ??= $view['you'];
            unset($view['session']);
        }
        if ($kind === 'leave') {
            continue;
        }
        check('Immer derselbe Platz', $client['seat'], $view['you']);
        check('Eigener Platz besetzt', 'here', $view['seats'][$view['you']]['state']);
        check('Keine fremden Karten', [], leaked_cards($view));
        check('Keine Session', false, str_contains(json_encode($view), 'session'));

        if ($view['version'] > $client['version']) {
            $firstAt = $changes[$client['table']][$view['version']] ??= $now;
            if ($kind === 'wait' && $client['version'] === $view['version'] - 1) {
                $delays[] = $now - $firstAt;
            }
            $client['version'] = $view['version'];
            $isAsked = ($view['game']['pending'][$view['you']] ?? '') !== '';
            if (!$view['game'] && $view['host'] === $view['you'] && !$client['started']
                && !array_any($view['seats'], fn($seat) => $seat['state'] !== 'here')) {
                $client['started'] = true;
                send($client, 'start');
            } elseif ($isAsked && $step = agent_action(game_from_view($view), $view['you'])) {
                if ($step[0] !== 'take') {
                    $counts['Züge']++;
                    send($client, $step[0], ['value' => $step[1], 'move' => $view['game']['move']]);
                }
            }
        }
        if ($kind === 'wait' || $kind === 'join') {
            send($client, 'wait');
        }
    }
    unset($client);

    foreach ($clients as $id => &$client) {
        if ($client['backAt'] && $client['backAt'] <= $now) {
            $client['backAt'] = 0.0;
            $lastAnswer[$id] = $now;
            $counts['Rückkehrer']++;
            // Nach dem Gehen neu setzen, auch ohne Session (anderes Gerät); sonst einfach weiter fragen.
            if ($client['left']) {
                send([...$client, 'session' => random_int(0, 1) ? $client['session'] : ''], 'join',
                    ['name' => $client['name']]);
            } else {
                $client['version'] = 0;
                send($client, 'wait');
            }
        } elseif (!$client['backAt'] && $now - $start > 5 && random_int(1, 2500) === 1) {
            disconnect($id);
            $client['left'] = random_int(0, 1) === 1;
            $client['backAt'] = $now + ($client['left'] ? random_int(1, 10) : random_int(1, 30));
            if ($client['left']) {
                send($client, 'leave');
            }
            $counts[$client['left'] ? 'Abgänge' : 'Ausfälle']++;
        }
    }
    unset($client);
}

check('Jeder Tisch kam voran', true, count($changes) === (int)$tables
    && min(array_map(fn($versions) => max(array_keys($versions)), $changes)) > $seconds / 4);
sort($delays);
sort($replies);
finish(implode(', ', array_map(fn($name, $count) => "$count $name", array_keys($counts), $counts))
    . sprintf('; Antwort auf einen Zug: Median %.0f ms, 95 %% unter %.0f ms; Abstand, bis alle eine Änderung sehen: 95 %% '
        . 'unter %.0f ms; längste Stille %.1f s', $replies[intdiv(count($replies), 2)] * 1000,
        $replies[(int)(count($replies) * 0.95)] * 1000, $delays[(int)(count($delays) * 0.95)] * 1000, $longest));
