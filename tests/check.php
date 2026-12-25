<?php

/**
 * Gemeinsame Hilfen der Tests: vergleichen, zählen, Ergebnis ausgeben.
 */

/**
 * Vergleicht Ist und Soll, zählt mit und gibt die ersten Abweichungen aus.
 * @param string $name Bezeichnung der Prüfung
 * @param mixed $expected Soll
 * @param mixed $actual Ist
 * @return array{ok: int, bad: int} Zwischenstand
 */
function check(string $name, mixed $expected, mixed $actual): array
{
    static $counts = ['ok' => 0, 'bad' => 0];
    $counts[$expected === $actual ? 'ok' : 'bad']++;
    if ($expected !== $actual && $counts['bad'] <= 20) {
        echo "FEHLER $name\n  Soll: ", json_encode($expected), "\n  Ist:  ", json_encode($actual), "\n";
    }
    return $counts;
}

/**
 * Gibt die Zahlen aus und beendet den Test, mit Rückgabewert 1 bei Fehlern.
 * @param string $note Ergänzung zu den Zahlen
 * @return never
 */
function finish(string $note): never
{
    $counts = check('Ende', true, true);
    printf("%d Prüfungen, %d Fehler, %s\n", array_sum($counts) - 1, $counts['bad'], $note);
    exit($counts['bad'] ? 1 : 0);
}

/**
 * Zerlegt eine Kartenliste.
 * @param string $text Karten mit Leerzeichen getrennt, z. B. "S5 Ph"
 * @return string[] Die Karten
 */
function cards(string $text): array
{
    return $text === '' ? [] : explode(' ', $text);
}

/**
 * Baut einen Spielstand mitten in der Runde.
 * @param string[] $hands Handkarten der vier Spieler
 * @param int $turn Spieler am Zug
 * @param array $fields Weitere Felder
 * @return array Der Spielstand
 */
function situation(array $hands, int $turn, array $fields = []): array
{
    $hands = array_map(fn($hand) => sort_cards(cards($hand)), $hands);
    return [...start_round(['score' => []]), 'phase' => 'play', 'turn' => $turn, 'hands' => $hands,
        'stock' => [[], [], [], []], 'finished' => array_keys(array_filter($hands, fn($hand) => !$hand)), ...$fields];
}

/**
 * Baut einen Zug im Stich.
 * @param int $player Spieler
 * @param string $text Karten, die eine Kombination bilden
 * @return array{player: int, type: string, rank: int, cards: string[]} Der Zug
 */
function play(int $player, string $text): array
{
    return ['player' => $player, ...find_combination(build_combinations(cards($text)), cards($text))];
}

/**
 * Baut aus der Sicht eines Spielers einen Spielstand, mit dem agent_action() für ihn entscheiden kann. Mehr als diese
 * Sicht hat auch der Browser nicht.
 * @param array $view Tisch aus Sicht des Spielers (table_view())
 * @return array Spielstand ohne die unbekannten Karten
 */
function game_from_view(array $view): array
{
    $game = $view['game'];
    $game['hands'] = array_map(fn($count) => array_fill(0, $count, '?'), $game['counts']);
    $game['hands'][$view['you']] = $game['hand'];
    $game['stock'] = array_map(fn($action) => $action === 'grand' ? ['?'] : [], $game['pending']);
    $given = $game['given'];
    $game['given'] = array_map(fn($action) => $action === 'schupf' ? [] : ['?'], $game['pending']);
    $game['given'][$view['you']] = $given;
    return $game;
}

/**
 * Sucht in der Sicht eines Spielers Karten, die er nicht kennen darf.
 * @param array $view Tisch aus Sicht des Spielers (table_view())
 * @return string[] Verratene Karten
 */
function leaked_cards(array $view): array
{
    $game = $view['game'] ?? [];
    $own = [...($game['hand'] ?? []), ...($game['given'] ?? []), ...($game['received'] ?? [])];
    $leaked = [];
    array_walk_recursive($game, function ($value) use (&$leaked) {
        if (is_string($value) && isset(CARD_RANKS[$value])) {
            $leaked[] = $value;
        }
    });
    return array_values(array_diff($leaked, $own, $game['played'] ?? []));
}
