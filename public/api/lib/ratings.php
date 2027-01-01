<?php

/**
 * Tilo: die Spielstärke von Menschen und KI als Zahl von 0 (Zufallsspieler) bis 100 (Hellseher).
 *
 * Die Zahl sagt, wie viele von 100 Partien zwei solche Spieler ungefähr gegen zwei Spieler mit 50 Tilo gewinnen; 50 ist
 * tichu-316k-v1. Gerechnet wird wie bei Elo mit einer Stärke ohne Grenzen (0 = 50 Tilo): Ein Team ist so stark wie der
 * Durchschnitt der Partner, und aus dem Abstand der Teams folgt ihre Gewinnchance. Nach jeder Partie steigt oder sinkt
 * die Stärke, je nachdem, wie überraschend das Ergebnis war. Es zählt nur, wer gewonnen hat, nicht die Punkte.
 *
 * Kennung eines Spielers ist sein Name. Die Werte stehen in data/online/ratings.json, jede gewertete Partie dazu als
 * Zeile in data/online/games.jsonl.
 */

require_once __DIR__ . '/records.php';

/**
 * Tilo eines neuen Spielers, etwa der Durchschnitt der Brettspielwelt.
 * @var int
 */
const START_TILO = 40;

/**
 * So viele Partien lang gilt die Zahl eines Spielers als vorläufig.
 * @var int
 */
const PROVISIONAL_GAMES = 50;

/**
 * Stufen, höchste zuerst: ab diesem Tilo der Name. Ab 90 folgen Schummler und 100 Hellseher, die verdeckte Karten sehen;
 * am Tisch spielen sie nicht.
 * @var array<int, string>
 */
const TILO_LEVELS = [80 => 'Großmeister', 70 => 'Meister', 60 => 'Profi', 50 => 'Experte', 40 => 'Durchschnittsspieler',
    30 => 'Hobbyspieler', 20 => 'Gelegenheitsspieler', 10 => 'Anfänger', 5 => 'Neuling', 0 => 'Zufall'];

/**
 * Gemessene Siege je 100 Partien allein neben drei Spielern tichu-316k-v1 (ai/training/scale.py). Die KI behält ihre
 * Stärke; mit einer anderen KI am Tisch wird nicht gewertet.
 * @var array<string, float>
 */
const NET_WINS = ['tichu-316k-v1' => 50.0, 'tichu-316k-v2' => 53.35, 'tichu-316k-v3' => 54.83];

/**
 * Rechnet eine Stärke in Tilo um.
 * @param float $strength Stärke, 0 = 50 Tilo
 * @return float Tilo, 0 bis 100
 */
function strength_to_tilo(float $strength): float
{
    return 100 / (1 + exp(-$strength));
}

/**
 * Stärke einer KI. Bei der Messung war nur einer von zwei Partnern diese KI, daher das Doppelte.
 * @param string $net Name des Netzes
 * @return float|null Stärke, null = nicht gemessen
 */
function net_strength(string $net): ?float
{
    $wins = NET_WINS[$net] ?? null;
    return $wins === null ? null : 2 * log($wins / (100 - $wins));
}

/**
 * Name der Stufe.
 * @param float $tilo Tilo
 * @return string z. B. "Profi"
 */
function tilo_level(float $tilo): string
{
    return array_find(TILO_LEVELS, fn($name, $from) => round($tilo) >= $from);
}

/**
 * Wie stark eine Partie die Stärke ändert. Am Anfang viel, später wenig; die Zahlen sagen die Sieger von 2,16 Millionen
 * Partien der Brettspielwelt am besten voraus.
 * @param int $games Bisher gewertete Partien
 * @return float Änderung, wenn ein Sieg oder eine Niederlage völlig überrascht
 */
function rating_step(int $games): float
{
    return 0.0123 + 0.1316 / (1 + $games / 125);
}

/**
 * Wertet eine Partie.
 * @param array{strength: float, games: int, wins: int, fixed: bool}[] $players Die vier Spieler, fixed = KI
 * @param int $winner Team, das gewonnen hat (0 oder 1)
 * @return array[] Die vier Spieler danach
 */
function rate_game(array $players, int $winner): array
{
    $strengths = array_column($players, 'strength');
    $lead = ($strengths[0] + $strengths[2] - $strengths[1] - $strengths[3]) / 2;
    $chance = 1 / (1 + exp(-$lead)); // Gewinnchance von Team 0
    foreach ($players as $seat => $player) {
        if ($player['fixed']) {
            continue;
        }
        $hasWon = $seat % 2 === $winner;
        $expected = $seat % 2 ? 1 - $chance : $chance;
        $players[$seat]['strength'] += rating_step($player['games']) * ((int)$hasWon - $expected);
        $players[$seat]['games']++;
        $players[$seat]['wins'] += (int)$hasWon;
    }
    return $players;
}

/**
 * Eintrag eines Spielers ohne gewertete Partie.
 * @param string $name Name des Spielers
 * @return array{name: string, strength: float, games: int, wins: int}
 */
function new_rating(string $name): array
{
    return ['name' => $name, 'strength' => log(START_TILO / (100 - START_TILO)), 'games' => 0, 'wins' => 0];
}

/**
 * Liest die Werte aller Spieler.
 * @return array<string, array{name: string, strength: float, games: int, wins: int}> je Name in Kleinbuchstaben
 */
function read_ratings(): array
{
    $file = RECORDS_DIR . '/ratings.json';
    $fh = is_file($file) ? fopen($file, 'r') : false;
    if (!$fh) {
        return [];
    }
    flock($fh, LOCK_SH);
    $ratings = json_decode((string)stream_get_contents($fh), true);
    fclose($fh);
    return is_array($ratings) ? $ratings : [];
}

/**
 * Ändert die Werte unter Sperre, denn an mehreren Tischen kann gleichzeitig eine Partie enden.
 * @param callable(array): array $change Bekommt die Werte aller Spieler und liefert die geänderten
 * @return void
 * @throws RuntimeException wenn sie sich nicht lesen oder speichern lassen
 */
function update_ratings(callable $change): void
{
    ensure_records_dir();
    $fh = fopen(RECORDS_DIR . '/ratings.json', 'c+');
    if (!$fh) {
        throw new RuntimeException('Die Wertung lässt sich nicht öffnen.');
    }
    try {
        flock($fh, LOCK_EX);
        $text = (string)stream_get_contents($fh);
        $ratings = $text === '' ? [] : json_decode($text, true);
        if (!is_array($ratings)) {
            throw new RuntimeException('Die Wertung ist beschädigt.'); // nicht überschreiben
        }
        $json = json_encode($change($ratings), JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT | JSON_THROW_ON_ERROR);
        rewind($fh);
        if (fwrite($fh, $json) !== strlen($json) || !ftruncate($fh, strlen($json)) || !fflush($fh)) {
            throw new RuntimeException('Die Wertung lässt sich nicht speichern.');
        }
    } finally {
        fclose($fh);
    }
}

/**
 * Beginnt die Buchführung für die Wertung einer Partie.
 * @return array{deciders: array<string, int>[], isOpen: bool, result: ?array} deciders: je Platz, wer wie oft entschieden
 *     hat (rating_key()); isOpen: ob alle Karten offen lagen; result: Ergebnis der Wertung (finish_rating())
 */
function new_rating_log(): array
{
    return ['deciders' => [[], [], [], []], 'isOpen' => false, 'result' => null];
}

/**
 * Kennung dessen, der auf einem Platz entscheidet.
 * @param string $name Name des Spielers oder des Netzes
 * @param bool $isAgent Ob die KI entschieden hat
 * @return string Name in Kleinbuchstaben; bei der KI "#" und das Netz, denn so kann kein Spieler heißen
 */
function rating_key(string $name, bool $isAgent): string
{
    return $isAgent ? "#$name" : mb_strtolower($name);
}

/**
 * Wertet die beendete Partie eines Tischs. Ein Platz zählt für den, der dort die meisten Entscheidungen getroffen hat:
 * Wer die KI überwiegend für sich ziehen lässt oder früh geht, wird nicht gewertet, der Platz zählt dann als KI.
 * @param array $table Tisch mit beendeter Partie
 * @param float $now Aktuelle Zeit
 * @return array{reason: string, changes: (array{name: string, before: float, after: float}|null)[]} reason: warum nicht gewertet wurde,
 *     '' = gewertet; changes: je Platz Name und Tilo vorher und nachher, null = nicht gewertet
 */
function finish_rating(array $table, float $now): array
{
    $none = fn(string $reason) => ['reason' => $reason, 'changes' => [null, null, null, null]];
    if ($table['rating']['isOpen']) {
        return $none('Die Handkarten lagen offen.');
    }
    $keys = array_map(fn($counts) => $counts ? (string)array_search(max($counts), $counts, true) : '', $table['rating']['deciders']);
    $isAgent = array_map(fn($key) => str_starts_with($key, '#'), $keys);
    if (in_array('', $keys, true) || !in_array(false, $isAgent, true)) {
        return $none('Kein Mensch hat überwiegend selbst gespielt.');
    }
    $netStrengths = array_map(fn($key, $agent) => $agent ? net_strength(substr($key, 1)) : null, $keys, $isAgent);
    if (array_any($netStrengths, fn($strength, $seat) => $isAgent[$seat] && $strength === null)) {
        return $none('Die Stärke dieser KI ist nicht gemessen.');
    }
    [$team0, $team1] = total_score($table['game']);
    $before = $after = [];
    update_ratings(function (array $ratings) use ($table, $keys, $isAgent, $netStrengths, $team0, $team1, &$before, &$after) {
        $before = array_map(fn($seat) => $isAgent[$seat]
            ? ['strength' => $netStrengths[$seat], 'games' => 0, 'wins' => 0, 'fixed' => true]
            : [...$ratings[$keys[$seat]] ?? new_rating($table['seats'][$seat]['name']), 'fixed' => false], [0, 1, 2, 3]);
        $after = rate_game($before, $team0 > $team1 ? 0 : 1);
        foreach ($after as $seat => $player) {
            if (!$player['fixed']) {
                unset($player['fixed']);
                $ratings[$keys[$seat]] = $player;
            }
        }
        return $ratings;
    });
    $changes = array_map(fn($old, $new) => $old['fixed'] ? null
        : ['name' => $new['name'], 'before' => strength_to_tilo($old['strength']), 'after' => strength_to_tilo($new['strength'])], $before, $after);
    append_record('games', ['time' => date('c', (int)$now), 'table' => $table['name'], 'players' => $keys,
        'score' => [$team0, $team1], 'tilo' => $changes]);
    return ['reason' => '', 'changes' => $changes];
}

/**
 * Tilo eines Platzes für die Anzeige.
 * @param string $name Name des Spielers, '' = KI
 * @param string $net Netz, mit dem die KI am Tisch spielt
 * @param array $ratings Werte aller Spieler (read_ratings())
 * @return array{tilo: int, level: string, provisional: bool}|null null = Stärke der KI nicht gemessen
 */
function rating_view(string $name, string $net, array $ratings): ?array
{
    $player = $name === '' ? null : ($ratings[rating_key($name, false)] ?? new_rating($name));
    $strength = $player ? $player['strength'] : net_strength($net);
    if ($strength === null) {
        return null;
    }
    $tilo = strength_to_tilo($strength);
    return ['tilo' => (int)round($tilo), 'level' => tilo_level($tilo),
        'provisional' => $player && $player['games'] < PROVISIONAL_GAMES];
}
