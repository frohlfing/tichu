<?php

/**
 * Prüft den Spielablauf (public/api/lib/game.php) auf drei Arten:
 *   - Beispiele zu den Sonderfällen der Regeln,
 *   - aufgezeichnete Runden nachgespielt (tests/gamereference.json): Jeder Zug muss erlaubt sein und das Ergebnis
 *     stimmen,
 *   - Partien der KI, bei denen nach jedem Zug der Spielstand in sich stimmen muss und zwischendurch unsinnige Aktionen
 *     kommen.
 *
 * Aufruf: php tests/gametest.php [Partien]   Ausgabe: Fehler, am Ende die Zahlen; Rückgabewert 1 bei Fehlern.
 */

require_once __DIR__ . '/../public/api/lib/agent.php';
require_once __DIR__ . '/check.php';

/**
 * Führt mehrere Aktionen aus.
 * @param array $game Spielstand
 * @param array{int, string, mixed}[] $steps Spieler, Aktion, Wert; bei play die Karten als Text
 * @return array Der neue Spielstand
 */
function run(array $game, array $steps): array
{
    foreach ($steps as [$player, $action, $value]) {
        $game = apply_action($game, $player, $action, $action === 'play' ? cards($value) : $value);
    }
    return $game;
}

/**
 * Ermittelt, ob die Aktion abgelehnt wird.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @param string $action Aktion
 * @param mixed $value Wert
 * @return bool true bei einer GameException
 */
function is_refused(array $game, int $player, string $action, mixed $value = null): bool
{
    try {
        apply_action($game, $player, $action, $value);
        return false;
    } catch (GameException) {
        return true;
    }
}

// Hund
$game = run(situation(['Hu S2', 'S3 S4', 'S5 S6', 'S7 S8'], 0), [[0, 'play', 'Hu']]);
check('Hund gibt an den Partner', [2, 'play', []], [$game['turn'], $game['phase'], $game['trick']]);
$game = run(situation(['Hu S2', 'S3 S4', '', 'S7 S8'], 0), [[0, 'play', 'Hu']]);
check('Hund bei fertigem Partner: dessen rechter Nachbar', 3, $game['turn']);

// Stich, Bombe, Drache
$start = situation(['Dr S2', 'S3 S4 B2', 'S5 B5 G5 R5 S6', 'S7 S8'], 0);
$game = run($start, [[0, 'play', 'Dr'], [1, 'play', ''], [2, 'play', ''], [3, 'play', '']]);
check('Drache wird verschenkt', [0 => 'dragon'], pending_actions($game));
check('Nicht an den Partner', true, is_refused($game, 0, 'dragon', 2));
$given = run($game, [[0, 'dragon', 3]]);
check('Punkte beim Beschenkten, Anspiel beim Schenker', [[0, 0, 0, 25], 0], [$given['points'], $given['turn']]);
$game = run($game, [[2, 'play', 'S5 B5 G5 R5']]);
check('Bombe rettet den Stich', [3, 'play'], [$game['turn'], $game['phase']]);
$game = run($game, [[3, 'play', ''], [0, 'play', ''], [1, 'play', '']]);
check('Einkassieren', [2 => 'take'], pending_actions($game));
check('Gebombter Drache wird nicht verschenkt', [0, 0, 45, 0], run($game, [[2, 'take', null]])['points']);
check('Keine Bombe beim Anspiel eines anderen', true, is_refused($start, 2, 'play', cards('S5 B5 G5 R5')));
check('Nicht am Zug', true, is_refused($start, 1, 'play', ['S3']));
$own = situation(['S5 B5 G5 R5 S6 S2', 'S3 S4', 'S7 S8', 'S9 SZ'], 0);
$own = run($own, [[0, 'play', 'S6'], [1, 'play', ''], [2, 'play', ''], [3, 'play', ''], [0, 'play', 'S5 B5 G5 R5']]);
check('Eigenen Stich bomben', 1, $own['turn']);

// Wunsch
$game = run(situation(['Ma S2', 'S8 S9', 'S3 B8', 'S4 S7'], 0), [[0, 'play', 'Ma']]);
check('Erst wünschen', [0 => 'wish'], pending_actions($game));
check('Kein Wunsch nach dem Drachen', true, is_refused($game, 0, 'wish', 15));
$free = run($game, [[0, 'wish', 0]]);
check('Verzicht auf den Wunsch', [0, 'play', 1], [$free['wish'], $free['phase'], $free['turn']]);
$game = run($game, [[0, 'wish', 8]]);
check('Wunsch: keine andere Karte', true, is_refused($game, 1, 'play', ['S9']));
check('Wunsch: nicht passen', true, is_refused($game, 1, 'play', []));
check('Wunsch erfüllt', 0, run($game, [[1, 'play', 'S8']])['wish']);

// Vorschlag
$suggest = fn(string $hand, ?array $top) => suggest_play(playable_combinations(build_combinations(cards($hand)), $top));
$six = ['type' => 'single', 'rank' => 6, 'cards' => ['S6']];
check('Vorschlag: niedrigste passende Karte', ['S8'], $suggest('S8 SK S2', $six));
check('Vorschlag beim Anspiel: längste Kombination', cards('B3 S3'), $suggest('S3 B3 SK', null));
check('Vorschlag zerreißt keine Bombe', ['SK'], $suggest('S8 B8 G8 R8 SK', $six));
check('Vorschlag Bombe, wenn sonst nichts geht', cards('R8 G8 B8 S8'), $suggest('S8 B8 G8 R8 S2', $six));
check('Kein Vorschlag', [], $suggest('S2 S3', $six));

// Ansage
$fourteen = 'Ma S2 S3 S4 S6 S7 B8 B9 BZ BB GD GK GA RA';
$game = situation([$fourteen, 'S8 S9', 'S5 B5', 'G5 R5'], 0);
check('Tichu vor der ersten Karte', 1, apply_action($game, 0, 'tichu')['announcements'][0]);
check('Tichu nach der ersten Karte', true, is_refused(run($game, [[0, 'play', 'S2']]), 0, 'tichu'));
check('Tichu, obwohl schon jemand fertig ist', true, is_refused(situation([$fourteen, '', 'S5 B5', 'G5 R5'], 0, ['finished' => [1]]), 0, 'tichu'));

// Wertung
$game = run(situation(['S5', 'SZ SK', '', 'Dr'], 0, ['points' => [0, 10, 15, 5], 'announcements' => [1, 0, 2, 0]]),
    [[0, 'play', 'S5']]);
check('Doppelsieg mit Ansagen: Punkte', [-100, 0, 400, 0], $game['points']);
check('Doppelsieg mit Ansagen: Ergebnis', [[[300, 0]], 'roundover'], [$game['score'], $game['phase']]);
$game = run(situation(['', '', 'Dr', 'SK S2'], 2, ['points' => [20, 10, 0, 30]]), [[2, 'play', 'Dr']]);
check('Letzter Stich mit Drache wird verschenkt', [2 => 'dragon'], pending_actions($game));
$bomber = [...$game, 'hands' => [[], [], [], cards('RK GK BK SK S2')]];
check('Keine Bombe nach der Entscheidung', true, is_refused($bomber, 3, 'play', cards('SK BK GK RK')));
$game = run($game, [[2, 'dragon', 1]]);
check('Der Letzte gibt Handkarten und Stiche ab', [60, 35, 0, 0], $game['points']);

// Partieende
$end = fn(array $score) => run(situation(['S5', 'SZ', '', 'S9'], 0, ['score' => $score]), [[0, 'play', 'S5']])['phase'];
check('Partie entschieden', 'gameover', $end([[800, 700]]));
check('Gleichstand', 'roundover', $end([[800, 1000]]));
check('Noch nicht entschieden', 'roundover', $end([[700, 900]]));

// Aufgezeichnete Runden
$reference = json_decode(file_get_contents(__DIR__ . '/gamereference.json'), true);
$bombs = $doubles = $dragons = 0;
foreach ($reference as $number => $round) {
    $game = start_round(['score' => []], cards($round['deck']));
    try {
        foreach ($round['actions'] as [$player, $action, $value]) {
            if ($action === 'take' && $game['turn'] < 0) {
                continue; // Den letzten Stich räumt play_cards() gleich mit ab.
            }
            $bombs += $action === 'play' && $game['turn'] !== $player;
            $dragons += $action === 'dragon';
            $game = apply_action($game, $player, $action, is_string($value) ? cards($value) : $value);
        }
        $doubles += is_double_victory($game);
        check("Runde $number", [$round['score']], $game['score']);
    } catch (GameException $e) {
        check("Runde $number: Spieler $player, $action " . json_encode($value), 'erlaubt', $e->getMessage());
    }
}

// Partien der KI
$games = (int)($argv[1] ?? 5);
$nonsense = [['play', ['S2', 'S2']], ['play', ['XX']], ['play', 'S2'], ['play', [['S2']]], ['play', null], ['wish', '8'],
    ['wish', 1], ['dragon', 7], ['dragon', null], ['schupf', ['Hu', 'Hu', 'Ma']], ['schupf', []], ['grand', 1], ['foo', 1]];
$steps = $rounds = 0;
for ($i = 0; $i < $games; $i++) {
    $game = new_game();
    while ($game['phase'] !== 'gameover') {
        if ($game['phase'] === 'roundover') {
            $game = start_round($game);
            continue;
        }
        foreach ([0, 1, 2, 3] as $player) {
            $step = agent_action($game, $player);
            if (!$step) {
                continue;
            }
            [$action, $value] = $nonsense[$steps % count($nonsense)];
            check("Unsinn: $action " . json_encode($value), true, is_refused($game, $player, $action, $value));
            $game = apply_action($game, $player, ...$step);
            $steps++;
            check('Als JSON speicherbar', $game, json_decode(json_encode($game), true));
            $complete = [...array_merge(...$game['hands']), ...array_merge(...$game['stock']), ...$game['played'],
                ...($game['phase'] === 'schupf' ? array_merge(...$game['given']) : [])];
            check('Alle 56 Karten da', array_keys(CARD_RANKS), array_reverse(sort_cards($complete)));
            check('Keine doppelt', 56, count($complete));
            if ($game['turn'] < 0 && $game['phase'] !== 'schupf') {
                $rounds++;
                $bonus = array_sum(array_map(fn($p) => ($p === $game['finished'][0] ? 100 : -100)
                    * $game['announcements'][$p], [0, 1, 2, 3]));
                check('Summe der Runde', (is_double_victory($game) ? 200 : 100) + $bonus, array_sum(end($game['score'])));
                break;
            }
        }
    }
}

finish(count($reference) . " aufgezeichnete Runden ($bombs Bomben außer der Reihe, $dragons verschenkte Drachen, $doubles "
    . "Doppelsiege), $rounds Runden der KI mit $steps Zügen");
