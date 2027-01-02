<?php

/**
 * Das trainierte Netz der KI: bewertet die Spielsituation nach jeder Möglichkeit, gewählt wird die beste. Es entscheidet alles.
 * Trainiert wird es mit ai/training/train.py und ai/training/export.py nach data/training/final/ geschrieben. Dort können mehrere liegen;
 * welches spielt, sagt select_net().
 *
 * Die Merkmale müssen genau denen aus ai/training/lib/features.py entsprechen (geprüft mit test_engine.py).
 */

require_once __DIR__ . '/game.php';

/**
 * Ordner der Netze. Je Netz zwei Dateien: <Name>.bin sind nur die Gewichte (float32, little-endian), Schicht für Schicht, je Eingang eine
 * Zeile, die letzte Zeile sind die Schwellen; <Name>.json nennt den Lauf und je Schicht die Zahl der Zeilen und Spalten.
 * @var string
 */
const NETS_DIR = __DIR__ . '/../../../data/training/final';

/**
 * Netz, mit dem die KI spielt, wenn am Tisch nichts anderes eingestellt ist.
 * @var string
 */
const DEFAULT_NET = 'tichu-316k-v1';

/**
 * KIs ohne eigenes Netz: Sie benutzen das einer anderen und probieren ihre Züge vorher aus (montecarlo.php).
 * @var array<string, array{net: string, trials: int, run: string}> Netz, Probespiele je Zug, Name des Laufs
 */
const TRIALS = ['tichu-316k-v3' => ['net' => 'tichu-316k-v2', 'trials' => 30, 'run' => 'montecarlo-316k-v2a']];

/**
 * Merkmale, die sagen, um welche Entscheidung es geht: großes Tichu; Schupfen an rechts, Partner, links; Wunsch; Drache
 * an rechts, links; keine Bombe außer der Reihe und dabei, wer am Zug ist: rechts, Partner, links. Beim gewöhnlichen Zug
 * sind alle 0.
 * @var int
 */
const AT_GRAND = 381;
const AT_SCHUPF = 382;
const AT_WISH = 385;
const AT_DRAGON = 386;
const AT_BOMB = 388;
const AT_TURN = 389;

/**
 * Merkmale von Generation 2: eigene Farbbombe (ja, Länge, Rang), Stand der Partie (eigenes Team, Gegner), je Team, ob ihm
 * höchstens so viele Punkte fehlen wie in MISSING, erhaltene Schupfkarten je Geber und Rang.
 * @var int
 */
const AT_FLUSH = 400;
const AT_TOTAL = 403;
const AT_MISSING = 405;
const AT_RECEIVED = 421;

/**
 * Merkmale von Generation 5.1, der Notizzettel: je Mitspieler NOTES Merkmale, worauf er gepasst hat und welchen gewünschten Rang er nicht hat;
 * dahinter, ob noch jemand eine Farbbombe haben kann und bis zu welchem Rang.
 * @var int
 */
const AT_NOTES = 472;
const NOTES = 71;
const AT_FLUSH_LEFT = 685;

/**
 * Merkmale von Generation 5.2, die Zugliste: für die letzten LISTED Züge, der neueste zuerst, je MOVE Merkmale: Spieler (4), Typ (7, keiner = gepasst), eröffnet den Stich,
 * mit Phönix, Länge, Rang (1 bis 15).
 * @var int
 */
const AT_MOVES = 687;
const MOVE = 29;
const LISTED = 20;

/**
 * Grenzen für die Punkte, die bis 1000 fehlen.
 * @var int[]
 */
const MISSING = [50, 100, 150, 200, 300, 400, 500, 700];

/**
 * Die vorhandenen KIs: je Netz eine, dazu die aus TRIALS, deren Netz da ist.
 * @return string[] Namen, ältere zuerst
 */
function net_names(): array
{
    $names = array_map(fn($file) => basename($file, '.bin'), glob(NETS_DIR . '/*.bin') ?: []);
    $names = [...$names, ...array_keys(array_filter(TRIALS, fn($trial) => in_array($trial['net'], $names, true)))];
    natsort($names);
    return array_values($names);
}

/**
 * Stellt ein, mit welchem Netz die KI ab jetzt entscheidet.
 * @param string|null $name Name aus net_names(), null = nichts ändern
 * @return string Name des eingestellten Netzes
 */
function select_net(?string $name = null): string
{
    static $selected = DEFAULT_NET;
    return $selected = $name ?? $selected;
}

/**
 * Lädt das eingestellte Netz.
 * @return float[][][] Das Netz, leer wenn es keins gibt
 */
function load_net(): array
{
    static $nets = [];
    $name = TRIALS[select_net()]['net'] ?? select_net();
    return $nets[$name] ??= is_file(NETS_DIR . "/$name.bin") ? read_net($name) : [];
}

/**
 * Liest ein Netz aus NETS_DIR.
 * @param string $name Name der Dateien
 * @return float[][][] Je Schicht die Zeilen
 */
function read_net(string $name): array
{
    $data = file_get_contents(NETS_DIR . "/$name.bin");
    $net = [];
    $offset = 0;
    foreach (json_decode(file_get_contents(NETS_DIR . "/$name.json"), true)['layers'] as [$rows, $columns]) {
        $layer = [];
        for ($i = 0; $i < $rows; $i++) {
            $layer[] = array_values(unpack("g$columns", $data, $offset));
            $offset += 4 * $columns;
        }
        $net[] = $layer;
    }
    return $net;
}

/**
 * Entscheidet mit dem Netz, was ein Spieler tut: Es bewertet die Spielsituation nach jeder Möglichkeit, die beste gewinnt.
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
 * Wählt den Zug und ob vorher ein kleines Tichu angesagt wird, nie nach einer Ansage des Partners.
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
    if (can_announce_tichu($game, $player) && !$game['announcements'][($player + 2) % 4]) {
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
 * Wählt eine Bombe außer der Reihe.
 * @param array $game Spielstand
 * @param int $player Spieler, der nicht am Zug ist oder gerade den Drachen verschenkt
 * @return string[] Die Karten, leer für keine Bombe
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
    $options = [$none, ...array_map(fn($bomb) => net_features($game, $player, $bomb), $bombs)];
    $best = best_option($options)[0];
    return $best ? $bombs[$best - 1]['cards'] : [];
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
 * Entscheidet über das große Tichu, nie nach einer Ansage des Partners.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return bool Ob er ansagt
 */
function net_grand(array $game, int $player): bool
{
    if ($game['announcements'][($player + 2) % 4]) {
        return false;
    }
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
 * Sucht die längste, bei gleicher Länge höchste Farbbombe.
 * @param string[] $cards Karten
 * @return array{int, int} Länge und höchster Rang, [0, 0] = keine
 */
function best_flush(array $cards): array
{
    $ranks = [];
    foreach ($cards as $card) {
        $ranks[$card[0]][CARD_RANKS[$card]] = true; // Die Farbe ist der erste Buchstabe
    }
    $best = [0, 0];
    foreach ($ranks as $color) {
        $length = 0;
        for ($rank = 2; $rank <= 14; $rank++) {
            $length = isset($color[$rank]) ? $length + 1 : 0;
            if ($length >= 5) {
                $best = max($best, [$length, $rank]);
            }
        }
    }
    return $best;
}

/**
 * Bewertet Spielsituationen.
 * @param array<int, array<int, int>> $options Schlüssel => Merkmale
 * @return array{int, float} Schlüssel der besten Spielsituation und ihr Wert
 */
function best_option(array $options): array
{
    $best = [0, -INF];
    $first = null;
    foreach ($options as $key => $features) {
        $value = net_value(load_net(), $features, $first);
        if ($value > $best[1]) {
            $best = [$key, $value];
        }
    }
    return $best;
}

/**
 * Merkmale der Spielsituation bei einer Entscheidung ohne Zug.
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
 * Rechnet das Netz aus. Eingänge mit 0 werden übersprungen, das spart den größten Teil. Die Möglichkeiten einer Entscheidung unterscheiden sich nur in
 * wenigen Merkmalen: Ab der zweiten rechnet die erste Schicht nur die Unterschiede.
 * @param float[][][] $net Netz
 * @param array<int, int|float> $values Merkmale, ohne die mit 0
 * @param array{array<int, int|float>, float[]}|null $first Merkmale und Summen der ersten Möglichkeit; ist es null, wird es hier gefüllt
 * @return float Wie gut die Spielsituation für das eigene Team ist
 */
function net_value(array $net, array $values, ?array &$first = null): float
{
    $rows = $net[0];
    $known = $first[0] ?? [];
    $sums = $first[1] ?? array_last($rows); // die letzte Zeile sind die Schwellen
    $inputs = count($rows) - 1; // Ältere Netze kennen die hinteren Merkmale nicht
    foreach ($values as $input => $value) {
        $change = $value - ($known[$input] ?? 0);
        if ($change && $input < $inputs) {
            foreach ($rows[$input] as $output => $weight) {
                $sums[$output] += $change * $weight;
            }
        }
    }
    foreach ($known as $input => $value) {
        if (!isset($values[$input]) && $input < $inputs) {
            foreach ($rows[$input] as $output => $weight) {
                $sums[$output] -= $value * $weight;
            }
        }
    }
    $first ??= [$values, $sums];

    for ($layer = 1; $layer < count($net); $layer++) {
        $values = $sums;
        $rows = $net[$layer];
        $sums = array_last($rows);
        foreach ($values as $input => $value) {
            if ($value > 0) { // ReLU
                foreach ($rows[$input] as $output => $weight) {
                    $sums[$output] += $value * $weight;
                }
            }
        }
    }
    return $sums[0];
}

/**
 * Merkmale der Spielsituation, nachdem der Spieler den Zug gemacht hat. Benutzt nur, was der Spieler weiß. Plätze zählen relativ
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

    // Farbbombe, die auf der Hand bleibt; Stand der Partie in Zehnern, um 1000 verschoben; erhaltene Karten
    [$x[AT_FLUSH + 1], $x[AT_FLUSH + 2]] = best_flush($rest);
    $x[AT_FLUSH] = (int)($x[AT_FLUSH + 1] > 0);
    $total = total_score($game);
    foreach ([0, 1] as $i) {
        $points = $total[($player + $i) % 2];
        $x[AT_TOTAL + $i] = max(0, min(255, (int)floor(($points + 1000) / 10)));
        foreach (MISSING as $k => $missing) {
            $x[AT_MISSING + count(MISSING) * $i + $k] = (int)(1000 - $points <= $missing);
        }
    }
    foreach ($game['received'][$player] as $i => $card) {
        $x[AT_RECEIVED + 17 * $i + CARD_RANKS[$card]] = 1;
    }
    return array_filter($x + note_features($game, $player) + move_features($game, $player));
}

/**
 * Der Notizzettel. Je Mitspieler die niedrigste Einzelkarte (1 bis 14), auf die er gepasst hat, vom Partner und vom Gegner; ebenso das
 * niedrigste Paar (2 bis 14); Drilling, Straße, Treppe, Full House als 15 - Rang (je niedriger, desto mehr verrät es, 0 = nie
 * gepasst); der gewünschte Rang (2 bis 14), wenn er ihn nicht haben kann.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return array<int, int> Nummer => Wert
 */
function note_features(array $game, int $player): array
{
    $x = [];
    $most = 0; // Karten des Mitspielers mit den meisten
    foreach ([1, 2, 3] as $i) {
        $other = ($player + $i) % 4;
        $start = AT_NOTES + NOTES * ($i - 1);
        // Runden, die vor diesem Stand begonnen haben, kennen noch keine Notizen
        foreach ($game['lowest'][$other] ?? [] as $type => $rank) {
            match ($type) {
                'single0' => $x[$start + $rank - 1] = 1,
                'single1' => $x[$start + 14 + $rank - 1] = 1,
                'pair0' => $x[$start + 28 + $rank - 2] = 1,
                'pair1' => $x[$start + 41 + $rank - 2] = 1,
                'triple' => $x[$start + 54] = 15 - $rank,
                'street' => $x[$start + 55] = 15 - $rank,
                'stair' => $x[$start + 56] = 15 - $rank,
                'fullhouse' => $x[$start + 57] = 15 - $rank,
            };
        }
        if ($game['without'][$other] ?? 0) {
            $x[$start + 58 + $game['without'][$other] - 2] = 1;
        }
        $most = max($most, count($game['hands'][$other]));
    }
    if ($most >= 5) {
        $highest = highest_flush(array_diff(other_cards($game['played']), $game['hands'][$player]));
        $x[AT_FLUSH_LEFT] = (int)($highest > 0);
        $x[AT_FLUSH_LEFT + 1] = $highest;
    }
    return $x;
}

/**
 * Die Zugliste: die letzten Züge der Runde.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return array<int, int> Nummer => Wert
 */
function move_features(array $game, int $player): array
{
    $x = [];
    foreach (array_slice($game['moves'] ?? [], 0, LISTED) as $i => $move) {
        $start = AT_MOVES + MOVE * $i;
        $x[$start + ($move['player'] - $player + 4) % 4] = 1;
        if ($move['type']) {
            $x[$start + 4 + array_search($move['type'], ['bomb', 'street', 'fullhouse', 'stair', 'triple', 'pair', 'single'], true)] = 1;
            $x[$start + 11] = (int)$move['leads'];
            $x[$start + 12] = (int)$move['phoenix'];
            $x[$start + 13] = $move['length'];
            if ($move['rank']) {
                $x[$start + 13 + $move['rank']] = 1;
            }
        }
    }
    return $x;
}

/**
 * Sucht den höchsten Rang, bis zu dem fünf Karten einer Farbe hintereinander reichen.
 * @param string[] $cards Karten
 * @return int Der Rang, 0 = keine Farbbombe möglich
 */
function highest_flush(array $cards): int
{
    $ranks = [];
    foreach ($cards as $card) {
        $ranks[$card[0]][CARD_RANKS[$card]] = true; // Die Farbe ist der erste Buchstabe
    }
    for ($top = 14; $top >= 6; $top--) {
        foreach ($ranks as $color) {
            if (array_all(range($top - 4, $top), fn($rank) => isset($color[$rank]))) {
                return $top;
            }
        }
    }
    return 0;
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
