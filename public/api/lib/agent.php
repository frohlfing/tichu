<?php

/**
 * Die KI: entscheidet für einen Platz, an dem kein Mensch spielt. Sie sieht nur, was auch ein Mensch dort sähe.
 *
 * Grundidee: Sie zerlegt ihre Hand in möglichst wenige Kombinationen und spielt daraus die, die sie sonst schlecht
 * loswird, bzw. bei vielen Punkten im Stich die, die ihn am ehesten gewinnt (Schätzwerte siehe chances.php).
 *
 * Am Tisch entscheidet stattdessen das trainierte Netz (net.php), je nach Auswahl mit Probespielen (montecarlo.php). Fehlt es, gelten die
 * Regeln hier.
 */

require_once __DIR__ . '/chances.php';
require_once __DIR__ . '/net.php';
require_once __DIR__ . '/montecarlo.php';

/**
 * Mindestchance, zuerst fertig zu werden (first_chance()), für ein kleines Tichu.
 * @var float
 */
const TICHU_CHANCE = 0.6;

/**
 * Mindestchance mit den ersten acht Karten für ein großes Tichu.
 * @var float
 */
const GRAND_CHANCE = 0.5;

/**
 * Gewichte für first_chance(), bestimmt durch logistische Regression aus je 10 000 Händen im Spiel der KI gegen sich
 * selbst: base = Grundwert, count = je Kombination der kürzesten Partition, bomb = Bombe auf der Hand, lead = Anspiel,
 * ranks = je Karte des Rangs.
 * @var array<string, array{base: float, count: float, bomb: float, lead: float, ranks: array<int, float>}>
 */
const CHANCE_WEIGHTS = [
    'tichu' => ['base' => 0.808, 'count' => -0.539, 'bomb' => 0.394, 'lead' => 0.463,
        'ranks' => [0 => -0.705, 1 => -0.206, 13 => 0.2, 14 => 0.397, 15 => 1.418, 16 => 0.525]],
    'grand' => ['base' => -1.263, 'count' => -0.046, 'bomb' => 0.751, 'lead' => 0.0,
        'ranks' => [0 => -0.114, 1 => -0.162, 13 => 0.127, 14 => 0.25, 15 => 0.676, 16 => 0.804]],
];

/**
 * Ab so vielen Punkten im Stich lohnt sich eine Bombe; auch die Obergrenze, ab der Punkte voll zählen.
 * @var int
 */
const MANY_POINTS = 40;

/**
 * Was die KI auf diesem Platz jetzt tut. Ist sie nicht gefragt, wirft sie höchstens eine Bombe.
 * @param array $game Spielstand
 * @param int $player Spieler, für den die KI entscheidet
 * @param bool $withNet Mit dem Netz entscheiden; gibt es keins, gelten die Regeln
 * @return array{string, mixed}|null Aktion und Wert für apply_action(), null = nichts tun
 */
function agent_action(array $game, int $player, bool $withNet = false): ?array
{
    if ($withNet && load_net()) {
        return needs_trials($game, $player)
            ? montecarlo_play($game, $player, TRIALS[select_net()]['trials'], MAX_THINKING)[0]
            : net_action($game, $player);
    }
    $action = pending_actions($game)[$player] ?? null;
    if ($action === null || $action === 'dragon') {
        $bomb = choose_bomb($game, $player);
        if ($bomb) {
            return ['play', $bomb];
        }
    }
    if ($action === 'play' && can_announce_tichu($game, $player)
        && is_tichu_worth_it($game, $player, TICHU_CHANCE)) {
        return ['tichu', null];
    }
    return match ($action) {
        'grand' => ['grand', is_tichu_worth_it($game, $player, GRAND_CHANCE)],
        'schupf' => ['schupf', choose_schupf_cards($game, $player)],
        'play' => ['play', choose_play($game, $player)],
        'wish' => ['wish', pick(wish_candidates($game, $player))],
        'dragon' => ['dragon', pick(dragon_candidates($game, $player))],
        'take' => ['take', null],
        null => null,
    };
}

/**
 * Ermittelt, ob sich eine Tichu-Ansage lohnt. Hat schon jemand angesagt, sagt die KI nichts an.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @param float $minimum Mindestchance, zuerst fertig zu werden
 * @return bool true für die Ansage
 */
function is_tichu_worth_it(array $game, int $player, float $minimum): bool
{
    return !array_sum($game['announcements']) && first_chance($game, $player) >= $minimum;
}

/**
 * Schätzt die Chance, als Erster fertig zu werden, vor der ersten eigenen Karte.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return float Chance, 0 bis 1
 */
function first_chance(array $game, int $player): float
{
    $hand = $game['hands'][$player];
    $combinations = build_combinations($hand);
    $weights = CHANCE_WEIGHTS[$game['phase'] === 'schupf' ? 'grand' : 'tichu'];
    $sum = $weights['base'] + $weights['count'] * min(array_map(count(...), build_partitions($combinations)));
    foreach ($hand as $card) {
        $sum += $weights['ranks'][CARD_RANKS[$card]] ?? 0;
    }
    if (array_any($combinations, fn($combination) => $combination['type'] === 'bomb')) {
        $sum += $weights['bomb'];
    }
    if (!$game['trick']) {
        $sum += $weights['lead'];
    }
    return 1 / (1 + exp(-$sum));
}

/**
 * Wählt die Karten zum Schupfen, zuerst die für den Partner.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return string[] Karten [an rechts, an Partner, an links]
 */
function choose_schupf_cards(array $game, int $player): array
{
    $partner = schupf_candidates($game, $player, 2, [])[0];
    $right = pick(schupf_candidates($game, $player, 1, [$partner]));
    $left = pick(schupf_candidates($game, $player, 3, [$partner, $right]));
    return [$right, $partner, $left];
}

/**
 * Karten, die für einen Mitspieler zum Schupfen infrage kommen, ohne gute Kombinationen zu zerreißen.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @param int $offset Empfänger: 1 = rechter Gegner, 2 = Partner, 3 = linker Gegner
 * @param string[] $chosen Karten, die schon für andere ausgewählt sind
 * @return string[] Mindestens eine Karte, absteigend
 */
function schupf_candidates(array $game, int $player, int $offset, array $chosen): array
{
    $hand = $game['hands'][$player];
    $own = $game['announcements'][$player];
    $partner = $game['announcements'][($player + 2) % 4];
    $normal = array_values(array_filter(array_diff($hand, $chosen),
        fn($card) => CARD_RANKS[$card] >= 2 && CARD_RANKS[$card] <= 14));

    if ($offset === 2 && $own === $partner) {
        $candidates = $hand;
    } elseif ($offset === 2 && $partner > $own) {
        // Der Partner hat angesagt: die beste Karte oder wenigstens ein Bild.
        $candidates = CARD_RANKS[$hand[0]] >= 14 ? [$hand[0]] : cards_from($normal, 11);
    } else {
        // Den Hund bekommt der Partner, wenn man selbst angesagt hat, sonst ein Gegner, am liebsten der mit Ansage.
        $getsDog = $offset === 2
            || (!$partner && ($offset === 3 || $game['announcements'][($player + $offset) % 4]));
        $candidates = $getsDog && in_array('Hu', array_diff($hand, $chosen), true) ? ['Hu'] : cards_up_to($normal, 10);
    }

    // Karten, die in Kombinationen gebraucht werden, streichen, solange noch welche übrig bleiben.
    foreach (build_combinations($hand) as ['type' => $type, 'rank' => $rank, 'cards' => $cards]) {
        if (count($candidates) === 1 || ($type === 'single' && $rank < 15)) {
            break;
        }
        if (count($candidates) > count($cards)) {
            $candidates = array_values(array_diff($candidates, $cards));
        }
    }
    return $candidates;
}

/**
 * Karten bis zu einem Rang. Gibt es keine, zählt der nächsthöhere vorhandene Rang.
 * @param string[] $cards Karten, absteigend, nicht leer
 * @param int $rank Höchster Rang
 * @return string[] Mindestens eine Karte
 */
function cards_up_to(array $cards, int $rank): array
{
    $rank = max($rank, CARD_RANKS[array_last($cards)]);
    return array_values(array_filter($cards, fn($card) => CARD_RANKS[$card] <= $rank));
}

/**
 * Karten ab einem Rang. Gibt es keine, zählt der nächstniedrigere vorhandene Rang.
 * @param string[] $cards Karten, absteigend, nicht leer
 * @param int $rank Niedrigster Rang
 * @return string[] Mindestens eine Karte
 */
function cards_from(array $cards, int $rank): array
{
    $rank = min($rank, CARD_RANKS[$cards[0]]);
    return array_values(array_filter($cards, fn($card) => CARD_RANKS[$card] >= $rank));
}

/**
 * Wählt einen Zug, wenn die KI an der Reihe ist.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return string[] Die Karten, leer für Passen
 */
function choose_play(array $game, int $player): array
{
    $options = array_column(playable_for($game, $player), 'cards');
    if (count($options) === 1) {
        return $options[0];
    }
    $canPass = $options[0] === [];
    $partner = ($player + 2) % 4;
    $right = ($player + 1) % 4;
    $top = top_play($game);
    $partnerHasTichu = has_highest_tichu($game, $partner);
    $rightCanFinish = $top && count($game['hands'][$right]) === count($top['cards']);

    // Alle Karten ablegen, außer der Partner soll wegen seines Tichus zuerst fertig werden.
    $last = array_find($options, fn($cards) => count($cards) === count($game['hands'][$player]));
    if ($last) {
        return $partnerHasTichu && !$rightCanFinish && $canPass ? [] : $last;
    }
    // Den Partner nicht überstechen.
    if ($canPass && $top['player'] === $partner && $game['hands'][$partner] && !$rightCanFinish
        && !has_highest_tichu($game, $player)) {
        return [];
    }
    // Den Hund so früh wie möglich loswerden.
    if (in_array(['Hu'], $options, true)) {
        return ['Hu'];
    }

    // Die Zerlegung der Hand mit den wenigsten Kombinationen, darunter die beste.
    $combinations = rate_combinations($game, $player);
    $isPlayable = fn($combination) => $combination['playable'];
    $partitions = array_values(array_filter(build_partitions($combinations),
        fn($partition) => array_any($partition, $isPlayable)));
    if (!$partitions) {
        // Alle passenden lagen jenseits von PARTITIONS_MAX: je Zug eine Zerlegung, der Rest sind Einzelkarten.
        $partitions = array_map(fn($combination) => [$combination, ...array_filter($combinations,
            fn($single) => $single['type'] === 'single' && !array_intersect($single['cards'], $combination['cards']))],
            array_values(array_filter($combinations, $isPlayable)));
    }
    $partition = best(shortest_partitions($partitions), partition_quality(...));
    $choices = array_values(array_filter($partition, $isPlayable));

    // Bomben nur werfen, wenn es sich lohnt; sonst aufheben und nicht zerreißen.
    foreach (array_filter($combinations, fn($combination) => $combination['type'] === 'bomb') as $bomb) {
        if ($bomb['playable'] && is_bomb_worth_it($game, $player, count($partition) <= 2)) {
            return $bomb['cards'];
        }
        $others = array_filter($choices, fn($choice) => !array_intersect($choice['cards'], $bomb['cards']));
        if ($others) {
            $choices = array_values($others);
        } elseif ($canPass) {
            return [];
        }
    }

    // Ohne Punkte im Stich weg mit dem, was man schlecht loswird (lo klein), sonst mit dem, was sticht (hi klein).
    $weight = max(0, min(1, trick_points($game) / MANY_POINTS));
    return best($choices, function ($choice) use ($weight) {
        $weight = $choice['cards'] === ['Dr'] ? -$weight : $weight; // Der Stich mit dem Drachen geht an den Gegner.
        return -($choice['lo'] * (1 - $weight) + $choice['hi'] * $weight);
    })['cards'];
}

/**
 * Wählt eine Bombe, wenn die KI nicht an der Reihe ist.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return string[] Die Karten, leer für nichts tun
 */
function choose_bomb(array $game, int $player): array
{
    foreach (is_round_decided($game) ? [] : playable_for($game, $player) as ['cards' => $bomb]) {
        $rest = array_values(array_diff($game['hands'][$player], $bomb));
        $canFinish = !$rest || find_combination(build_combinations($rest), $rest);
        if (is_bomb_worth_it($game, $player, $canFinish)) {
            return $bomb;
        }
    }
    return [];
}

/**
 * Ermittelt, ob sich eine Bombe lohnt: um selbst fertig zu werden, um einen Gegner mit wenigen Karten zu bremsen oder um
 * den Gegnern viele Punkte zu nehmen.
 * @param array $game Spielstand
 * @param int $player Spieler mit der Bombe
 * @param bool $canFinish Danach ist höchstens noch eine Kombination übrig
 * @return bool true, wenn sie geworfen werden soll
 */
function is_bomb_worth_it(array $game, int $player, bool $canFinish): bool
{
    if ($canFinish) {
        return !has_highest_tichu($game, ($player + 2) % 4);
    }
    $top = top_play($game);
    if (!$top) {
        return false;
    }
    $isOpponent = ($top['player'] - $player) % 2 !== 0;
    $goesToOpponent = $isOpponent !== ($top['cards'] === ['Dr']); // Der Stich mit dem Drachen wird verschenkt.
    return ($goesToOpponent && trick_points($game) >= MANY_POINTS)
        || ($isOpponent && $game['turn'] !== $player && count($game['hands'][$top['player']]) < 6);
}

/**
 * Ränge, die sich die KI wünschen könnte.
 * @param array $game Spielstand nach dem Mah Jong
 * @param int $player Spieler, der sich etwas wünscht
 * @return int[] Mindestens ein Rang
 */
function wish_candidates(array $game, int $player): array
{
    [$toRight, $toPartner] = $game['given'][$player];
    $top = top_play($game);
    if ($top['type'] === 'street') {
        // Hohe Karten wären für die Gegner einzeln, als Paar oder Drilling mehr wert.
        $ranks = $top['rank'] < 14 ? range(max(11, $top['rank'] + 1), 14) : [];
    } else {
        // Ränge, die ganz bei den Mitspielern liegen; das senkt die Gefahr einer Bombe.
        $known = [...$game['hands'][$player], ...$game['played'], $toPartner];
        $ranks = array_values(array_filter(range(2, 14), fn($rank) => !has_rank($known, $rank)));
    }
    $ranks = $ranks ?: range(2, 14);
    // Am liebsten die Karte, die der nächste Gegner von uns bekommen hat.
    return in_array(CARD_RANKS[$toRight], $ranks, true) ? [CARD_RANKS[$toRight]] : $ranks;
}

/**
 * Gegner, die den Stich mit dem Drachen bekommen könnten: der mit den meisten Handkarten, bei Gleichstand beide.
 * @param array $game Spielstand
 * @param int $player Spieler, der den Stich verschenkt
 * @return int[] Ein oder zwei Spieler
 */
function dragon_candidates(array $game, int $player): array
{
    $right = ($player + 1) % 4;
    $left = ($player + 3) % 4;
    return match (count($game['hands'][$right]) <=> count($game['hands'][$left])) {
        1 => [$right],
        -1 => [$left],
        0 => [$right, $left],
    };
}

/**
 * Bildet die Kombinationen der Hand mit Schätzwerten und dem Vermerk, ob sie jetzt gespielt werden dürfen.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return array{type: string, rank: int, cards: string[], lo: float, hi: float, playable: bool}[] Die Kombinationen
 */
function rate_combinations(array $game, int $player): array
{
    $combinations = add_chances($game, $player, build_combinations($game['hands'][$player]));
    if ($game['phase'] === 'schupf') {
        $leads = in_array('Ma', $game['hands'][$player], true); // Wer den Mah Jong hat, spielt aus.
        return array_map(fn($combination) => [...$combination, 'playable' => $leads], $combinations);
    }
    $playable = array_flip(array_map(fn($combination) => implode(' ', $combination['cards']),
        playable_for($game, $player)));
    return array_map(fn($combination) => [...$combination,
        'playable' => isset($playable[implode(' ', $combination['cards'])])], $combinations);
}

/**
 * Die Partitionen mit den wenigsten Kombinationen.
 * @param array[] $partitions Partitionen, nicht leer
 * @return array[] Die kürzesten
 */
function shortest_partitions(array $partitions): array
{
    $length = min(array_map(count(...), $partitions));
    return array_values(array_filter($partitions, fn($partition) => count($partition) === $length));
}

/**
 * Schätzt, wie gut sich eine Partition spielen lässt: 1 = man kommt immer wieder dran, -1 = nie.
 * @param array{lo: float, hi: float, playable: bool}[] $partition Partition aus rate_combinations()
 * @return float Güte
 */
function partition_quality(array $partition): float
{
    $lo = array_column($partition, 'lo');
    $hi = array_column($partition, 'hi');
    $sumLo = array_sum($lo);
    $countLo = $countHi = count($partition);
    // Eine Kombination spielt man jetzt; ob sie später passen würde, ist dann egal.
    $playable = array_column(array_filter($partition, fn($combination) => $combination['playable']), 'lo');
    if ($playable) {
        $sumLo -= min($playable);
        $countLo--;
    }
    // Die letzte Kombination darf überstochen werden, dann ist man schon fertig.
    $sumHi = array_sum($hi) - max($hi);
    $countHi--;
    return ($countLo ? $sumLo / $countLo : 1) - ($countHi ? $sumHi / $countHi : 0);
}

/**
 * Ermittelt, ob der Spieler das höchste Tichu angesagt hat und noch gewinnen kann.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return bool true, wenn niemand sonst gleich hoch angesagt hat und noch keiner fertig ist
 */
function has_highest_tichu(array $game, int $player): bool
{
    $others = $game['announcements'];
    unset($others[$player]);
    return !$game['finished'] && $game['announcements'][$player] > max($others);
}

/**
 * Punkte, die im Stich liegen.
 * @param array $game Spielstand
 * @return int Summe der Punkte
 */
function trick_points(array $game): int
{
    return card_points(array_merge(...array_column($game['trick'], 'cards')));
}

/**
 * Sucht den Eintrag mit der höchsten Bewertung, bei Gleichstand den ersten.
 * @param array $items Liste, nicht leer
 * @param callable(mixed): float $rate Bewertung eines Eintrags
 * @return mixed Der Eintrag
 */
function best(array $items, callable $rate): mixed
{
    $ratings = array_map($rate, $items);
    return $items[array_search(max($ratings), $ratings, true)];
}

/**
 * Wählt zufällig einen Eintrag.
 * @param array $items Liste, nicht leer
 * @return mixed Der Eintrag
 */
function pick(array $items): mixed
{
    return $items[random_int(0, count($items) - 1)];
}
