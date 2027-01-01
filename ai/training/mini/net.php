<?php

/**
 * Mini-Netz: bewertet die Spielsituation nach jedem erlaubten Zug, gespielt wird der beste. Alles andere (Ansagen, Schupfen,
 * Wunsch, Drache, Bomben außer der Reihe) entscheidet die KI aus agent.php. Aufbau und Ergebnisse: docs/NNet.md.
 */

require_once __DIR__ . '/../../../public/api/lib/agent.php';

/**
 * Was die KI mit dem Netz tut, sonst wie agent_action().
 * @param array $game Spielstand
 * @param int $player Spieler
 * @param array[] $net Netz: je Schicht [Gewichte, Schwellen]
 * @return array{string, mixed}|null Aktion und Wert für apply_action(), null = nichts tun
 */
function net_action(array $game, int $player, array $net): ?array
{
    $step = agent_action($game, $player);
    if (($step[0] ?? '') !== 'play' || $game['phase'] !== 'play' || $game['turn'] !== $player) {
        return $step;
    }
    $options = play_options($game, $player);
    return ['play', count($options) === 1 ? $options[0][0]
        : best($options, fn($option) => net_value($net, $option[1]))[0]];
}

/**
 * Rechnet das Netz aus (ReLU in den verdeckten Schichten).
 * @param array[] $net Netz
 * @param float[] $values Merkmale
 * @return float Erwartete Punktdifferenz am Rundenende / 100
 */
function net_value(array $net, array $values): float
{
    foreach ($net as $layer => [$weights, $biases]) {
        $next = [];
        foreach ($weights as $i => $row) {
            $sum = $biases[$i];
            foreach ($row as $j => $weight) {
                $sum += $weight * $values[$j];
            }
            $next[] = $layer === count($net) - 1 ? $sum : max(0.0, $sum);
        }
        $values = $next;
    }
    return $values[0];
}

/**
 * Alle erlaubten Züge mit den 86 Merkmalen der Spielsituation danach. Benutzt nur, was der Spieler weiß.
 * @param array $game Spielstand
 * @param int $player Spieler am Zug
 * @return array{string[], float[]}[] Je Zug Karten und Merkmale
 */
function play_options(array $game, int $player): array
{
    $hand = $game['hands'][$player];
    $combinations = add_chances($game, $player, build_combinations($hand));

    // Kürzeste Zerlegung der Hand, gesamt und je Kombination, mit den Summen von hi und lo.
    $shortest = [99, 0, 0];
    $parts = [];
    foreach (build_partitions($combinations) as $partition) {
        $length = count($partition);
        $hi = array_sum(array_column($partition, 'hi'));
        $lo = array_sum(array_column($partition, 'lo'));
        if ($length < $shortest[0]) {
            $shortest = [$length, $hi, $lo];
        }
        foreach ($partition as $combination) {
            $key = implode(' ', $combination['cards']);
            if ($length < ($parts[$key][0] ?? 99)) {
                $parts[$key] = [$length, $hi - $combination['hi'], $lo - $combination['lo']];
            }
        }
    }

    $hidden = array_values(array_diff(other_cards($game['played']), $hand));
    $ranks = fn(array $cards) => array_replace(array_fill(0, 17, 0),
        array_count_values(array_map(fn($card) => CARD_RANKS[$card], $cards)));
    $seat = fn(int $other) => ($other - $player + 4) % 4; // 0 = selbst, 1 = rechts, 2 = Partner, 3 = links
    $flags = fn(int $length, ?int $index) => array_map(fn($i) => (int)($i === $index), range(0, $length - 1));
    $types = ['single', 'pair', 'triple', 'stair', 'fullhouse', 'street', 'bomb'];
    $top = top_play($game);
    $points = $game['points'];
    $difference = ($points[$player] + $points[($player + 2) % 4] - $points[($player + 1) % 4]
        - $points[($player + 3) % 4]) / 100;

    $options = [];
    foreach (playable_for($game, $player) as $play) {
        $cards = $play['cards'];
        $rest = array_diff($hand, $cards);
        $isDog = $cards === ['Hu'];
        $current = $cards ? ['player' => $player, ...$play] : $top; // Wem der Stich nach dem Zug gehört
        $hold = $isDog ? 0 : hold_chance($game, $player, $hidden, $current);
        [$length, $hi, $lo] = $cards
            ? $parts[implode(' ', $cards)] ?? [$shortest[0] + 2, $shortest[1] + 0.5, $shortest[2]] : $shortest;
        $length -= $cards ? 1 : 0;
        $first = $game['finished'] ? $seat($game['finished'][0]) : ($rest ? 4 : 0);

        $values = [];
        foreach ([...$ranks($rest), ...$ranks($hidden)] as $count) {
            $values[] = $count / 2;
        }
        foreach ([$player, $player + 1, $player + 2, $player + 3] as $other) {
            $count = $other === $player ? count($rest) : count($game['hands'][$other % 4]);
            array_push($values, $count / 7, (int)($count === 0), (int)($count === 1), (int)($count > 0 && $count < 5));
        }
        array_push($values, ...$flags(5, $first));
        foreach ([0, 1, 2, 3] as $offset) {
            $values[] = $game['announcements'][($player + $offset) % 4] / 2;
        }
        array_push($values, ...$flags(4, $isDog ? 2 : $seat($current['player'])),
            ...$flags(7, $isDog ? null : array_search($current['type'], $types, true)));
        array_push($values, $isDog ? 0 : $current['rank'] / 15, $isDog ? 0 : count($current['cards']) / 5, $hold,
            $current['player'] === $player ? $hold : 0, (trick_points($game) + card_points($cards)) / 25, (int)$isDog,
            (int)!$cards, (int)($current['cards'] === ['Dr']), (int)($game['wish'] > 0), $difference);
        array_push($values, $length / 5, $hi / 2, $lo / 2, (int)($length <= 1), (int)($length <= 2),
            count($game['finished']) / 2);
        $options[] = [$cards, $values];
    }
    return $options;
}

/**
 * Schätzt die Chance, dass kein Gegner die Kombination überstechen kann. Bei Einzelkarten exakt, sonst genähert.
 * @param array $game Spielstand
 * @param int $player Spieler, aus dessen Sicht geschätzt wird
 * @param string[] $hidden Karten der Mitspieler
 * @param array{type: string, rank: int|float, cards: string[]} $combination Kombination
 * @return float Chance, 0 bis 1
 */
function hold_chance(array $game, int $player, array $hidden, array $combination): float
{
    static $cache = [];
    ['type' => $type, 'rank' => $rank, 'cards' => $cards] = $combination;
    $total = count($hidden);
    if (($cache['hidden'] ?? null) !== $hidden) {
        $cache = ['hidden' => $hidden, 'counts' => count_combinations($hidden)];
    }
    $counts = $cache['counts'];
    $length = count($cards);
    $higher = $cards === ['Dr'] ? 0 : array_sum(array_slice($counts[$type][$length], (int)floor($rank) + 1));

    $chance = 1.0;
    foreach ([1, 3] as $offset) {
        $size = count($game['hands'][($player + $offset) % 4]);
        $holding = holding_chances([$size], max($total, 1));
        $threats = $type === 'single' ? 0 : $higher * $holding[$length];
        foreach ($counts['bomb'] as $bombLength => $bombs) {
            if ($type !== 'bomb' || $bombLength > $length) {
                $threats += array_sum($bombs) * $holding[$bombLength];
            }
        }
        $chance *= exp(-$threats);
        for ($i = 0; $type === 'single' && $i < $size; $i++) {
            $chance *= max(0, $total - $higher - $i) / max(1, $total - $i);
        }
    }
    return $chance;
}

/**
 * Lädt ein Netz.
 * @param string $file JSON-Datei von learn.py
 * @return array[] Netz
 */
function load_net(string $file): array
{
    return json_decode(file_get_contents($file), true, flags: JSON_THROW_ON_ERROR);
}

/**
 * Reihenfolge, in der die Spieler gefragt werden: zuerst alle, die nur eine Bombe werfen könnten.
 * @param array $game Spielstand
 * @return int[] Spieler
 */
function asking_order(array $game): array
{
    $pending = array_keys(pending_actions($game));
    return [...array_diff([0, 1, 2, 3], $pending), ...$pending];
}
