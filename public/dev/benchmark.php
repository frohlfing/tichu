<?php

/**
 * Misst, wie lange die KI am Tisch in PHP rechnet: Vier KIs spielen Runden gegeneinander, ohne Animationen und Pausen.
 * Nur zur manuellen Prüfung nach dem Deploy, danach wieder löschen.
 *
 * Aufruf im Browser: /dev/benchmark.php?seconds=10    (höchstens 30 Sekunden)
 *                     /dev/benchmark.php?seconds=30&net=tichu-316k-v3
 * Aufruf im Terminal: php public/dev/benchmark.php 10 [tichu-316k-v3]
 */

// JIT einschalten, falls der Server das zur Laufzeit erlaubt; vor dem Laden der KI, sonst bleibt sie langsam
$jitBefore = ini_get('opcache.jit');
$renewed = 0;
if (@ini_set('opcache.jit', 'tracing') !== false) {
    // Was der OPcache ohne JIT übersetzt hat, bliebe langsam
    foreach (glob(__DIR__ . '/../api/lib/*.php') as $file) {
        if (function_exists('opcache_invalidate')) {
            $renewed += (int)@opcache_invalidate($file, true);
        }
    }
}

require_once __DIR__ . '/../api/lib/game.php';
require_once __DIR__ . '/../api/lib/agent.php';
require_once __DIR__ . '/../api/lib/net.php';

/**
 * Längste Messung, damit niemand den Server lange beschäftigt.
 * @var int Sekunden
 */
const MAX_SECONDS = 30;

/**
 * Spielt eine Runde und misst die Rechenzeit.
 * @return array{float[], float, string} Rechenzeit je Platz und längste einzelne Entscheidung, beides in Sekunden, und was da entschieden wurde
 */
function timed_round(): array
{
    $times = [0.0, 0.0, 0.0, 0.0];
    $longest = 0.0;
    $what = '';
    $game = start_round(new_game());
    while ($game['phase'] !== 'roundover' && $game['phase'] !== 'gameover') {
        // Dieselbe Reihenfolge wie next_step() in tables.php: Wer nicht gefragt ist, könnte eine Bombe werfen
        $pending = array_keys(pending_actions($game));
        foreach ([...array_diff([0, 1, 2, 3], $pending), ...$pending] as $player) {
            $start = hrtime(true);
            $step = agent_action($game, $player, true);
            $time = (hrtime(true) - $start) / 1e9;
            $times[$player] += $time;
            if ($time > $longest) {
                $longest = $time;
                $what = (pending_actions($game)[$player] ?? 'Bombe') . ' mit ' . count($game['hands'][$player]) . ' Karten';
            }
            if ($step) {
                $game = apply_action($game, $player, ...$step);
                break;
            }
        }
    }
    return [$times, $longest, $what];
}

$seconds = min(MAX_SECONDS, max(1, (int)($argv[1] ?? $_GET['seconds'] ?? 10)));
set_time_limit(300); // mit Xdebug dauert schon eine Runde sehr lange

$start = hrtime(true);
$net = $argv[2] ?? $_GET['net'] ?? DEFAULT_NET;
select_net(in_array($net, net_names(), true) ? $net : DEFAULT_NET);
$hasNet = (bool)load_net();
$loading = (hrtime(true) - $start) / 1e9;

if (!isset(TRIALS[select_net()])) {
    timed_round(); // zum Warmwerden, zählt nicht
}
$rounds = $longest = 0;
$seats = [];
$what = '';
$end = hrtime(true) + $seconds * 1e9;
while (hrtime(true) < $end) {
    [$times, $slowest, $kind] = timed_round();
    $seats = [...$seats, ...$times];
    if ($slowest > $longest) {
        [$longest, $what] = [$slowest, $kind];
    }
    $rounds++;
}

$ms = fn(float $time) => number_format($time * 1000, 1, ',', '.') . ' ms';
$opcache = function_exists('opcache_get_status') ? opcache_get_status(false) : false;
if (PHP_SAPI !== 'cli') {
    header('Content-Type: text/plain; charset=utf-8');
    header('Cache-Control: no-store');
}
echo 'PHP ', PHP_VERSION, ' (', PHP_SAPI, '), OPcache ', $opcache ? 'an' : 'aus',
    ', JIT ', !empty($opcache['jit']['on']) ? 'an' : 'aus',
    ', Xdebug ', function_exists('xdebug_info') && xdebug_info('mode') ? 'an (bremst stark)' : 'aus', "\n",
    'JIT laut Server: ', var_export($jitBefore, true), ', Speicher ', var_export(ini_get('opcache.jit_buffer_size'), true),
    ', Einschalten zur Laufzeit ', !empty($opcache['jit']['on']) ? 'klappt' : 'klappt nicht', "\n",
    "Neu übersetzte Dateien: $renewed, JIT-Speicher belegt: ",
    isset($opcache['jit']) ? round(($opcache['jit']['buffer_size'] - $opcache['jit']['buffer_free']) / 1024) : 0, " KB\n",
    'KI: ', $hasNet ? select_net() : 'Regeln, es gibt kein Netz', "\n",
    "$rounds Runden gemessen\n\n",
    "Rechenzeit einer KI pro Runde\n",
    '  Minimum:      ', $ms(min($seats)), "\n",
    '  Durchschnitt: ', $ms(array_sum($seats) / count($seats)), "\n",
    '  Maximum:      ', $ms(max($seats)), "\n",
    'Längste einzelne Entscheidung: ', $ms($longest), " ($what)\n",
    'Netz laden: ', $ms($loading), "\n";
