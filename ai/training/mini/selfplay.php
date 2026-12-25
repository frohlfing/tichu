<?php

/**
 * Selbstspiel: schreibt je Entscheidung die Merkmale nach dem Zug und das Rundenergebnis (float32) in eine Datei.
 *
 * Aufruf: php ai/training/mini/selfplay.php <Sekunden> <Datei> <Anteil zufälliger Züge> [Netz]
 *         Mit Netz entscheidet es die Hälfte der Züge, die übrigen der heuristik-agent.
 */

require_once __DIR__ . '/net.php';

[, $seconds, $file, $random] = $argv;
$net = isset($argv[4]) ? load_net($argv[4]) : null;
$end = microtime(true) + (float)$seconds;
$out = fopen($file, 'wb');
$rounds = 0;
while (microtime(true) < $end) {
    $game = start_round(['score' => []]);
    $entries = [];
    while (!$game['score']) {
        foreach (asking_order($game) as $player) {
            $step = $net && random_int(0, 1) ? net_action($game, $player, $net) : agent_action($game, $player);
            if (!$step) {
                continue;
            }
            if ($step[0] === 'play' && $game['phase'] === 'play' && $game['turn'] === $player) {
                $options = play_options($game, $player);
                $option = mt_rand() / mt_getrandmax() < $random ? $options[array_rand($options)]
                    : array_find($options, fn($option) => $option[0] === $step[1]);
                $step[1] = $option[0];
                if (count($options) > 1) {
                    $entries[] = [$player, $option[1]];
                }
            }
            $game = apply_action($game, $player, ...$step);
            break;
        }
    }
    $result = ($game['score'][0][0] - $game['score'][0][1]) / 100;
    foreach ($entries as [$player, $values]) {
        fwrite($out, pack('g*', ...$values, ...[$player % 2 ? -$result : $result]));
    }
    $rounds++;
}
echo "$rounds\n";
