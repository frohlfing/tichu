<?php

/**
 * Spielt Runden mit der KI aus agent.php und schreibt jede Entscheidung als JSON-Zeile, zum Vergleich mit lib/engine.py.
 * Wird von test_engine.py aufgerufen: php test_engine.php <Sekunden> <Startzahl> <Netz>
 */

require_once __DIR__ . '/../../public/api/lib/agent.php';

$numbers = array_flip(array_keys(CARD_RANKS));
$code = fn(array $cards) => array_map(fn($card) => $numbers[$card], $cards);
mt_srand((int)$argv[2]);
select_net($argv[3]);
$end = microtime(true) + (float)$argv[1];
while (microtime(true) < $end) {
    $deck = array_keys(CARD_RANKS);
    shuffle($deck);
    $before = [5 * mt_rand(-60, 199), 5 * mt_rand(-60, 199)]; // Stand der Partie
    $game = start_round(['score' => [$before]], $deck);
    $steps = [];
    while (count($game['score']) === 1) {
        $pending = pending_actions($game);
        // Zuerst alle, die nur eine Bombe werfen könnten.
        foreach ([...array_diff([0, 1, 2, 3], array_keys($pending)), ...array_keys($pending)] as $player) {
            // Was das Netz täte; gespielt wird nach den Regeln
            $choice = net_action($game, $player);
            if ($choice && $choice[0] !== 'take') {
                [$action, $value] = $choice;
                $steps[] = [$player, 'net', $action, is_array($value) ? $code($value) : $value];
            } elseif (!$choice && playable_for($game, $player) && !is_round_decided($game)) {
                $steps[] = [$player, 'net', 'play', []];
            }
            $step = agent_action($game, $player);
            if (!$step) {
                continue;
            }
            [$action, $value] = $step;
            // Hin und wieder ein zufälliger Zug, damit auch ungewöhnliche Spielsituationen vorkommen.
            $played = $value;
            if ($action === 'play' && ($pending[$player] ?? '') === 'play' && mt_rand(0, 9) === 0) {
                $options = playable_for($game, $player);
                $played = $options[mt_rand(0, count($options) - 1)]['cards'];
            }
            $extra = null;
            if ($action === 'schupf') {
                [$right, $partner] = $value;
                $extra = [$code(schupf_candidates($game, $player, 1, [$partner])),
                    $code(schupf_candidates($game, $player, 3, [$partner, $right]))];
            } elseif ($action === 'wish') {
                $extra = wish_candidates($game, $player);
            } elseif ($action === 'dragon') {
                $extra = dragon_candidates($game, $player);
            } elseif ($action === 'play') {
                $playable = playable_for($game, $player);
                $extra = [count($playable), $code($played)];
                if (($pending[$player] ?? '') === 'play') {
                    $extra[] = net_features($game, $player, find_combination($playable, $played));
                }
            }
            $steps[] = [$player, $action, is_array($value) ? $code($value) : $value, $extra];
            $game = apply_action($game, $player, $action, $played);
            break;
        }
    }
    echo json_encode([$code($deck), $steps, $game['score'][1], $before]), "\n";
}
