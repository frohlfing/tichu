<?php

/**
 * Das trainierte Netz der KI: bewertet die Lage nach jeder Möglichkeit, gewählt wird die beste. Es entscheidet alles:
 * Zug, Ansagen, Schupfen, Wunsch, Drache und Bomben. Trainiert wird es mit ai/training/train.py
 * und ai/training/export.py nach netweights.php geschrieben. Aufbau: docs/KI-Plan.md.
 *
 * Die Merkmale müssen genau denen aus ai/training/lib/features.py entsprechen (geprüft mit test_engine.py).
 */

require_once __DIR__ . '/game.php';

/**
 * Datei mit dem Netz: je Schicht eine Zeile Gewichte je Eingang, die letzte Zeile sind die Schwellen.
 * @var string
 */
const NET_FILE = __DIR__ . '/netweights.php';

/**
 * Merkmale, die sagen, um welche Entscheidung es geht: großes Tichu; Schupfen an rechts, Partner, links; Wunsch; Drache
 * an rechts, links; keine Bombe außer der Reihe, dahinter, wer am Zug ist. Beim gewöhnlichen Zug sind alle 0.
 * @var int
 */
const AT_GRAND = 381;
const AT_SCHUPF = 382;
const AT_WISH = 385;
const AT_DRAGON = 386;
const AT_BOMB = 388;
const AT_TURN = 389;

/**
 * Lädt das Netz.
 * @return float[][][] Das Netz, leer wenn es keins gibt
 */
function load_net(): array
{
    static $net = null;
    return $net ??= is_file(NET_FILE) ? require NET_FILE : [];
}

/**
 * Entscheidet mit dem Netz, was ein Spieler tut: Es bewertet die Lage nach jeder Möglichkeit, die beste gewinnt.
 * @param array $game Spielstand
 * @param int $player Spieler, für den die KI entscheidet
 * @return array{string, mixed}|null Aktion und Wert wie bei agent_action()
 */
function net_action(array $game, int $player): ?array
{
    $action = pending_actions($game)[$player] ?? null;
    if ($action === null || $action === 'dragon') {
        $bomb = net_bomb($game, $player);
        if ($bomb) {
            return ['play', $bomb];
        }
    }
    return match ($action) {
        'grand' => ['grand', net_grand($game, $player)],
        'schupf' => ['schupf', net_schupf($game, $player)],
        'play' => net_play($game, $player),
        'wish' => ['wish', net_wish($game, $player)],
        'dragon' => ['dragon', net_dragon($game, $player)],
        'take' => ['take', null],
        null => null,
    };
}

/**
 * Wählt den Zug und ob vorher ein kleines Tichu angesagt wird.
 * @param array $game Spielstand
 * @param int $player Spieler am Zug
 * @return array{string, mixed} Aktion und Wert: tichu oder play
 */
function net_play(array $game, int $player): array
{
    $options = playable_for($game, $player);
    if (count($options) === 1) {
        return ['play', $options[0]['cards']];
    }
    [$best, $value] = best_play($game, $player, $options);
    if (!$game['finished'] && can_announce_tichu($game, $player)) {
        // Lohnt sich der beste Zug mit Ansage mehr? Nur wenn dabei auch Karten gespielt werden.
        $announced = $game;
        $announced['announcements'][$player] = 1;
        [$other, $otherValue] = best_play($announced, $player, $options);
        if ($options[$other]['cards'] && $otherValue > $value) {
            return ['tichu', null];
        }
    }
    return ['play', $options[$best]['cards']];
}

/**
 * Bewertet Züge.
 * @param array $game Spielstand
 * @param int $player Spieler am Zug
 * @param array $options Züge aus playable_for()
 * @return array{int, float} Nummer des besten Zugs und sein Wert
 */
function best_play(array $game, int $player, array $options): array
{
    return best_option(array_map(fn($option) => net_features($game, $player, $option), $options));
}

/**
 * Entscheidet über das große Tichu.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return bool Ob er ansagt
 */
function net_grand(array $game, int $player): bool
{
    $options = [];
    foreach ([0, 2] as $announcement) {
        $game['announcements'][$player] = $announcement;
        $options[] = choice_features($game, $player, AT_GRAND);
    }
    return best_option($options)[0] === 1;
}

/**
 * Wählt die Karten zum Schupfen nacheinander: zuerst für den Partner, dann rechts, dann links.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return string[] Karten für rechts, Partner, links
 */
function net_schupf(array $game, int $player): array
{
    $given = [null, null, null];
    foreach ([1, 0, 2] as $i) {
        $hand = $game['hands'][$player];
        $options = [];
        foreach ($hand as $card) {
            $after = $game;
            $after['hands'][$player] = array_values(array_diff($hand, [$card]));
            $after['given'][$player] = array_replace($given, [$i => $card]);
            $options[] = choice_features($after, $player, AT_SCHUPF + $i);
        }
        $given[$i] = $hand[best_option($options)[0]];
        $game['hands'][$player] = array_values(array_diff($hand, [$given[$i]]));
    }
    return $given;
}

/**
 * Wählt den Wunsch.
 * @param array $game Spielstand
 * @param int $player Spieler mit dem Mah Jong
 * @return int Gewünschter Rang
 */
function net_wish(array $game, int $player): int
{
    $options = [];
    for ($rank = 2; $rank <= 14; $rank++) {
        $options[$rank] = choice_features([...$game, 'wish' => $rank], $player, AT_WISH);
    }
    return best_option($options)[0];
}

/**
 * Wählt, wer den Stich mit dem Drachen bekommt.
 * @param array $game Spielstand
 * @param int $player Spieler, der ihn verschenkt
 * @return int Der Empfänger
 */
function net_dragon(array $game, int $player): int
{
    return best_option([
        ($player + 1) % 4 => choice_features($game, $player, AT_DRAGON),
        ($player + 3) % 4 => choice_features($game, $player, AT_DRAGON + 1),
    ])[0];
}

/**
 * Entscheidet über eine Bombe außer der Reihe.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return string[] Die Bombe, leer für keine
 */
function net_bomb(array $game, int $player): array
{
    $bombs = is_round_decided($game) ? [] : playable_for($game, $player);
    if (!$bombs) {
        return [];
    }
    $none = choice_features($game, $player, AT_BOMB);
    $offset = ($game['turn'] - $player + 4) % 4;
    if ($offset) {
        $none[AT_TURN + $offset - 1] = 1;
    }
    $best = best_option([$none, ...array_map(fn($bomb) => net_features($game, $player, $bomb), $bombs)])[0];
    return $best ? $bombs[$best - 1]['cards'] : [];
}

/**
 * Bewertet Lagen.
 * @param array<int, array<int, int>> $options Schlüssel => Merkmale
 * @return array{int, float} Schlüssel der besten Lage und ihr Wert
 */
function best_option(array $options): array
{
    $best = [0, -INF];
    foreach ($options as $key => $features) {
        $value = net_value(load_net(), $features);
        if ($value > $best[1]) {
            $best = [$key, $value];
        }
    }
    return $best;
}

/**
 * Merkmale der Lage bei einer Entscheidung ohne Zug.
 * @param array $game Spielstand, die Möglichkeit ist schon eingetragen
 * @param int $player Spieler
 * @param int $kind Um welche Entscheidung es geht (AT_...)
 * @return array<int, int> Nummer => Wert, ohne die mit 0
 */
function choice_features(array $game, int $player, int $kind): array
{
    return net_features($game, $player, ['type' => '', 'rank' => 0, 'cards' => []]) + [$kind => 1];
}

/**
 * Rechnet das Netz aus. Eingänge mit 0 werden übersprungen, das spart den größten Teil.
 * @param float[][][] $net Netz
 * @param array<int, int|float> $values Merkmale, ohne die mit 0
 * @return float Erwartete Punktdifferenz am Rundenende / 100
 */
function net_value(array $net, array $values): float
{
    foreach ($net as $layer => $rows) {
        $sums = array_last($rows);
        foreach ($values as $input => $value) {
            if ($layer && $value <= 0) {
                continue; // ReLU
            }
            foreach ($rows[$input] as $output => $weight) {
                $sums[$output] += $value * $weight;
            }
        }
        $values = $sums;
    }
    return $values[0];
}

/**
 * Merkmale der Lage, nachdem der Spieler den Zug gemacht hat. Benutzt nur, was der Spieler weiß. Plätze zählen relativ
 * zu ihm: 0 = selbst, 1 = rechts, 2 = Partner, 3 = links.
 * @param array $game Spielstand
 * @param int $player Spieler am Zug
 * @param array{type: string, rank: int|float, cards: string[]} $play Zug aus playable_for()
 * @return array<int, int> Nummer => Wert, ohne die mit 0
 */
function net_features(array $game, int $player, array $play): array
{
    $hand = $game['hands'][$player];
    $cards = $play['cards'];
    $rest = array_values(array_diff($hand, $cards));
    $top = $cards ? ['player' => $player, ...$play] : top_play($game);
    $seat = fn(int $other) => ($other - $player + 4) % 4;
    $x = card_features(0, $rest) + card_features(56, array_diff(other_cards($game['played']), $hand))
        + card_features(112, $cards);

    // Oberste Kombination nach dem Zug und wer auf sie gepasst hat
    $x[181] = (int)!$cards;
    if ($top) {
        $types = ['bomb', 'street', 'fullhouse', 'stair', 'triple', 'pair', 'single'];
        $x[168 + array_search($top['type'], $types, true)] = 1;
        $x[176 + $seat($top['player'])] = 1;
        $x[180] = (int)($top['cards'] === ['Dr']);
        $x[185] = count($top['cards']);
        $x[186] = (int)(2 * $top['rank']);
    }
    if (!$cards) {
        foreach (array_reverse($game['trick']) as $earlier) {
            if ($earlier['cards']) {
                break;
            }
            $x[181 + $seat($earlier['player'])] = 1;
        }
    }

    // Was jeder gespielt hat
    $played = [[], [], [], []];
    foreach ($game['log'] as $entry) {
        if ($entry['action'] === 'play') {
            array_push($played[$entry['player']], ...$entry['value']);
        }
    }
    foreach ([1, 2, 3] as $i) {
        $other = ($player + $i) % 4;
        // Vor dem Spiel hängt die Kartenzahl nur davon ab, wer schon entschieden hat: immer 14
        $x[187 + 15 * ($i - 1) + ($game['phase'] === 'schupf' ? 14 : count($game['hands'][$other]))] = 1;
        foreach ($played[$other] as $card) {
            $index = 240 + 17 * ($i - 1) + CARD_RANKS[$card];
            $x[$index] = ($x[$index] ?? 0) + 1;
        }
        // Die geschupfte Karte, solange er sie noch hat
        $given = $game['given'][$player][$i - 1] ?? null;
        if ($given && !in_array($given, $played[$other], true)) {
            $x[291 + 17 * ($i - 1) + CARD_RANKS[$given]] = 1;
        }
    }
    if ($game['wish'] && !has_rank($cards, $game['wish'])) {
        $x[232] = 1;
        $x[340 + $game['wish']] = 1;
    }

    // Ansagen, wer fertig ist, Punkte (in Fünfern, um 25 verschoben), eigene Kartenzahl
    foreach ([0, 1, 2, 3] as $i) {
        $announcement = $game['announcements'][($player + $i) % 4];
        if ($announcement) {
            $x[354 + 2 * $i + $announcement] = 1;
        }
        $x[371 + $i] = intdiv($game['points'][($player + $i) % 4] + 25, 5);
    }
    $finished = [...$game['finished'], ...($rest ? [] : [$player])];
    $x[363 + ($finished ? $seat($finished[0]) : 4)] = 1;
    $x[368] = (int)(count($finished) >= 1);
    $x[369] = (int)(count($finished) >= 2);
    $x[370] = intdiv(card_points(array_merge($cards, ...array_column($game['trick'], 'cards'))) + 25, 5);
    $x[375 + min(5, count($rest))] = 1;
    return array_filter($x);
}

/**
 * Merkmale einer Kartenmenge: je Rang mindestens 1, 2, 3, 4 Karten, dahinter die vier Sonderkarten.
 * @param int $start Nummer des ersten Merkmals
 * @param string[] $cards Karten
 * @return array<int, int> Nummer => 1
 */
function card_features(int $start, array $cards): array
{
    $x = $counts = [];
    foreach ($cards as $card) {
        $rank = CARD_RANKS[$card];
        if ($rank >= 2 && $rank <= 14) {
            $counts[$rank] = ($counts[$rank] ?? 0) + 1;
            $x[$start + 4 * ($rank - 2) + $counts[$rank] - 1] = 1;
        } else {
            $x[$start + [0 => 52, 1 => 53, 15 => 54, 16 => 55][$rank]] = 1;
        }
    }
    return $x;
}
