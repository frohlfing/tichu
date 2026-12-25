<?php

/**
 * Kartenkombinationen: was sich mit einer Hand bilden lässt und was davon auf den Stich gespielt werden darf.
 *
 * Eine Kombination ist ein Array {type, rank, cards}. type ist pass, single, pair, triple, stair (Treppe), fullhouse,
 * street (Straße) oder bomb. Die Karten stehen absteigend, der Phönix dort, wo er eine Karte ersetzt. Lässt er sich
 * verschieden einreihen, zählt der höhere Rang.
 *
 * Der Phönix als Einzelkarte hat in der Hand den Rang 16, gespielt einen halben mehr als der Stich (beim Anspiel 1.5).
 */

require_once __DIR__ . '/cards.php';

/**
 * Passen.
 * @var array{type: string, rank: int, cards: string[]}
 */
const PASS = ['type' => 'pass', 'rank' => 0, 'cards' => []];

/**
 * Höchstzahl der Partitionen, die build_partitions() bildet.
 * @var int
 */
const PARTITIONS_MAX = 2000;

/**
 * Bildet alle Kombinationen der Hand, die besten zuerst: Bomben, Straßen, Full Houses, Treppen, Drillinge, Paare,
 * Einzelkarten; innerhalb eines Typs die längsten, dann die ranghöchsten zuerst.
 * @param string[] $hand Handkarten
 * @return array{type: string, rank: int, cards: string[]}[] Die Kombinationen
 */
function build_combinations(array $hand): array
{
    $hand = sort_cards($hand);
    $hasPhoenix = in_array('Ph', $hand, true);

    // Je Rang die Karten, Paare und Drillinge, jeweils ohne und mit Phönix.
    $singles = $pairs = $triples = $phoenixSingles = $phoenixPairs = $phoenixTriples = array_fill(1, 14, []);
    $bombs = [];
    foreach ($singles as $rank => $_) {
        $cards = array_values(array_filter($hand, fn($card) => CARD_RANKS[$card] === $rank));
        $singles[$rank] = array_map(fn($card) => [$card], $cards);
        if ($rank === 1) {
            continue; // Den Mah Jong gibt es nur einmal, und der Phönix kann ihn nicht ersetzen.
        }
        foreach ($cards as $i => $first) {
            foreach (array_slice($cards, $i + 1, null, true) as $j => $second) {
                $pairs[$rank][] = [$first, $second];
                foreach (array_slice($cards, $j + 1) as $third) {
                    $triples[$rank][] = [$first, $second, $third];
                }
            }
        }
        if (count($cards) === 4) {
            $bombs[] = $cards;
        }
        if ($hasPhoenix) {
            $phoenixSingles[$rank] = [['Ph']];
            $phoenixPairs[$rank] = array_map(fn($card) => [$card, 'Ph'], $cards);
            $phoenixTriples[$rank] = array_map(fn($pair) => [...$pair, 'Ph'], $pairs[$rank]);
        }
    }

    $streets = [];
    foreach (build_runs($singles, $phoenixSingles, 5) as [$rank, $cards]) {
        if (end($cards) === 'Ph' && $rank < 14) {
            continue; // Der Phönix gehört dann nach vorn, das ergibt den höheren Rang.
        }
        if (count(array_unique(array_map(fn($card) => $card[0], $cards))) === 1) {
            $bombs[] = $cards;
        } else {
            $streets[] = ['type' => 'street', 'rank' => $rank, 'cards' => $cards];
        }
    }

    $fullhouses = [];
    foreach (array_reverse(array_keys($triples)) as $rank) {
        foreach (array_reverse(array_keys($pairs)) as $pairRank) {
            if ($rank === $pairRank) {
                continue; // Vier Gleiche mit dem Phönix sind kein Full House.
            }
            // Bei zwei Paaren macht der Phönix das höhere zum Drilling.
            $withPhoenix = $rank > $pairRank ? $phoenixTriples[$rank] : [];
            foreach ([[$triples[$rank], $pairs[$pairRank]], [$triples[$rank], $phoenixPairs[$pairRank]],
                         [$withPhoenix, $pairs[$pairRank]]] as [$threes, $twos]) {
                foreach ($threes as $three) {
                    foreach ($twos as $two) {
                        $fullhouses[] = ['type' => 'fullhouse', 'rank' => $rank, 'cards' => [...$three, ...$two]];
                    }
                }
            }
        }
    }

    $stairs = array_map(fn($run) => ['type' => 'stair', 'rank' => $run[0], 'cards' => $run[1]],
        build_runs($pairs, $phoenixPairs, 2));

    $combinations = [
        ...array_map(fn($cards) => ['type' => 'bomb', 'rank' => CARD_RANKS[$cards[0]], 'cards' => $cards], $bombs),
        ...$streets,
        ...$fullhouses,
        ...$stairs,
    ];
    $sets = ['triple' => [$triples, $phoenixTriples], 'pair' => [$pairs, $phoenixPairs]];
    foreach ($sets as $type => [$plain, $phoenix]) {
        for ($rank = 14; $rank >= 2; $rank--) {
            foreach ([...$plain[$rank], ...$phoenix[$rank]] as $cards) {
                $combinations[] = ['type' => $type, 'rank' => $rank, 'cards' => $cards];
            }
        }
    }
    foreach ($hand as $card) {
        $combinations[] = ['type' => 'single', 'rank' => CARD_RANKS[$card], 'cards' => [$card]];
    }

    // usort() ist stabil: Bei gleichem Typ, gleicher Länge und gleichem Rang bleibt die Reihenfolge.
    $order = array_flip(['bomb', 'street', 'fullhouse', 'stair', 'triple', 'pair', 'single']);
    usort($combinations, fn($a, $b) => $order[$a['type']] <=> $order[$b['type']]
        ?: count($b['cards']) <=> count($a['cards'])
        ?: $b['rank'] <=> $a['rank']);
    return $combinations;
}

/**
 * Bildet Folgen über lückenlos absteigende Ränge: Straßen aus Einzelkarten, Treppen aus Paaren. Der Phönix kommt
 * höchstens einmal vor.
 * @param array<int, string[][]> $plain Rang => mögliche Glieder ohne Phönix
 * @param array<int, string[][]> $phoenix Rang => mögliche Glieder mit Phönix
 * @param int $min Mindestzahl der Glieder
 * @return array{int, string[]}[] Je Folge der höchste Rang und die Karten
 */
function build_runs(array $plain, array $phoenix, int $min): array
{
    $result = [];
    for ($top = 14; $top >= $min; $top--) {
        $runs = [[]];
        $phoenixRuns = [];
        for ($rank = $top; $rank >= 1; $rank--) {
            $nextPhoenixRuns = [...append_each($phoenixRuns, $plain[$rank]), ...append_each($runs, $phoenix[$rank])];
            $runs = append_each($runs, $plain[$rank]);
            $phoenixRuns = $nextPhoenixRuns;
            if (!$runs && !$phoenixRuns) {
                break;
            }
            if ($top - $rank + 1 >= $min) {
                foreach ([...$runs, ...$phoenixRuns] as $cards) {
                    $result[] = [$top, $cards];
                }
            }
        }
    }
    return $result;
}

/**
 * Verlängert jede Folge um jedes Glied.
 * @param string[][] $runs Folgen
 * @param string[][] $parts Glieder
 * @return string[][] Alle Verlängerungen
 */
function append_each(array $runs, array $parts): array
{
    $result = [];
    foreach ($runs as $run) {
        foreach ($parts as $part) {
            $result[] = [...$run, ...$part];
        }
    }
    return $result;
}

/**
 * Ermittelt, was auf den Stich gespielt werden darf. Darf gepasst werden, steht PASS an erster Stelle.
 *
 * Ein offener Wunsch muss erfüllt werden, wenn es mit einer der erlaubten Kombinationen geht; eine Bombe ist trotzdem
 * erlaubt. Für eine Bombe außer der Reihe gilt der Wunsch nicht.
 * @param array{type: string, rank: int, cards: string[]}[] $combinations Kombinationen der Hand (build_combinations())
 * @param array{type: string, rank: int|float, cards: string[]}|null $trick Oberste Kombination im Stich, null beim
 *        Anspiel
 * @param int $wish Gewünschter Rang (2 bis 14) oder 0
 * @return array{type: string, rank: int|float, cards: string[]}[] Die spielbaren Kombinationen
 */
function playable_combinations(array $combinations, ?array $trick, int $wish = 0): array
{
    $playable = [];
    foreach ($combinations as $combination) {
        if ($combination['cards'] === ['Ph']) {
            if ($trick && $trick['cards'] === ['Dr']) {
                continue; // Der Phönix sticht alle Einzelkarten außer dem Drachen.
            }
            $combination['rank'] = $trick ? $trick['rank'] + 0.5 : 1.5;
        }
        if (!$trick || beats($combination, $trick)) {
            $playable[] = $combination;
        }
    }

    if ($wish && array_any($playable, fn($combination) => has_rank($combination['cards'], $wish))) {
        return array_values(array_filter($playable,
            fn($combination) => $combination['type'] === 'bomb' || has_rank($combination['cards'], $wish)));
    }
    return $trick ? [PASS, ...$playable] : $playable;
}

/**
 * Ermittelt, ob die Kombination den Stich schlägt: gleicher Typ, gleiche Länge und höherer Rang, oder eine Bombe. Unter
 * Bomben schlägt die längere die kürzere.
 * @param array{type: string, rank: int|float, cards: string[]} $combination Kombination
 * @param array{type: string, rank: int|float, cards: string[]} $trick Oberste Kombination im Stich
 * @return bool true, wenn sie den Stich schlägt
 */
function beats(array $combination, array $trick): bool
{
    if ($combination['type'] !== $trick['type']) {
        return $combination['type'] === 'bomb';
    }
    $longer = count($combination['cards']) <=> count($trick['cards']);
    if ($longer === 0) {
        return $combination['rank'] > $trick['rank'];
    }
    return $combination['type'] === 'bomb' && $longer > 0;
}

/**
 * Sucht die Kombination, die aus genau diesen Karten besteht (Reihenfolge egal). So wird die Eingabe eines Spielers
 * geprüft: Fremde, unbekannte oder doppelte Karten ergeben keinen Treffer.
 * @param array{type: string, rank: int|float, cards: string[]}[] $combinations Erlaubte Kombinationen
 * @param string[] $cards Karten, leer für Passen
 * @return array{type: string, rank: int|float, cards: string[]}|null Die Kombination oder null
 */
function find_combination(array $combinations, array $cards): ?array
{
    return array_find($combinations, fn($combination) => count($combination['cards']) === count($cards)
        && !array_diff($combination['cards'], $cards));
}

/**
 * Zerlegt die Hand vollständig in Kombinationen, auf alle möglichen Arten (Partitionen). Weil die besten Kombinationen
 * vorn stehen, entstehen die besseren Partitionen zuerst.
 * @param array{type: string, rank: int, cards: string[]}[] $combinations Kombinationen der Hand (build_combinations())
 * @param int $max Höchstzahl der Partitionen
 * @return array{type: string, rank: int, cards: string[]}[][] Die Partitionen, je eine Liste von Kombinationen
 */
function build_partitions(array $combinations, int $max = PARTITIONS_MAX): array
{
    // Karten als Bitmuster: Zwei Kombinationen vertragen sich, wenn sie kein gemeinsames Bit haben.
    $bits = array_flip(array_keys(CARD_RANKS));
    $masks = array_map(fn($combination) => array_sum(array_map(fn($card) => 1 << $bits[$card], $combination['cards'])),
        $combinations);
    $partitions = [];

    /**
     * Ergänzt die angefangene Partition auf alle Arten.
     * @param int[] $candidates Indizes der Kombinationen, die noch hineinpassen, aufsteigend
     * @param int[] $chosen Indizes der gewählten Kombinationen
     * @return void
     */
    $extend = function (array $candidates, array $chosen) use (&$extend, &$partitions, $combinations, $masks, $max) {
        if (!$candidates) {
            $partitions[] = array_map(fn($index) => $combinations[$index], $chosen);
            return;
        }
        foreach ($candidates as $position => $index) {
            if (count($partitions) >= $max) {
                return;
            }
            $rest = [];
            foreach (array_slice($candidates, $position + 1) as $other) {
                if (!($masks[$index] & $masks[$other])) {
                    $rest[] = $other;
                }
            }
            $extend($rest, [...$chosen, $index]);
            if ($combinations[$index]['type'] === 'single') {
                return; // Danach kommen nur noch Einzelkarten; ohne diese bliebe die Hand unvollständig.
            }
        }
    };
    if ($combinations) {
        $extend(array_keys($combinations), []);
    }
    return $partitions;
}
