<?php

/**
 * Prüft die Tische (public/api/lib/tables.php) im Zeitraffer: Platz nehmen, Gastgeber, KI-Ersatz, Rückkehr und ganze
 * Partien mit vier Spielern, die zufällig wegbleiben, gehen und zurückkommen. Die Tische liegen in einem eigenen
 * Ordner unter dem temporären Verzeichnis.
 *
 * Aufruf: php tests/tabletest.php [Partien]   Ausgabe: Fehler, am Ende die Zahlen; Rückgabewert 1 bei Fehlern.
 */

define('DATA_DIR', sys_get_temp_dir() . '/tichu-tabletest-' . getmypid());
mkdir(DATA_DIR);
register_shutdown_function(function () {
    array_map(unlink(...), glob(DATA_DIR . '/tables/*.json'));
    @rmdir(DATA_DIR . '/tables');
    rmdir(DATA_DIR);
});

require_once __DIR__ . '/../public/api/lib/tables.php';
require_once __DIR__ . '/check.php';

/**
 * Klasse und Meldung der Ausnahme, mit der ein Aufruf abgelehnt wird.
 * @param callable(): mixed $call Aufruf
 * @return string z. B. "GameException: Der Tisch ist voll.", '' ohne Ausnahme
 */
function refusal(callable $call): string
{
    try {
        $call();
        return '';
    } catch (GameException|UnknownSessionException $e) {
        return $e::class . ': ' . $e->getMessage();
    }
}

/**
 * Setzt einen Spieler an den Tisch.
 * @param string $table Name des Tischs
 * @param string $name Name des Spielers
 * @param float $now Zeit
 * @param string $session Bisherige Session
 * @return array{int, string} Platz und Session
 */
function sit(string $table, string $name, float $now, string $session = ''): array
{
    [$data, $seat] = join_table($table, $name, $session, $now);
    return [$seat, $data['seats'][$seat]['session']];
}

/**
 * Zustände der vier Plätze.
 * @param array $table Tisch
 * @return string z. B. "here away free free"
 */
function states(array $table): string
{
    return implode(' ', array_map(fn($player) => $player['state'] ?? 'free', $table['seats']));
}

// Vor der Partie
$t = 1_000_000.0;
[$seat, $anna] = sit('Runde 1', 'Anna', $t);
[$seatBen, $ben] = sit('runde 1', 'Ben', $t + 1);
check('Plätze der Reihe nach, Groß-/Kleinschreibung egal', [0, 1], [$seat, $seatBen]);
check('Name vergeben', 'GameException', strstr(refusal(fn() => sit('Runde 1', 'anna', $t + 2)), ':', true));
check('Mit Session derselbe Platz', [0, $anna], sit('Runde 1', 'Anna', $t + 2, $anna));
foreach (['', ' ', '../x', 'a/b', 'a.b', str_repeat('x', 21), "a\n"] as $bad) {
    check('Ungültiger Name ' . json_encode($bad), 'GameException: Namen bestehen aus höchstens 20 Buchstaben und Ziffern.',
        refusal(fn() => sit($bad, 'Anna', $t)));
}
check('Nur der Gastgeber startet', 'GameException: Das darf nur der Gastgeber.',
    refusal(fn() => act('Runde 1', $ben, 'start', null, null, $t + 3)));
check('Leere Session gilt nicht', 'UnknownSessionException',
    strstr(refusal(fn() => act('Runde 1', '', 'start', null, null, $t + 3)), ':', true));
foreach ([null, [0], [0, 4], ['0', 1], ['a' => 0, 'b' => 1], 5] as $bad) {
    check('Tausch ' . json_encode($bad), 'GameException: Zum Tauschen gehören zwei Plätze.',
        refusal(fn() => act('Runde 1', $anna, 'swap', $bad, null, $t + 3)));
}
[$table] = act('Runde 1', $anna, 'swap', [1, 2], null, $t + 3);
check('Plätze getauscht', ['Anna', null, 'Ben', null], array_map(fn($p) => $p['name'] ?? null, $table['seats']));
[$table] = act('Runde 1', $ben, 'leave', null, null, $t + 4);
check('Vor der Partie wird der Platz frei', 'here free free free', states($table));

// Ersatz und Rückkehr
[, $ben] = sit('Runde 1', 'Ben', $t + 5);
[$table] = act('Runde 1', $anna, 'start', null, null, $t + 6);
check('Partie läuft', 'schupf', $table['game']['phase']);
visit_table('Runde 1', $anna, $t + 25);
$table = run_step('Runde 1', $t + 25);
check('Nach 20 s noch da', 'here here free free', states($table));
visit_table('Runde 1', $anna, $t + 27);
check('Danach übernimmt die KI', 'here away free free', states(read_table('Runde 1')));
[$table, $seat] = visit_table('Runde 1', $ben, $t + 500);
check('Rückkehr mit der Session', [1, 'away here free free'], [$seat, states($table)]);
visit_table('Runde 1', $anna, $t + 500);
[$table] = act('Runde 1', $ben, 'leave', null, null, $t + 501);
check('Gegangen: Platz reserviert', 'here left free free', states($table));
check('Wer gegangen ist, muss sich neu setzen', 'UnknownSessionException',
    strstr(refusal(fn() => visit_table('Runde 1', $ben, $t + 502)), ':', true));
check('Rückkehr nach dem Gehen mit der Session', [1, $ben], sit('Runde 1', 'Ben', $t + 503, $ben));
act('Runde 1', $ben, 'leave', null, null, $t + 504);
[$seat, $benPhone] = sit('Runde 1', 'ben', $t + 505);
check('Rückkehr über den Namen: neue Session', [1, false], [$seat, $benPhone === $ben]);
check('Alte Session gilt nicht mehr', 'UnknownSessionException',
    strstr(refusal(fn() => visit_table('Runde 1', $ben, $t + 505)), ':', true));
[$seatCem] = sit('Runde 1', 'Cem', $t + 505);
[$seatDana] = sit('Runde 1', 'Dana', $t + 505);
check('Einstieg in die laufende Partie auf freie Plätze', [2, 3], [$seatCem, $seatDana]);
check('Reservierte Plätze sind belegt', 'GameException: Der Tisch ist voll.',
    refusal(fn() => sit('Runde 1', 'Eva', $t + 900)));
sit('Runde 1', 'Anna', $t + 510, $anna);
check('Gastgeber bleibt, wer am längsten da ist', 0, find_host(read_table('Runde 1')));
check('Alter Tisch wird gelöscht', false, (function () use ($t) {
    touch(table_file('Runde 1'), (int)$t);
    delete_old_tables($t + TABLE_LIFETIME + 1);
    return is_file(table_file('Runde 1'));
})());

// Doppelt gesendetes Passen
$now = $t;
$sessions = [];
foreach (['A', 'B', 'C', 'D'] as $name) {
    [, $sessions[]] = sit('Doppelt', $name, $now);
}
$game = [...start_round(['score' => []]), 'phase' => 'play', 'turn' => 0, 'stock' => [[], [], [], []],
    'hands' => [['S9', 'S2'], ['S3', 'B2'], ['SK', 'G2'], ['S4', 'R2']]];
update_table('Doppelt', $now, fn($table) => [...$table, 'game' => $game]);
act('Doppelt', $sessions[0], 'play', ['S9'], 0, $now);
act('Doppelt', $sessions[1], 'play', [], 1, $now);
check('Doppeltes Passen', 'GameException: Das Spiel ist schon weiter.',
    refusal(fn() => act('Doppelt', $sessions[1], 'play', [], 1, $now)));
check('Doppelt gesendete Karte', 'GameException: Diese Karten passen gerade nicht.',
    refusal(fn() => act('Doppelt', $sessions[0], 'play', ['S9'], 0, $now)));

// Ganze Partien im Zeitraffer
$counts = ['Partien' => 0, 'Züge' => 0, 'Ausfälle' => 0, 'Abgänge' => 0, 'Rückkehrer' => 0, 'KI-Züge' => 0];
for ($number = 1; $number <= (int)($argv[1] ?? 2); $number++) {
    $clients = [];
    foreach (['Anna', 'Ben', 'Cem', 'Dana'] as $seat => $name) {
        [, $session] = sit("Partie $number", $name, $now);
        $clients[$seat] = ['name' => $name, 'session' => $session, 'backAt' => 0.0, 'left' => false, 'askedAt' => 0.0,
            'version' => 0];
    }
    act("Partie $number", $clients[0]['session'], 'start', null, null, $now);
    // Mit Vorsprung, damit die Partie nach wenigen Runden entschieden ist.
    update_table("Partie $number", $now, function (array $table) {
        $table['game']['score'] = [[600, 600]];
        return $table;
    });
    $version = 0;
    $lastChange = $now;
    $table = read_table("Partie $number");
    while (is_running($table)) {
        $now += 0.5;
        check('Version steigt', true, $table['version'] >= $version);
        if ($table['version'] > $version) {
            $version = $table['version'];
            $lastChange = $now;
        }
        if ($now - $lastChange > 60 && array_any($clients, fn($client) => $client['backAt'] <= $now - 60)) {
            check('Partie steht still', 'Fortschritt', json_encode([$table['game']['phase'], pending_actions($table['game']),
                states($table)]));
            break;
        }
        foreach ($clients as $seat => &$client) {
            if ($client['backAt'] > $now) {
                continue;
            }
            if ($client['backAt']) {
                // Zurück: nach dem Gehen über die Anmeldung, sonst einfach mit der nächsten Anfrage.
                if ($client['left']) {
                    [$back, $client['session']] = sit("Partie $number", $client['name'], $now,
                        random_int(0, 1) ? $client['session'] : '');
                } else {
                    [, $back] = visit_table("Partie $number", $client['session'], $now);
                }
                $table = read_table("Partie $number");
                check('Zurück auf demselben Platz', $seat, $back);
                $client = [...$client, 'backAt' => 0.0, 'left' => false, 'askedAt' => $now, 'version' => 0];
                $counts['Rückkehrer']++;
            }
            if (random_int(1, 400) === 1) {
                $client['backAt'] = $now + random_int(1, 90);
                $client['left'] = random_int(0, 1) === 1;
                if ($client['left']) {
                    [$table] = act("Partie $number", $client['session'], 'leave', null, null, $now);
                }
                $counts[$client['left'] ? 'Abgänge' : 'Ausfälle']++;
                continue;
            }
            if ($now - $client['askedAt'] >= WAIT_SECONDS) {
                [$table] = visit_table("Partie $number", $client['session'], $now);
                $client['askedAt'] = $now;
            }
            if (is_step_due($table, $now)) {
                $table = run_step("Partie $number", $now);
                $counts['KI-Züge']++;
            }
            if ($client['version'] === $table['version']) {
                continue; // Nichts Neues, auch der Browser wartet dann.
            }
            $client['version'] = $table['version'];
            check('Der Anwesende gilt als anwesend', 'here', $table['seats'][$seat]['state']);
            $view = table_view($table, $seat);
            check('Keine fremden Karten', [], leaked_cards($view));
            check('Keine Session in der Sicht', false, str_contains(json_encode($view), $client['session']));
            $step = is_running($table) && ($view['game']['pending'][$seat] || random_int(1, 10) === 1)
                ? agent_action(game_from_view($view), $seat) : null;
            if ($step && $step[0] !== 'take') {
                [$table] = act("Partie $number", $client['session'], $step[0], $step[1], $view['game']['move'], $now);
                $counts['Züge']++;
            }
        }
        unset($client);
    }
    $counts['Partien']++;
    check('Partie zu Ende', 'gameover', read_table("Partie $number")['game']['phase']);
}

finish(implode(', ', array_map(fn($name, $count) => "$count $name", array_keys($counts), $counts)));
