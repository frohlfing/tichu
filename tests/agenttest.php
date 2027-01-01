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

// Notizzettel des Netzes: Offen ist der Wunsch nach einer Acht, die nur Spieler 3 hat
$game = situation(['G6 S3 BK', 'S4 B4 R2', 'S9 S5 B5 GD', 'R8 S2 B3'], 0, ['wish' => 8]);
foreach ([[0, 'G6'], [1, ''], [2, 'S9'], [3, ''], [0, ''], [1, ''], [2, null], [2, 'S5 B5'], [3, ''], [0, ''], [1, '']] as [$player, $play]) {
    $game = $play === null ? apply_action($game, $player, 'take') : apply_action($game, $player, 'play', cards($play));
}
check('Notizen: worauf gepasst wurde', [['single0' => 9, 'pair0' => 5], ['single1' => 6, 'pair1' => 5], [], ['single1' => 9, 'pair1' => 5]],
    $game['lowest']);
check('Notizen: wer keine Acht hat', [8, 8, 8, 0], $game['without']); // Spieler 3 musste auf die Neun nicht bedienen
$notes = array_keys(note_features($game, 2));
sort($notes);
check('Notizen als Merkmale', [494, 516, 551, 574, 607, 633, 658, 678], $notes);
check('Höchste mögliche Farbbombe', [13, 0], [highest_flush(cards('S2 S3 S4 S5 S6 G9 GZ GB GD GK')), highest_flush(cards('S2 S3 S4 S5 G6 Dr'))]);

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
if (load_net()) {
    $partner = ['announcements' => [0, 0, 1, 0]];
    check('Netz: Tichu mit starker Hand', 'tichu', net_play(situation([$strong, ...$others], 0), 0)[0]);
    check('Netz: kein Tichu nach einer Ansage des Partners', 'play',
        net_play(situation([$strong, ...$others], 0, $partner), 0)[0]);
    $eight = 'Dr Ph SA BA GA RA SK BK';
    check('Netz: großes Tichu mit starker Hand', true, net_grand(situation([$eight, ...$others], 0, ['phase' => 'schupf']), 0));
    check('Netz: kein großes Tichu nach einer Ansage des Partners', false,
        net_grand(situation([$eight, ...$others], 0, ['phase' => 'schupf'] + $partner), 0));
}

// Probespieler
select_net('tichu-316k-v3');
$game = start_round(new_game());
while ($game['phase'] === 'schupf') {
    $player = array_key_first(pending_actions($game));
    $game = apply_action($game, $player, ...net_action($game, $player));
}
for ($step = 0; $step < 12 && $game['turn'] >= 0; $step++) {
    $player = $game['turn'];
    if (needs_trials($game, $player)) {
        $world = redeal($game, $player);
        check('Probespieler: eigene Karten bleiben', $game['hands'][$player], $world['hands'][$player]);
        check('Probespieler: Kartenzahlen bleiben', array_map(count(...), $game['hands']), array_map(count(...), $world['hands']));
        check('Probespieler: dieselben Karten im Spiel', sort_cards(array_merge(...$game['hands'])), sort_cards(array_merge(...$world['hands'])));
        foreach ($game['given'][$player] as $i => $card) {
            $taker = ($player + 1 + $i) % 4;
            check('Probespieler: kennt seine Schupfkarte', in_array($card, $game['hands'][$taker], true), in_array($card, $world['hands'][$taker], true));
        }
        check('Probespieler: ohne Zeit wie das Netz', [net_play($game, $player)[0], 0],
            [($play = montecarlo_play($game, $player, 30, 0.0))[0][0], $play[1]]);
        [$action, $trials] = montecarlo_play($game, $player, 8, 20.0);
        check('Probespieler: hält die Zahl der Probespiele ein', true, $trials > 0 && $trials <= 8);
        check('Probespieler: erlaubter Zug', '', (function () use ($game, $player, $action) {
            try {
                apply_action($game, $player, ...$action);
                return '';
            } catch (GameException $e) {
                return $e->getMessage();
            }
        })());
    }
    $game = apply_action($game, $player, ...net_action($game, $player));
}
select_net(DEFAULT_NET);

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
