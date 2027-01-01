<?php

/**
 * Probespieler: Er verteilt die fremden Karten viele Male zufällig, spielt die besten Züge des Netzes damit bis zum Ende der Runde
 * durch und weicht vom Netz nur ab, wenn ein anderer Zug deutlich besser abschneidet. Das gilt für seine Züge samt kleinem Tichu, alles
 * andere entscheidet das Netz.
 * Gleicht ai/training/lib/montecarlo.py.
 */

require_once __DIR__ . '/net.php';

/**
 * Probespiele je Zug für die KIs, die vorausrechnen; die übrigen spielen nur mit ihrem Netz.
 * @var array<string, int>
 */
const TRIALS = ['tichu-316k-v3' => 30];

/**
 * So lange denkt er höchstens über einen Zug nach. Danach gilt, was er bis dahin weiß.
 * @var float Sekunden
 */
const MAX_THINKING = 3.0;

/**
 * So oft wird neu gemischt, wenn eine Verteilung nicht zu einem unerfüllten Wunsch passt.
 * @var int
 */
const DEAL_TRIES = 20;

/**
 * Ermittelt, ob die eingestellte KI (select_net()) bei dieser Entscheidung vorausrechnet.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return bool true, wenn er am Zug ist und mehr als eine Möglichkeit hat
 */
function needs_trials(array $game, int $player): bool
{
    return isset(TRIALS[select_net()]) && load_net() && (pending_actions($game)[$player] ?? null) === 'play'
        && count(playable_for($game, $player)) > 1;
}

/**
 * Wählt den Zug: Alle Kandidaten kurz prüfen, die schlechtere Hälfte streichen, den Rest länger prüfen und so weiter.
 * @param array $game Spielstand
 * @param int $player Spieler am Zug
 * @param int $budget Probespiele für alle Züge zusammen
 * @param float $seconds Danach bricht er ab, auch mitten in einem Probespiel
 * @param int $top So viele Züge prüft er höchstens
 * @param float $limit So viele Standardfehler muss der Vorteil gegenüber der Wahl des Netzes betragen
 * @return array{array{string, mixed}, int} Aktion und Wert wie bei net_play() und die Zahl der Probespiele
 */
function montecarlo_play(array $game, int $player, int $budget, float $seconds, int $top = 6, float $limit = 2.5): array
{
    $end = hrtime(true) + $seconds * 1e9;
    $moves = find_moves($game, $player, $top);
    $alive = array_keys($moves);
    $results = array_fill(0, count($moves), []);
    $trials = 0;
    for ($stages = (int)ceil(log(count($moves), 2)); $stages > 0; $stages--) {
        $rounds = max(1, intdiv($budget - $trials, $stages * count($alive)));
        for ($i = 0; $i < $rounds && $trials + count($alive) <= $budget; $i++) {
            $world = redeal($game, $player);
            foreach ($alive as $j) {
                $points = try_move($world, $player, $moves[$j], $end);
                if ($points === null) {
                    break 3;
                }
                $results[$j][] = $points;
                $trials++;
            }
        }
        if (count($alive) > 2 && $results[0]) {
            // Die Wahl des Netzes steht vorn und bleibt immer dabei
            $others = array_slice($alive, 1);
            usort($others, fn($a, $b) => array_sum($results[$b]) <=> array_sum($results[$a]));
            $alive = [0, ...array_slice($others, 0, intdiv(count($alive) + 1, 2) - 1)];
        }
    }
    [$best, $gain] = [0, 0.0];
    foreach ($results as $j => $points) {
        $n = count($points);
        if ($j && $n >= 3) {
            $changes = array_map(fn($a, $b) => $a - $b, $points, array_slice($results[0], 0, $n));
            $mean = array_sum($changes) / $n;
            $spread = sqrt(array_sum(array_map(fn($change) => ($change - $mean) ** 2, $changes)) / $n);
            if ($mean > $gain && $mean > $limit * $spread / sqrt($n - 1)) {
                [$best, $gain] = [$j, $mean];
            }
        }
    }
    return [$moves[$best]['announce'] ? ['tichu', null] : ['play', $moves[$best]['cards']], $trials];
}

/**
 * Die besten Züge nach den Noten des Netzes, jeder ohne und, falls erlaubt, mit kleinem Tichu.
 * @param array $game Spielstand
 * @param int $player Spieler am Zug
 * @param int $top So viele höchstens
 * @return array{cards: string[], announce: bool, value: float}[] Bester zuerst
 */
function find_moves(array $game, int $player, int $top): array
{
    $moves = [];
    $first = null;
    $options = playable_for($game, $player);
    $may = can_announce_tichu($game, $player) && !$game['announcements'][($player + 2) % 4];
    foreach ($may ? [false, true] : [false] as $announce) {
        $game['announcements'][$player] = $announce ? 1 : $game['announcements'][$player];
        foreach ($options as $option) {
            if ($option['cards'] || !$announce) {
                $value = net_value(load_net(), net_features($game, $player, $option), $first);
                $moves[] = ['cards' => $option['cards'], 'announce' => $announce, 'value' => $value];
            }
        }
    }
    usort($moves, fn($a, $b) => $b['value'] <=> $a['value']);
    return array_slice($moves, 0, $top);
}

/**
 * Verteilt die fremden Karten neu, passend zu dem, was der Spieler weiß: Kartenzahl der anderen, seine eigenen Schupfkarten und wer
 * einen gewünschten Rang nicht hatte.
 * @param array $game Spielstand
 * @param int $player Der Spieler, der nachdenkt
 * @return array Neuer Spielstand
 */
function redeal(array $game, int $player): array
{
    $unseen = array_diff(other_cards($game['played']), $game['hands'][$player]);
    $fixed = [];
    foreach ($game['given'][$player] as $i => $card) {
        // Die eigene Schupfkarte ist noch nicht gespielt, also hat er sie noch
        $fixed[($player + 1 + $i) % 4] = in_array($card, $unseen, true) ? [$card] : [];
    }
    $pool = array_values(array_diff($unseen, ...$fixed));
    $hands = $game['hands'];
    for ($try = 0; $try < DEAL_TRIES; $try++) {
        shuffle($pool);
        $at = 0;
        $good = true;
        foreach ($fixed as $other => $known) {
            $need = count($hands[$other]) - count($known);
            $hand = [...$known, ...array_slice($pool, $at, $need)];
            $at += $need;
            $game['hands'][$other] = sort_cards($hand);
            $good = $good && !($game['without'][$other] && has_rank($hand, $game['without'][$other]));
        }
        if ($good) {
            break;
        }
    }
    // Was die anderen untereinander geschupft haben, weiß er nicht. Das Netz fragt danach, also wird es geraten: dem Partner eher hoch,
    // Gegnern eher niedrig.
    $played = [[], [], [], []];
    foreach ($game['log'] as $entry) {
        if ($entry['action'] === 'play') {
            array_push($played[$entry['player']], ...$entry['value']);
        }
    }
    $used = $game['given'][$player];
    foreach ([1, 2, 3] as $i) {
        $giver = ($player + $i) % 4;
        foreach ([0, 1, 2] as $step) {
            $taker = ($giver + 1 + $step) % 4;
            if ($taker === $player) {
                continue;
            }
            $cards = array_values(array_diff([...$game['hands'][$taker], ...$played[$taker]], $used));
            $drawn = array_map(fn() => pick($cards), [1, 2, 3]);
            usort($drawn, fn($a, $b) => CARD_RANKS[$a] <=> CARD_RANKS[$b]);
            $card = $drawn[$step === 1 ? 2 : 0];
            $game['given'][$giver][$step] = $card;
            $game['received'][$taker][2 - $step] = $card;
            $used[] = $card;
        }
    }
    return $game;
}

/**
 * Spielt einen Zug und dann die Runde mit dem Netz auf allen Plätzen zu Ende.
 * @param array $game Spielstand aus redeal()
 * @param int $player Spieler am Zug
 * @param array{cards: string[], announce: bool} $move Zug aus find_moves()
 * @param float $end Zeit (hrtime(true)), zu der er abbricht
 * @return int|null Punktdifferenz der Runde aus Sicht des Spielers, null = die Zeit ist um
 */
function try_move(array $game, int $player, array $move, float $end = INF): ?int
{
    if ($move['announce']) {
        $game = announce_tichu($game, $player);
    }
    $game = play_cards($game, $player, $move['cards']);
    while ($game['turn'] >= 0) {
        if (hrtime(true) >= $end) {
            return null;
        }
        // Dieselbe Reihenfolge wie next_step() in tables.php: Wer nicht gefragt ist, könnte eine Bombe werfen
        foreach ([...array_diff([0, 1, 2, 3], [$game['turn']]), $game['turn']] as $other) {
            $step = $other === $game['turn'] || may_have_bomb($game['hands'][$other]) ? net_action($game, $other) : null;
            if ($step) {
                $game = apply_action($game, $other, ...$step);
                break;
            }
        }
    }
    $score = array_last($game['score']);
    return $score[$player % 2] - $score[1 - $player % 2];
}

/**
 * Ermittelt schnell, ob eine Hand eine Bombe enthalten könnte.
 * @param string[] $cards Handkarten
 * @return bool false, wenn sicher keine dabei ist
 */
function may_have_bomb(array $cards): bool
{
    return count($cards) >= 4
        && (max(array_count_values(array_map(fn($card) => CARD_RANKS[$card], $cards))) === 4 || best_flush($cards)[0] > 0);
}
