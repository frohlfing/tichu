<?php

/**
 * Prüft die KI (public/api/lib/agent.php) auf drei Arten:
 *   - Beispiele zu Bomben außer der Reihe und Ansagen,
 *   - aufgezeichnete Entscheidungen (tests/agentreference.json), bei Ansagen nur die Schätzwerte,
 *   - Runden gegen einen Gegner, der zufällig spielt: Die KI muss klar gewinnen.
 *
 * Aufruf: php tests/agenttest.php [Runden]   Ausgabe: Fehler, am Ende die Zahlen; Rückgabewert 1 bei Fehlern.
 */

require_once __DIR__ . '/../public/api/lib/agent.php';
require_once __DIR__ . '/check.php';

/**
 * Zufälliger Gegner: spielt irgendetwas Erlaubtes, sagt nichts an und wirft keine Bombe außer der Reihe.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return array{string, mixed}|null Aktion und Wert wie bei agent_action()
 */
function random_action(array $game, int $player): ?array
{
    $hand = $game['hands'][$player];
    return match (pending_actions($game)[$player] ?? null) {
        'grand' => ['grand', false],
        'schupf' => ['schupf', array_map(fn($key) => $hand[$key], array_rand($hand, 3))],
        'play' => ['play', pick(playable_for($game, $player))['cards']],
        'wish' => ['wish', random_int(2, 14)],
        'dragon' => ['dragon', ($player + 1) % 4],
        'take' => ['take', null],
        null => null,
    };
}

// Bomben außer der Reihe
$bomb = 'S7 B7 G7 R7';
$long = 'S2 B3 S4 B6 S8 B9 SZ';
$case = fn(string $hand, string $trick, int $owner, array $fields = []) => choose_bomb(
    situation(['S3 S9 GD BK R2 G2 GB', $hand, 'S5 S6 G8 R9 GK RB RD', $long], 0,
        ['trick' => [play($owner, $trick)], ...$fields]), 1);
check('Keine Bombe ohne Grund', [], $case("$bomb S2 B4 G6", 'SA', 0));
check('Bombe bei 40 Punkten', 4, count($case("$bomb S2 B4 G6", 'SK BK SZ BZ GK', 0)));
check('Keine Bombe auf den Partner', [], $case("$bomb S2 B4 G6", 'SK BK SZ BZ GK', 3));
check('Bombe zum Fertigwerden', 4, count($case("$bomb S2", 'SA', 0)));
check('Keine Bombe, wenn der Partner Tichu hat', [], $case("$bomb S2", 'SA', 0, ['announcements' => [0, 0, 0, 1]]));
check('Bombe gegen einen Gegner mit wenigen Karten', 4, count(choose_bomb(
    situation(['S3 S9', "$bomb S2 B4 G6", 'S5 S6', $long], 2, ['trick' => [play(0, 'SA')]]), 1)));
check('Der Reihe nach: Bombe schlägt höhere Bombe nicht', [], choose_play(
    situation(['S3 S9', "$bomb S2", 'S5 S6', $long], 1, ['trick' => [play(0, 'SA BA GA RA')]]), 1));

// Ansagen
$strong = 'Dr Ph SA BA SK BK SD BD S9 B9 G9 S8 B8 G8';
$weak = 'Hu S2 B3 S4 B5 S6 B7 S9 BZ SB BD S3 G7 GD';
$others = ['S2 S5', 'B2 B6', 'G2 G4'];
check('Tichu mit starker Hand', ['tichu', null], agent_action(situation([$strong, ...$others], 0), 0));
check('Kein Tichu mit schwacher Hand', 'play', agent_action(situation([$weak, ...$others], 0), 0)[0]);
check('Kein Tichu nach einer fremden Ansage', 'play',
    agent_action(situation([$strong, ...$others], 0, ['announcements' => [0, 1, 0, 0]]), 0)[0]);

// Aufgezeichnete Entscheidungen
$kinds = [];
foreach (json_decode(file_get_contents(__DIR__ . '/agentreference.json'), true) as $number => $entry) {
    ['kind' => $kind, 'player' => $player, 'game' => $game, 'results' => $results] = $entry;
    $kinds[$kind] = ($kinds[$kind] ?? 0) + 1;
    $name = "Entscheidung $number: $kind";
    if (isset($entry['check'])) {
        $combinations = add_chances($game, $player, build_combinations($game['hands'][$player]));
        $lo = $hi = 0;
        foreach ($combinations as $i => $combination) {
            $lo += ($i + 1) * $combination['lo'];
            $hi += ($i + 1) * $combination['hi'];
        }
        $partition = array_map(fn($combination) => [...$combination, 'playable' => false],
            build_partitions($combinations)[0]);
        foreach (['lo' => $lo, 'hi' => $hi, 'Güte' => partition_quality($partition)] as $value => $actual) {
            $expected = array_shift($entry['check']);
            check("$name, $value", true, abs($expected - $actual) < 1e-6 ?: [$expected, $actual]);
        }
    }
    if ($kind === 'schupf') {
        [$first, $last] = $results;
        foreach ([[2, []], [1, [1]], [3, [1, 0]]] as [$offset, $slots]) {
            foreach (array_unique($results, SORT_REGULAR) as $cards) {
                $candidates = schupf_candidates($game, $player, $offset, array_map(fn($slot) => $cards[$slot], $slots));
                $isFirst = $cards === $first || $offset === 2;
                check("$name an $offset", $cards[$offset - 1], $isFirst ? $candidates[0] : array_last($candidates));
            }
        }
    } elseif ($kind === 'play') {
        $cards = choose_play($game, $player);
        sort($cards);
        check($name, true, in_array(implode(' ', $cards), $results, true) ?: [$cards, $results]);
    } elseif ($kind !== 'announce') {
        $candidates = $kind === 'wish' ? wish_candidates($game, $player) : dragon_candidates($game, $player);
        sort($results);
        sort($candidates);
        check($name, $results, [$candidates[0], array_last($candidates)]);
    }
}

// Runden gegen den Zufall, abwechselnd auf den Plätzen 0 und 2 bzw. 1 und 3
$rounds = (int)($argv[1] ?? 40);
$difference = 0;
$slowest = 0;
for ($i = 0; $i < $rounds; $i++) {
    $game = new_game();
    while (!$game['score']) {
        foreach ([...array_keys(array_diff_key([1, 1, 1, 1], pending_actions($game))),
                     ...array_keys(pending_actions($game))] as $player) {
            $start = hrtime(true);
            $step = $player % 2 === $i % 2 ? agent_action($game, $player) : random_action($game, $player);
            $slowest = max($slowest, hrtime(true) - $start);
            if ($step) {
                $game = apply_action($game, $player, ...$step);
                break;
            }
        }
    }
    $difference += ($i % 2 ? -1 : 1) * ($game['score'][0][0] - $game['score'][0][1]);
}
check('KI schlägt den Zufall', true, !$rounds || $difference / $rounds > 50);

finish(implode(', ', array_map(fn($kind, $n) => "$n $kind", array_keys($kinds), $kinds)) . sprintf(
    " aufgezeichnet; %d Runden gegen den Zufall, je Runde %+.0f Punkte; längste Entscheidung %.0f ms",
    $rounds, $rounds ? $difference / $rounds : 0, $slowest / 1e6));
