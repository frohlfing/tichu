<?php

/**
 * Spielablauf. Der Spielstand ist ein Array, das sich als JSON speichern lässt; apply_action() macht aus dem Stand und
 * der Aktion eines Spielers den neuen Stand. Hier wartet nichts und hier wird nichts gespeichert: Wer als Nächstes
 * gefragt ist, sagt pending_actions().
 *
 * Die Spieler heißen 0 bis 3 in der Reihenfolge, in der sie am Zug sind: +1 ist der rechte Gegner, +2 der Partner, +3
 * der linke Gegner.
 * Team 0 sind die Spieler 0 und 2, Team 1 die Spieler 1 und 3.
 *
 * Felder des Spielstands (Listen mit vier Einträgen gelten je Spieler):
 *   phase          schupf (großes Tichu und Schupfen), play, wish, take (Stich einkassieren), dragon (Stich
 *                  verschenken), roundover, gameover
 *   turn           Spieler, der am Zug ist bzw. gefragt wird; -1 beim Schupfen und nach der Runde
 *   hands          Handkarten, absteigend
 *   stock          die sechs Karten, die es erst nach der Entscheidung über das große Tichu gibt
 *   announcements  0 = nichts, 1 = kleines Tichu, 2 = großes Tichu
 *   given          abgegebene Karten [an rechts, an Partner, an links], leer vor dem Schupfen
 *   received       erhaltene Karten [von rechts, vom Partner, von links], leer vor dem Tausch
 *   trick          Züge im Stich, auch gepasste: {player, type, rank, cards}
 *   wish           offener Wunsch (Rang 2 bis 14) oder 0
 *   played         gespielte Karten der Runde
 *   points         Punkte aus Stichen, nach der Runde das Ergebnis samt Tichu
 *   finished       Spieler ohne Karten, in der Reihenfolge des Ausscheidens
 *   lowest         je Spieler das Niedrigste, worauf er gepasst hat: Typ => Rang, Einzelkarten und Paare getrennt nach
 *                  Partner (single0, pair0) und Gegner (single1, pair1)
 *   without        je Spieler der gewünschte Rang, wenn er ihn nicht haben kann, sonst 0
 *   moves          alle Züge der Runde für die KI, der neueste zuerst: {player, type (leer = gepasst), rank, length, leads, phoenix}
 *   log            was in der Runde für alle sichtbar geschah: {player, action, value}
 *   score          Ergebnis je Runde [Team 0, Team 1]
 *
 * Hausregeln: Das kleine Tichu gibt es erst nach dem Schupfen und nur, bis der Erste fertig ist. Bei Gleichstand ab 1000 Punkten folgt eine weitere Runde.
 * Die einstellbaren Hausregeln prüft tables.php (DEFAULT_OPTIONS).
 */

require_once __DIR__ . '/combinations.php';

/**
 * Punkte, ab denen eine Partie entschieden ist.
 * @var int
 */
const WINNING_SCORE = 1000;

/** Die Aktion ist jetzt nicht erlaubt; die Meldung ist für den Spieler gedacht. */
class GameException extends RuntimeException
{
}

/**
 * Beginnt eine Partie mit der ersten Runde.
 * @return array Der Spielstand
 */
function new_game(): array
{
    return start_round(['score' => []]);
}

/**
 * Mischt und teilt für eine neue Runde aus.
 * @param array $game Spielstand, gebraucht wird nur score
 * @param string[]|null $deck Gemischtes Deck (für Tests), sonst wird gemischt; je Spieler 14 Karten hintereinander
 * @return array Der neue Spielstand
 */
function start_round(array $game, ?array $deck = null): array
{
    $deck ??= new Random\Randomizer()->shuffleArray(array_keys(CARD_RANKS));
    $portions = array_chunk($deck, 14);
    return [
        'phase' => 'schupf',
        'turn' => -1,
        'hands' => array_map(fn($cards) => sort_cards(array_slice($cards, 0, 8)), $portions),
        'stock' => array_map(fn($cards) => array_slice($cards, 8), $portions),
        'announcements' => [0, 0, 0, 0],
        'given' => [[], [], [], []],
        'received' => [[], [], [], []],
        'trick' => [],
        'wish' => 0,
        'played' => [],
        'points' => [0, 0, 0, 0],
        'finished' => [],
        'lowest' => [[], [], [], []],
        'without' => [0, 0, 0, 0],
        'moves' => [],
        'log' => [],
        'score' => $game['score'],
    ];
}

/**
 * Wer gerade gefragt ist und wozu: grand (großes Tichu?), schupf, play, wish, dragon oder take. "take" braucht keine
 * Entscheidung; der Server führt es nach einer Pause aus, in der noch eine Bombe fallen kann.
 * @param array $game Spielstand
 * @return array<int, string> Spieler => Aktion; leer nach der Runde
 */
function pending_actions(array $game): array
{
    if ($game['phase'] === 'schupf') {
        $pending = [];
        for ($player = 0; $player < 4; $player++) {
            if ($game['stock'][$player]) {
                $pending[$player] = 'grand';
            } elseif (!$game['given'][$player]) {
                $pending[$player] = 'schupf';
            }
        }
        return $pending;
    }
    return $game['turn'] >= 0 ? [$game['turn'] => $game['phase']] : [];
}

/**
 * Reihenfolge, in der die KIs gefragt werden: erst alle, die nicht gefragt sind, denn sie könnten eine Bombe werfen. Sie
 * kommen in der Zugreihenfolge dran, beginnend nach dem Spieler am Zug.
 * @param array $game Spielstand
 * @return int[] Alle vier Spieler
 */
function asking_order(array $game): array
{
    $pending = array_keys(pending_actions($game));
    $order = array_map(fn($i) => ($game['turn'] + $i) % 4, [1, 2, 3, 4]);
    return [...array_diff($order, $pending), ...$pending];
}

/**
 * Führt die Aktion eines Spielers aus.
 *
 *   grand   bool      großes Tichu ansagen oder nicht
 *   schupf  string[]  Karten [an rechts, an Partner, an links]
 *   tichu   –         kleines Tichu ansagen, auch wenn man nicht am Zug ist
 *   play    string[]  Karten spielen, leer = passen; eine Bombe auch, wenn man nicht am Zug ist
 *   wish    int       gewünschter Rang (2 bis 14) oder 0 = kein Wunsch
 *   dragon  int       Gegner, der den Stich mit dem Drachen bekommt
 *   take    –         Stich einkassieren
 *
 * @param array $game Spielstand
 * @param int $player Spieler (0 bis 3)
 * @param string $action Aktion
 * @param mixed $value Wert zur Aktion, ungeprüft
 * @return array Der neue Spielstand
 * @throws GameException wenn die Aktion nicht erlaubt ist
 */
function apply_action(array $game, int $player, string $action, mixed $value = null): array
{
    if ($action === 'tichu') {
        return announce_tichu($game, $player);
    }
    if ($action === 'play') {
        return play_cards($game, $player, $value);
    }
    if ((pending_actions($game)[$player] ?? '') !== $action) {
        throw new GameException('Das geht gerade nicht.');
    }
    return match ($action) {
        'grand' => decide_grand($game, $player, $value),
        'schupf' => give_cards($game, $player, $value),
        'wish' => make_wish($game, $player, $value),
        'dragon' => give_dragon_away($game, $player, $value),
        'take' => take_trick($game, $player),
    };
}

/**
 * Entscheidung über das große Tichu; danach gibt es die restlichen Karten.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @param mixed $announce true für die Ansage
 * @return array Der neue Spielstand
 * @throws GameException bei einem ungültigen Wert
 */
function decide_grand(array $game, int $player, mixed $announce): array
{
    if (!is_bool($announce)) {
        throw new GameException('Großes Tichu: ja oder nein?');
    }
    if ($announce) {
        $game['announcements'][$player] = 2;
        $game['log'][] = ['player' => $player, 'action' => 'grand', 'value' => true];
    }
    $game['hands'][$player] = sort_cards([...$game['hands'][$player], ...$game['stock'][$player]]);
    $game['stock'][$player] = [];
    return $game;
}

/**
 * Schupfen. Sobald alle vier abgegeben haben, werden die Karten getauscht, und der Spieler mit dem Mah Jong beginnt.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @param mixed $cards Karten [an rechts, an Partner, an links]
 * @return array Der neue Spielstand
 * @throws GameException wenn es nicht drei verschiedene eigene Karten sind
 */
function give_cards(array $game, int $player, mixed $cards): array
{
    if (!is_card_list($cards) || count($cards) !== 3 || count(array_intersect($game['hands'][$player], $cards)) !== 3) {
        throw new GameException('Zum Schupfen gehören drei eigene Karten.');
    }
    $game['given'][$player] = array_values($cards);
    $game['hands'][$player] = array_values(array_diff($game['hands'][$player], $cards));
    if (pending_actions($game)) {
        return $game;
    }

    for ($i = 0; $i < 4; $i++) {
        $game['received'][$i] = [$game['given'][($i + 1) % 4][2], $game['given'][($i + 2) % 4][1],
            $game['given'][($i + 3) % 4][0]];
        $game['hands'][$i] = sort_cards([...$game['hands'][$i], ...$game['received'][$i]]);
    }
    $game['phase'] = 'play';
    $game['turn'] = array_find_key($game['hands'], fn($hand) => in_array('Ma', $hand, true));
    return $game;
}

/**
 * Kleines Tichu: nach dem Schupfen, solange der Spieler noch keine Karte gespielt hat und niemand fertig ist.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return array Der neue Spielstand
 * @throws GameException wenn die Ansage nicht (mehr) möglich ist
 */
function announce_tichu(array $game, int $player): array
{
    if (!can_announce_tichu($game, $player)) {
        throw new GameException('Tichu kann nicht mehr angesagt werden.');
    }
    $game['announcements'][$player] = 1;
    $game['log'][] = ['player' => $player, 'action' => 'tichu', 'value' => true];
    return $game;
}

/**
 * Ermittelt, ob der Spieler jetzt ein kleines Tichu ansagen darf.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return bool true, wenn die Ansage möglich ist
 */
function can_announce_tichu(array $game, int $player): bool
{
    return $game['turn'] >= 0 && !$game['finished'] && count($game['hands'][$player]) === 14 && !$game['announcements'][$player];
}

/**
 * Was der Spieler jetzt spielen darf: am Zug alles, was auf den Stich passt, sonst nur Bomben auf einen fremden oder
 * den eigenen Stich.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return array{type: string, rank: int|float, cards: string[]}[] Die Kombinationen, Passen zuerst (falls erlaubt)
 */
function playable_for(array $game, int $player): array
{
    $top = top_play($game);
    if ($game['phase'] === 'play' && $game['turn'] === $player) {
        return playable_combinations(build_combinations($game['hands'][$player]), $top, $game['wish']);
    }
    if (!$top || !in_array($game['phase'], ['play', 'take', 'dragon'], true) || is_round_decided($game)) {
        return [];
    }
    return array_values(array_filter(playable_combinations(build_combinations($game['hands'][$player]), $top),
        fn($combination) => $combination['type'] === 'bomb'));
}

/**
 * Schlägt einen Zug vor: die längste Kombination, darunter die rangniedrigste. Bomben werden nicht zerrissen und nur
 * vorgeschlagen, wenn sonst nichts geht.
 * @param array{type: string, rank: int|float, cards: string[]}[] $playable Spielbare Kombinationen (playable_for())
 * @return string[] Die Karten, leer wenn nur Passen bleibt
 */
function suggest_play(array $playable): array
{
    $isBomb = fn($combination) => $combination['type'] === 'bomb';
    $bombCards = array_merge(...array_column(array_filter($playable, $isBomb), 'cards'));
    $candidates = array_filter($playable, fn($combination) => $combination['cards']
        && ($isBomb($combination) || !array_intersect($combination['cards'], $bombCards)));
    usort($candidates, fn($a, $b) => $isBomb($a) <=> $isBomb($b)
        ?: count($b['cards']) <=> count($a['cards'])
        ?: $a['rank'] <=> $b['rank']);
    return $candidates[0]['cards'] ?? [];
}

/**
 * Spielt Karten oder passt.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @param mixed $cards Karten, leer für Passen
 * @return array Der neue Spielstand
 * @throws GameException wenn die Karten jetzt nicht gespielt werden dürfen
 */
function play_cards(array $game, int $player, mixed $cards): array
{
    $combination = is_card_list($cards) ? find_combination(playable_for($game, $player), $cards) : null;
    if (!$combination) {
        throw new GameException($cards === [] ? 'Passen geht gerade nicht.' : 'Diese Karten passen gerade nicht.');
    }
    $cards = $combination['cards'];
    $game = take_notes($game, $player, $combination);
    $game['trick'][] = ['player' => $player, ...$combination];
    $game['log'][] = ['player' => $player, 'action' => 'play', 'value' => $cards];
    if (!$cards) {
        return next_turn($game);
    }

    $game['turn'] = $player; // Eine Bombe holt das Zugrecht.
    $game['hands'][$player] = array_values(array_diff($game['hands'][$player], $cards));
    $game['played'] = [...$game['played'], ...$cards];
    if (!$game['hands'][$player]) {
        $game['finished'][] = $player;
    }
    if ($game['wish'] && has_rank($cards, $game['wish'])) {
        $game['wish'] = 0;
    }

    if (is_round_decided($game)) {
        if ($cards === ['Dr'] && !is_double_victory($game)) {
            $game['phase'] = 'dragon';
            return $game;
        }
        return take_trick($game, $player);
    }
    if (in_array('Ma', $cards, true)) {
        $game['phase'] = 'wish';
        return $game;
    }
    if ($cards === ['Hu']) {
        $game['trick'] = [];
        return lead_from($game, ($player + 2) % 4);
    }
    return next_turn($game);
}

/**
 * Hält für die KI fest, was ein Zug für alle sichtbar verrät: worauf jemand passt und welchen Rang er nicht hat; dazu der Zug selbst.
 * @param array $game Spielstand vor dem Zug
 * @param int $player Spieler
 * @param array{type: string, rank: int|float, cards: string[]} $play Zug aus playable_for()
 * @return array Der Spielstand mit den Notizen
 */
function take_notes(array $game, int $player, array $play): array
{
    $top = top_play($game);
    $wish = $game['wish'];
    // Mit einer einzelnen Karte des gewünschten Rangs hätte er den Wunsch erfüllen müssen; eine Bombe darf er immer werfen.
    if ($wish && !has_rank($play['cards'], $wish) && $play['type'] !== 'bomb' && $game['phase'] === 'play' && $game['turn'] === $player
        && (!$top || $top['type'] === 'single' && $wish > $top['rank'])) {
        $game['without'][$player] = $wish;
    }
    if (!$play['cards'] && $top['type'] !== 'bomb' && $top['cards'] !== ['Dr']) {
        $type = $top['type'] . (in_array($top['type'], ['single', 'pair'], true) ? ($top['player'] + $player) % 2 : '');
        $game['lowest'][$player][$type] = min((int)$top['rank'], $game['lowest'][$player][$type] ?? 14);
    }
    $move = ['player' => $player, 'type' => $play['cards'] ? $play['type'] : '', 'rank' => (int)$play['rank'], 'length' => count($play['cards']),
        'leads' => !$top, 'phoenix' => in_array('Ph', $play['cards'], true)];
    $game['moves'] = [$move, ...$game['moves'] ?? []];
    return $game;
}

/**
 * Wunsch nach dem Mah Jong.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @param mixed $rank Gewünschter Rang, 0 = kein Wunsch
 * @return array Der neue Spielstand
 * @throws GameException wenn es kein Rang von 2 bis As ist
 */
function make_wish(array $game, int $player, mixed $rank): array
{
    if (!is_int($rank) || $rank < 0 || $rank === 1 || $rank > 14) {
        throw new GameException('Wünschen kann man sich 2 bis As.');
    }
    $game['wish'] = $rank;
    $game['log'][] = ['player' => $player, 'action' => 'wish', 'value' => $rank];
    return next_turn($game);
}

/**
 * Verschenkt den mit dem Drachen gewonnenen Stich.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @param mixed $recipient Gegner, der den Stich bekommt
 * @return array Der neue Spielstand
 * @throws GameException wenn es kein Gegner ist
 */
function give_dragon_away(array $game, int $player, mixed $recipient): array
{
    if (!in_array($recipient, [($player + 1) % 4, ($player + 3) % 4], true)) {
        throw new GameException('Den Drachen bekommt einer der Gegner.');
    }
    return take_trick($game, $recipient);
}

/**
 * Räumt den Stich ab. Danach spielt der aus, dem er gehörte, oder die Runde wird gewertet.
 * @param array $game Spielstand
 * @param int $recipient Spieler, der die Punkte bekommt
 * @return array Der neue Spielstand
 */
function take_trick(array $game, int $recipient): array
{
    $owner = top_play($game)['player'];
    $game['points'][$recipient] += card_points(array_merge(...array_column($game['trick'], 'cards')));
    $game['trick'] = [];
    $game['log'][] = ['player' => $owner, 'action' => 'take', 'value' => $recipient];
    return is_round_decided($game) ? finish_round($game) : lead_from($game, $owner);
}

/**
 * Gibt das Anspiel an den Spieler oder, wenn er keine Karten mehr hat, an den nächsten mit Karten.
 * @param array $game Spielstand
 * @param int $player Spieler
 * @return array Der neue Spielstand
 */
function lead_from(array $game, int $player): array
{
    while (!$game['hands'][$player]) {
        $player = ($player + 1) % 4;
    }
    $game['turn'] = $player;
    $game['phase'] = 'play';
    return $game;
}

/**
 * Gibt den Zug weiter, vorbei an Spielern ohne Karten. Kommt er zu dem zurück, dem der Stich gehört, haben alle gepasst.
 * @param array $game Spielstand mit einem Stich auf dem Tisch
 * @return array Der neue Spielstand
 */
function next_turn(array $game): array
{
    $top = top_play($game);
    do {
        $game['turn'] = ($game['turn'] + 1) % 4;
    } while (!$game['hands'][$game['turn']] && $game['turn'] !== $top['player']);
    $game['phase'] = match (true) {
        $game['turn'] !== $top['player'] => 'play',
        $top['cards'] === ['Dr'] => 'dragon',
        default => 'take',
    };
    return $game;
}

/**
 * Wertet die Runde und stellt fest, ob die Partie entschieden ist.
 * @param array $game Spielstand nach dem letzten Stich
 * @return array Der neue Spielstand
 */
function finish_round(array $game): array
{
    $winner = $game['finished'][0];
    if (is_double_victory($game)) {
        $game['points'] = [0, 0, 0, 0];
        $game['points'][$winner] = 200;
    } else {
        // Der Letzte gibt seine Handkarten den Gegnern und seine Stiche dem Sieger.
        $loser = array_find_key($game['hands'], fn($hand) => $hand !== []);
        $game['points'][($loser + 1) % 4] += card_points($game['hands'][$loser]);
        $points = $game['points'][$loser];
        $game['points'][$loser] = 0;
        $game['points'][$winner] += $points;
    }
    foreach ($game['announcements'] as $player => $announcement) {
        $game['points'][$player] += ($player === $winner ? 100 : -100) * $announcement;
    }
    $game['score'][] = [$game['points'][0] + $game['points'][2], $game['points'][1] + $game['points'][3]];

    [$team0, $team1] = total_score($game);
    $game['phase'] = max($team0, $team1) >= WINNING_SCORE && $team0 !== $team1 ? 'gameover' : 'roundover';
    $game['turn'] = -1;
    return $game;
}

/**
 * Oberste Kombination im Stich mit ihrem Spieler.
 * @param array $game Spielstand
 * @return array{player: int, type: string, rank: int|float, cards: string[]}|null null, wenn kein Stich liegt
 */
function top_play(array $game): ?array
{
    return array_find(array_reverse($game['trick']), fn($play) => $play['cards'] !== []);
}

/**
 * Ermittelt, ob beide Spieler eines Teams als Erste fertig wurden.
 * @param array $game Spielstand
 * @return bool true beim Doppelsieg
 */
function is_double_victory(array $game): bool
{
    return count($game['finished']) === 2 && ($game['finished'][0] + 2) % 4 === $game['finished'][1];
}

/**
 * Ermittelt, ob die Runde gelaufen ist: Doppelsieg, oder nur noch ein Spieler hat Karten.
 * @param array $game Spielstand
 * @return bool true, wenn niemand mehr spielen darf
 */
function is_round_decided(array $game): bool
{
    return count($game['finished']) === 3 || is_double_victory($game);
}

/**
 * Punktestand der Partie.
 * @param array $game Spielstand
 * @return array{int, int} Punkte von Team 0 und Team 1
 */
function total_score(array $game): array
{
    return [array_sum(array_column($game['score'], 0)), array_sum(array_column($game['score'], 1))];
}
