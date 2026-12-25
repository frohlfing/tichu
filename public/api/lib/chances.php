<?php

/**
 * Schätzt für die KI, wie gut sich eine Kombination spielen lässt: ob die Mitspieler etwas haben, worauf sie passt, und
 * ob sie sie überstechen können. Grundlage sind nur die eigenen Karten, die gespielten Karten und die Zahl der
 * Handkarten der anderen.
 */

require_once __DIR__ . '/game.php';

/**
 * Ergänzt die Kombinationen einer Hand um zwei Schätzwerte (0 bis 1).
 *   lo  Mitspieler spielen etwas, das die Kombination schlägt: Man wird sie später leicht los.
 *   hi  Mitspieler können die Kombination überstechen: Man verliert damit das Anspiel.
 * @param array $game Spielstand
 * @param int $player Spieler, dem die Hand gehört
 * @param array{type: string, rank: int, cards: string[]}[] $combinations Kombinationen der Hand (build_combinations())
 * @return array{type: string, rank: int, cards: string[], lo: float, hi: float}[] Die Kombinationen mit Schätzwerten
 */
function add_chances(array $game, int $player, array $combinations): array
{
    $hand = $game['hands'][$player];
    $hidden = array_values(array_diff(other_cards($game['played']), $hand));
    $counts = array_map(count(...), $game['hands']);
    if ($game['phase'] === 'schupf') {
        $counts = array_fill(0, 4, intdiv(count($hidden), 3)); // So tun, als wären schon alle Karten verteilt.
    }
    unset($counts[$player]);
    $holding = holding_chances($counts, count($hidden));
    $possible = count_combinations($hidden);
    $trickRank = (int)(top_play($game)['rank'] ?? 0);

    // Je Typ und Länge: wie viele Kombinationen es gibt und wie viele davon jemand auf der Hand hat.
    $total = $held = [];
    foreach ($possible as $type => $lengths) {
        foreach ($lengths as $length => $ranks) {
            $total[$type][$length] = array_sum($ranks);
            $held[$type][$length] = $total[$type][$length] * $holding[$length];
        }
    }
    $bombs = array_sum($total['bomb']);
    $heldBombs = array_sum($held['bomb']);

    foreach ($combinations as &$combination) {
        ['type' => $type, 'rank' => $rank, 'cards' => $cards] = $combination;
        $length = count($cards);
        $ranks = $possible[$type][$length];
        $chance = $holding[$length];
        if ($type === 'bomb') {
            // Eine Bombe schlägt alles außer den längeren und den höheren gleicher Länge.
            $all = array_sum(array_map(array_sum(...), $total));
            $longer = array_sum(array_filter($held['bomb'], fn($other) => $other > $length, ARRAY_FILTER_USE_KEY));
            $hi = $longer + array_sum(array_slice($ranks, $rank + 1)) * $chance;
            $lo = array_sum(array_map(array_sum(...), $held)) - $hi - $ranks[$rank] * $chance;
        } elseif ($cards === ['Hu']) {
            $all = $total[$type][$length];
            $lo = 0;
            $hi = $all * $chance; // Der Hund gewinnt nie einen Stich.
        } elseif ($cards === ['Ph']) {
            // Der Phönix schlägt alles bis zum As; überstochen wird er von allem, was höher ist als der Stich.
            $higher = array_sum(array_slice($ranks, $trickRank + 1, 14 - $trickRank));
            $all = $total[$type][$length] - $ranks[0] + $bombs + $higher;
            $lo = array_sum(array_slice($ranks, 1, 14)) * $chance;
            $hi = ($higher + $ranks[15]) * $chance + $heldBombs;
        } else {
            $all = $total[$type][$length] - $ranks[0] + $bombs;
            $lo = array_sum(array_slice($ranks, 1, $rank - 1)) * $chance;
            $hi = array_sum(array_slice($ranks, $rank + 1)) * $chance;
            if ($cards === ['Dr']) {
                [$lo, $hi] = [$lo + $hi, 0]; // Auch der Phönix verliert gegen den Drachen.
            }
            $hi += $heldBombs;
        }
        $combination['lo'] = $all ? $lo / $all : 0.0;
        $combination['hi'] = $all ? $hi / $all : 0.0;
    }
    return $combinations;
}

/**
 * Wahrscheinlichkeit, dass ein Mitspieler n bestimmte Karten alle auf der Hand hat, für n = 1 bis 14.
 * @param int[] $counts Zahl der Handkarten der Mitspieler
 * @param int $hidden Zahl der Karten, die sie zusammen haben
 * @return array<int, float> Anzahl der Karten => Wahrscheinlichkeit, summiert über die Mitspieler
 */
function holding_chances(array $counts, int $hidden): array
{
    $result = array_fill(1, 14, 0.0);
    foreach ($counts as $count) {
        $chance = 1.0;
        for ($n = 1; $n <= min($count, 14); $n++) {
            $chance *= ($count - $n + 1) / ($hidden - $n + 1);
            $result[$n] += $chance;
        }
    }
    return $result;
}

/**
 * Zählt, wie viele Kombinationen sich mit den Karten bilden lassen.
 * @param string[] $cards Karten
 * @return array<string, array<int, int[]>> Typ => Länge => Anzahl je Rang
 */
function count_combinations(array $cards): array
{
    $singles = array_fill(0, 17, 0);
    $suits = [];
    foreach ($cards as $card) {
        $singles[CARD_RANKS[$card]]++;
        $suits[$card[0]][CARD_RANKS[$card]] = true;
    }
    $phoenix = $singles[16];
    $normal = array_slice($singles, 0, 15);
    $normal[0] = $normal[1] = 0; // Hund und Mah Jong bilden keine Paare.
    $pairs = array_map(fn($n) => intdiv($n * ($n - 1), 2), $normal);
    $triples = array_map(fn($n) => [0, 0, 0, 1, 4][$n], $normal);

    $fullhouses = [];
    $lowerPairs = 0;
    foreach ($triples as $rank => $count) {
        $fullhouses[$rank] = $count * (array_sum($pairs) - $pairs[$rank]);
        if ($phoenix) {
            // Drilling und Einzelkarte oder zwei Paare; der Phönix macht das höhere zum Drilling.
            $fullhouses[$rank] += $count * (array_sum($normal) - $normal[$rank]) + $pairs[$rank] * $lowerPairs;
            $lowerPairs += $pairs[$rank];
        }
    }

    $bombs = [4 => array_map(fn($n) => (int)($n === 4), $normal)];
    for ($length = 5; $length <= 13; $length++) {
        $bombs[$length] = array_fill(0, 15, 0);
        for ($rank = $length + 1; $rank <= 14; $rank++) {
            foreach (['S', 'B', 'G', 'R'] as $suit) {
                $bombs[$length][$rank] += (int)array_all(range($rank - $length + 1, $rank),
                    fn($r) => isset($suits[$suit][$r]));
            }
        }
    }

    $stairs = $streets = [];
    for ($n = 2; $n <= 7; $n++) {
        // Für ein Paar aus Einzelkarte und Phönix gibt es so viele Möglichkeiten wie Einzelkarten.
        $stairs[2 * $n] = count_runs($pairs, $phoenix ? $normal : null, $n);
    }
    $street = [0, $singles[1], ...array_slice($normal, 2)];
    for ($n = 5; $n <= 14; $n++) {
        $streets[$n] = count_runs($street, $phoenix ? [0, 0, ...array_fill(0, 13, 1)] : null, $n, true);
    }

    return [
        'single' => [1 => $singles],
        'pair' => [2 => $phoenix ? array_map(fn($pair, $n) => $pair + $n, $pairs, $normal) : $pairs],
        'triple' => [3 => $phoenix ? array_map(fn($triple, $pair) => $triple + $pair, $triples, $pairs) : $triples],
        'stair' => $stairs,
        'fullhouse' => [5 => $fullhouses],
        'street' => $streets,
        'bomb' => $bombs,
    ];
}

/**
 * Zählt die Folgen (Straßen oder Treppen) einer Länge, je höchstem Rang.
 * @param int[] $plain Rang => Zahl der Glieder ohne Phönix
 * @param int[]|null $phoenix Rang => Zahl der Glieder mit Phönix, null ohne Phönix
 * @param int $length Zahl der Glieder
 * @param bool $isStreet true bei Straßen: Der Phönix steht nur dann ganz hinten, wenn vorn schon das As liegt
 * @return int[] Rang => Zahl der Folgen
 */
function count_runs(array $plain, ?array $phoenix, int $length, bool $isStreet = false): array
{
    $result = array_fill(0, 15, 0);
    for ($top = $length; $top <= 14; $top++) {
        $without = 1;
        $with = 0;
        for ($rank = $top; $rank > $top - $length; $rank--) {
            $isAllowed = $phoenix && (!$isStreet || $top === 14 || $rank > $top - $length + 1);
            $with = $with * $plain[$rank] + ($isAllowed ? $without * $phoenix[$rank] : 0);
            $without *= $plain[$rank];
        }
        $result[$top] = $without + $with;
    }
    return $result;
}
