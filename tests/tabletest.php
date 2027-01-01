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
    array_map(unlink(...), glob(DATA_DIR . '/*/*.json*'));
    array_map(rmdir(...), glob(DATA_DIR . '/*'));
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

/**
 * Liest die Aufzeichnungen.
 * @param string $file rounds oder reports
 * @return array[] Einträge
 */
function records(string $file): array
{
    return array_map(fn($line) => json_decode($line, true), @file(RECORDS_DIR . "/$file.jsonl") ?: []);
}

/**
 * Spielt eine aufgezeichnete Runde nach.
 * @param array $entry Eintrag
 * @param int[][] $score Ergebnisse der Runden davor
 * @return array Der Spielstand danach
 */
function replay_record(array $entry, array $score): array
{
    $deck = array_merge(...array_map(fn($deal) => array_merge(...$deal), $entry['deals']));
    return array_reduce($entry['actions'], fn($game, $step) => apply_action($game, $step['player'], $step['action'],
        $step['value']), start_round(['score' => $score], $deck));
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

// Einstellungen
[, $anna] = sit('Optionen', 'Anna', $now);
$set = fn($session, $changes) => act('Optionen', $session, 'options', $changes, null, $now)[0]['options'];
check('Standard', DEFAULT_OPTIONS, read_table('Optionen')['options']);
foreach ([null, 5, ['foo' => true], ['forceWish' => 1], ['times' => 3], ['times' => ['think' => -1]],
    ['times' => ['think' => '1']], ['net' => true], ['net' => '../net'], ['net' => 'gibt-es-nicht'], ['times' => ['foo' => 1]], ['times' => ['take' => MAX_TIME + 1]]] as $bad) {
    check('Einstellung ' . json_encode($bad), 'GameException', strstr(refusal(fn() => $set($anna, $bad)), ':', true));
}
check('Zeit ändern', ['think' => 0.2] + DEFAULT_OPTIONS['times'], $set($anna, ['times' => ['think' => 0.2]])['times']);
check('Nur der Gastgeber', 'GameException: Das darf nur der Gastgeber.', (function () use ($set, $now) {
    [, $ben] = sit('Optionen', 'Ben', $now);
    $refusal = refusal(fn() => $set($ben, ['forceWish' => false]));
    act('Optionen', $ben, 'leave', null, null, $now);
    return $refusal;
})());
act('Optionen', $anna, 'start', null, null, $now);
$set($anna, ['openHands' => true]);
$view = table_view(read_table('Optionen'), 0);
check('Offene Handkarten', read_table('Optionen')['game']['hands'], $view['game']['hands']);
check('Ohne die Karten, die noch keiner gesehen hat', [8, 8, 8, 8], array_map(count(...), $view['game']['hands']));
[, $ben] = sit('Optionen', 'Ben', $now);
check('Auch der zweite Mensch sieht alle Karten', read_table('Optionen')['game']['hands'],
    table_view(read_table('Optionen'), 1)['game']['hands']);
$set($anna, ['openHands' => false]);
check('Wieder verdeckt', null, table_view(read_table('Optionen'), 0)['game']['hands']);

// Auswahl der KI
[, $carla] = sit('KI-Wahl', 'Carla', $now);
act('KI-Wahl', $carla, 'start', null, null, $now);
foreach (net_names() as $i => $name) {
    check("KI $name", $name, act('KI-Wahl', $carla, 'options', ['net' => $name], null, $now)[0]['options']['net']);
    run_step('KI-Wahl', $now + 60 * ($i + 1));
    check("$name entscheidet", [$name, true], [select_net(), (bool)load_net()]);
}
// Der Probespieler rechnet ohne Sperre; was er sich überlegt hat, gilt nur, wenn sich am Tisch nichts geändert hat
update_table('KI-Wahl', $now, function (array $table) {
    $game = start_round(new_game());
    while ($game['phase'] === 'schupf') {
        $player = array_key_first(pending_actions($game));
        $game = apply_action($game, $player, ...net_action($game, $player));
    }
    $table['options']['net'] = 'tichu-316k-v3';
    $table['seats'][0]['auto'] = true;
    return [...$table, 'game' => $game];
});
$table = read_table('KI-Wahl');
check('Probespieler ist gefragt', $table['game']['turn'], find_thinker($table));
check('Ein schnelles Netz rechnet nicht voraus', null, find_thinker(array_replace_recursive($table, ['options' => ['net' => DEFAULT_NET]])));
$human = array_replace_recursive($table, ['seats' => [0 => ['auto' => false, 'state' => 'here']], 'game' => ['turn' => 0]]);
check('Für einen Menschen rechnet niemand', null, find_thinker($human));
$before = count($table['game']['log']);
$table = run_step('KI-Wahl', $table['nextAt'] + 1);
check('Probespieler zieht', [$before + 1, true], [count($table['game']['log']), $table['nextAt'] > 0]);
check('Gespeichert', $table['game'], read_table('KI-Wahl')['game']);

check('Netz fehlt', DEFAULT_NET, with_defaults(['options' => ['net' => 'gibt-es-nicht']])['options']['net']);

// Einstellbare Hausregeln
$move = fn($session, $action, $value = null) => act('Optionen', $session, $action, $value,
    table_view(read_table('Optionen'), 0)['game']['move'], $now);
$prepare = fn($changes) => update_table('Optionen', $now, fn($table) => [...$table, 'game' => [...$table['game'], ...$changes]]);
$prepare(['announcements' => [0, 0, 2, 0]]);
$set($anna, ['blockTichu' => true]);
check('Großes Tichu blockiert', 'GameException: Dein Partner hat schon Tichu angesagt.',
    refusal(fn() => $move($anna, 'grand', true)));
check('Ohne Ansage geht es weiter', 14, count($move($anna, 'grand', false)[0]['game']['hands'][0]));
$prepare(['phase' => 'wish', 'turn' => 0, 'stock' => [[], [], [], []],
    'trick' => [['player' => 0, 'type' => 'single', 'rank' => 1, 'cards' => ['Ma']]]]);
check('Kleines Tichu blockiert', 'GameException: Dein Partner hat schon Tichu angesagt.',
    refusal(fn() => $move($anna, 'tichu')));
$set($anna, ['blockTichu' => false]);
check('Kleines Tichu erlaubt', 1, $move($anna, 'tichu')[0]['game']['announcements'][0]);
check('Wunsch erzwungen', 'GameException: Du musst dir etwas wünschen.', refusal(fn() => $move($anna, 'wish', 0)));
$set($anna, ['forceWish' => false]);
check('Wunsch freigestellt', 'play', $move($anna, 'wish', 0)[0]['game']['phase']);

// Automatik: Anna ist anwesend, trotzdem zieht die KI für sie, bis sie es ausschaltet.
$prepare(['phase' => 'play', 'turn' => 0, 'trick' => [], 'hands' => [['S9', 'S2'], ['S3', 'B2'], ['SK', 'G2'], ['S4', 'R2']]]);
check('Ohne Automatik wartet der Tisch', 0, count(run_step('Optionen', $now + 5)['game']['trick']));
$move($anna, 'auto', true);
[$table] = visit_table('Optionen', $anna, $now + 5);
check('Automatik zieht', ['here', 1], [$table['seats'][0]['state'], count(run_step('Optionen', $now + 10)['game']['trick'])]);
$prepare(['turn' => 0, 'trick' => []]);
$move($anna, 'auto', false);
check('Automatik aus', 0, count(run_step('Optionen', $now + 10)['game']['trick']));

// Fehlverhalten notieren: So lange ruht das Spiel.
[, $anna] = sit('Meldung', 'Anna', $now);
[, $ben] = sit('Meldung', 'Ben', $now);
$report = fn($session, $value, $at = 0) => act('Meldung', $session, 'report', $value, 1000, $now + $at)[0];
check('Erst ab der Partie', 'GameException: Die Partie hat noch nicht begonnen.', refusal(fn() => $report($anna, true)));
act('Meldung', $anna, 'start', null, null, $now);
check('Wer notiert', 0, table_view($report($anna, true), 1)['reporter']);
$game = read_table('Meldung')['game'];
foreach ([5, 10, 15] as $seconds) {
    visit_table('Meldung', $anna, $now + $seconds);
    visit_table('Meldung', $ben, $now + $seconds);
    run_step('Meldung', $now + $seconds);
}
check('Das Spiel ruht', $game, read_table('Meldung')['game']);
check('Auch für Menschen', 'GameException: Das Spiel ruht, bis die Meldung geschrieben ist.',
    refusal(fn() => act('Meldung', $ben, 'grand', false, 0, $now + 15)));
check('Nur einer zurzeit', 'GameException: Anna notiert gerade etwas.', refusal(fn() => $report($ben, true, 15)));
foreach ([null, 5, 'x', [], ['text' => ' '], ['text' => ['x']], ['text' => 'x', 'about' => 4],
    ['text' => str_repeat('x', MAX_REPORT_LENGTH + 1)]] as $bad) {
    check('Meldung ' . substr(json_encode($bad), 0, 40), 'GameException', strstr(refusal(fn() => $report($anna, $bad, 15)), ':', true));
}
check('Danach geht es weiter', null, $report($anna, ['about' => 2, 'text' => ' Erst die Dame, dann das Ass. '], 15)['reporter']);
$entry = records('reports')[0];
check('Gespeichert', ['Erst die Dame, dann das Ass.', 0, 2, 'Anna', true], [$entry['text'], $entry['from'], $entry['about'],
    $entry['seats'][0]['name'], $entry['net'] !== '']);
check('Situation nachgespielt', $game, replay_record($entry, []));
check('Ohne Session', false, str_contains(json_encode($entry), $anna));
check('Die KI spielt wieder', true, run_step('Meldung', $now + 18)['game'] !== $game);
$report($ben, true, 18);
visit_table('Meldung', $anna, $now + 30);
check('Noch wartet das Spiel', 1, read_table('Meldung')['reporter']);
visit_table('Meldung', $anna, $now + 40);
check('Wer verschwindet, hält niemanden auf', null, read_table('Meldung')['reporter']);
check('Verspätet kommt die Meldung trotzdem an', 2, (function () use ($report, $ben) {
    $report($ben, ['text' => 'Zu spät'], 41);
    return count(records('reports'));
})());
$report($anna, true, 42);
check('Abgebrochen', [null, 2], [$report($anna, false, 42)['reporter'], count(records('reports'))]);

// Tilo: Wertung der Partien
$near = fn(float $expected, float $actual) => abs($expected - $actual) < 0.05;
check('Tilo der KI', [50, 57, 60], array_map(fn($net) => rating_view('', $net, [])['tilo'], array_keys(NET_WINS)));
check('Neuer Spieler', ['tilo' => 40, 'level' => 'Durchschnittsspieler', 'provisional' => true], rating_view('Neu', DEFAULT_NET, []));
check('Jede KI am Tisch ist gemessen', [], array_diff(net_names(), array_keys(NET_WINS)));
check('Stufen', ['Zufall', 'Neuling', 'Anfänger', 'Hobbyspieler', 'Durchschnittsspieler', 'Großmeister', 'Großmeister'],
    array_map(tilo_level(...), [4.4, 4.6, 10, 39.4, 39.6, 80, 99]));
$human = fn(float $tilo, int $games = 0) => ['name' => 'X', 'strength' => log($tilo / (100 - $tilo)), 'games' => $games, 'wins' => 0, 'fixed' => false];
$agent = ['strength' => 0.0, 'games' => 0, 'wins' => 0, 'fixed' => true];
$rated = rate_game([$human(50), $agent, $agent, $agent], 0);
check('Sieg unter Gleichen', [true, 1, 1], [$near(0.5 * 0.1439, $rated[0]['strength']), $rated[0]['games'], $rated[0]['wins']]);
check('Die KI bleibt gleich', [$agent, $agent, $agent], array_slice($rated, 1));
$rated = rate_game([$human(40), $human(60), $human(40), $human(60)], 1);
check('Erwarteter Sieg ändert wenig', [true, true], [$near(log(1.5) + 0.1439 * (1 - 1 / (1 + exp(-2 * log(1.5)))), $rated[1]['strength']),
    abs($rated[0]['strength'] + log(1.5)) < 0.1439 / 2]);
check('Was einer gewinnt, verliert der andere', true, abs(array_sum(array_column($rated, 'strength'))) < 1e-9);
check('Mit Erfahrung kleinere Schritte', true, rating_step(500) < rating_step(50) && rating_step(50) < rating_step(0));
// Viele Partien gegen die KI: Wer wirklich 70 Tilo stark ist, landet dort.
mt_srand(1);
$player = $human(40);
$tilos = [];
for ($i = 1; $i <= 6000; $i++) {
    $chance = 1 / (1 + exp(-log(7 / 3) / 2));
    $player = rate_game([$player, $agent, $agent, $agent], mt_rand() / mt_getrandmax() < $chance ? 0 : 1)[0];
    if ($i > 2000) {
        $tilos[] = strength_to_tilo($player['strength']);
    }
}
check('Die Zahl findet die wahre Stärke', true, abs(array_sum($tilos) / count($tilos) - 70) < 3);

/**
 * Beendet eine Partie mit den angegebenen Entscheidungen.
 * @param array[] $deciders Je Platz, wer wie oft entschieden hat
 * @param bool $isOpen Ob die Karten offen lagen
 * @return array Ergebnis der Wertung
 */
$rate = fn(array $deciders, bool $isOpen = false) => finish_rating(['name' => 'Wertung', 'seats' => [['name' => 'Emil'], ['name' => '7'], null, null],
    'game' => ['score' => [[1000, 200]]], 'rating' => ['deciders' => $deciders, 'isOpen' => $isOpen, 'result' => null]], $now);
$net = ['#tichu-316k-v1' => 40];
$result = $rate([['emil' => 30, '#tichu-316k-v1' => 10], ['7' => 40], $net, $net]);
check('Gewertet', ['', 'Emil', true, '7', true, null, null], [$result['reason'], $result['changes'][0]['name'],
    $result['changes'][0]['after'] > 40.001, $result['changes'][1]['name'], $result['changes'][1]['after'] < 39.999, ...array_slice($result['changes'], 2)]);
check('Gespeichert', [1, 1, 0], [read_ratings()['emil']['games'], read_ratings()['emil']['wins'], read_ratings()['7']['wins']]);
check('Aufgezeichnet', ['emil', '7', '#tichu-316k-v1', '#tichu-316k-v1'], records('games')[0]['players']);
check('Überwiegend Automatik', [null, true], (function () use ($rate, $net) {
    $changes = $rate([['emil' => 10, '#tichu-316k-v1' => 30], ['7' => 40], $net, $net])['changes'];
    return [$changes[0], $changes[1] !== null];
})());
check('Nur KI', 'Kein Mensch hat überwiegend selbst gespielt.', $rate([$net, $net, $net, $net])['reason']);
check('Offene Karten', 'Die Handkarten lagen offen.', $rate([['emil' => 40], ['7' => 40], $net, $net], true)['reason']);
check('Unbekannte KI', 'Die Stärke dieser KI ist nicht gemessen.', $rate([['emil' => 40], ['#neu' => 40], $net, $net])['reason']);
check('Ungewertetes ändert nichts', [1, 2], [read_ratings()['emil']['games'], read_ratings()['7']['games']]);
[, $fred] = sit('Spicken', 'Fred', $now);
act('Spicken', $fred, 'start', null, null, $now);
act('Spicken', $fred, 'options', ['openHands' => true], null, $now);
check('Kurz offen gelegt', true, act('Spicken', $fred, 'options', ['openHands' => false], null, $now)[0]['rating']['isOpen']);
check('Neue Partie, neues Spiel', false, (function () use ($fred, $now) {
    update_table('Spicken', $now, fn($table) => [...$table, 'game' => ['phase' => 'gameover'] + $table['game']]);
    return act('Spicken', $fred, 'start', null, null, $now)[0]['rating']['isOpen'];
})());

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
    $game = read_table("Partie $number")['game'];
    check('Partie zu Ende', 'gameover', $game['phase']);
    $rated = read_table("Partie $number")['rating']['result'];
    $entries = array_filter(records('games'), fn($entry) => $entry['table'] === "Partie $number");
    check('Partie gewertet oder begründet', [$rated['reason'] === '' ? 1 : 0, $rated['reason'] === ''],
        [count($entries), (bool)array_filter($rated['changes'])]);
    $rounds = array_values(array_filter(records('rounds'), fn($entry) => $entry['table'] === "Partie $number"));
    check('Jede Runde gespeichert', count($game['score']) - 1, count($rounds));
    foreach ($rounds as $i => $entry) {
        check('Runde nachgespielt', array_slice($game['score'], 0, $i + 2),
            replay_record($entry, array_slice($game['score'], 0, $i + 1))['score']);
    }
}

finish(implode(', ', array_map(fn($name, $count) => "$count $name", array_keys($counts), $counts)));
