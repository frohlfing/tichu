<?php

/**
 * Misst ein Netz gegen den heuristik-agent oder ein anderes Netz. Jede Kartenverteilung wird mit vertauschten Teams zweimal
 * gespielt.
 *
 * Aufruf: php ai/training/mini/arena.php <Sekunden> <Netz> [anderes Netz]
 *         Ausgabe: Zahl der Verteilungen, Summe und Quadratsumme der Punkte je Runde (JSON)
 */

require_once __DIR__ . '/net.php';

$end = microtime(true) + (float)$argv[1];
$nets = [load_net($argv[2]), isset($argv[3]) ? load_net($argv[3]) : null];
$count = $sum = $squares = 0;
while (microtime(true) < $end) {
    $deck = array_keys(CARD_RANKS);
    shuffle($deck);
    $points = 0;
    foreach ([0, 1] as $team) {
        $game = start_round(['score' => []], $deck);
        while (!$game['score']) {
            foreach (asking_order($game) as $player) {
                $net = $nets[$player % 2 === $team ? 0 : 1];
                $step = $net ? net_action($game, $player, $net) : agent_action($game, $player);
                if ($step) {
                    $game = apply_action($game, $player, ...$step);
                    break;
                }
            }
        }
        $points += ($game['score'][0][$team] - $game['score'][0][1 - $team]) / 2;
    }
    $count++;
    $sum += $points;
    $squares += $points ** 2;
}
echo json_encode([$count, $sum, $squares]), "\n";
