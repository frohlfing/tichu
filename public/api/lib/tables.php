<?php

/**
 * Tische. Jeder Tisch ist eine Datei data/tables/<Name>.json; gelesen und geändert wird sie unter Sperre.
 *
 * Felder eines Tischs:
 *   version  zählt jede sichtbare Änderung
 *   name     Name des Tischs
 *   seats    vier Plätze, null = frei, sonst {name, session, state, joined}; state ist here (Mensch spielt), away
 *            (Verbindung verloren) oder left (gegangen)
 *   seen     je Platz die Zeit der letzten Anfrage
 *   nextAt   Zeit, zu der es von selbst weitergeht (KI, Stich abräumen, nächste Runde), 0 = nichts geplant
 *   game     Spielstand (game.php) oder null vor der ersten Partie
 *
 * Wo kein Mensch spielt, spielt die KI. Während einer Partie bleibt der Platz für den Menschen reserviert: Mit seiner
 * Session oder seinem Namen löst er die KI wieder ab.
 *
 * Es läuft kein Dauerprozess: Die wartenden Anfragen der Spieler (wait_for_table()) führen aus, was fällig ist. Ist
 * niemand da, ruht der Tisch.
 */

require_once __DIR__ . '/agent.php';

/**
 * Ordner der Tische.
 * @var string Absoluter Pfad, ohne abschließenden Slash
 */
const TABLES_DIR = DATA_DIR . '/tables';

/**
 * Erlaubte Namen für Tische und Spieler: Buchstaben, Ziffern, Leerzeichen, "_" und "-", höchstens 20 Zeichen.
 * @var string
 */
const NAME_PATTERN = '/^[\p{L}\p{N}]([\p{L}\p{N} _-]{0,18}[\p{L}\p{N}])?$/Du';

/**
 * So lange wartet eine Anfrage höchstens auf eine Änderung. Muss deutlich kürzer sein als AWAY_SECONDS, denn nur ihr
 * Beginn gilt als Lebenszeichen: PHP merkt nicht, wenn der wartende Browser verschwindet.
 * @var int Sekunden
 */
const WAIT_SECONDS = 10;

/**
 * Nach dieser Zeit ohne Anfrage übernimmt die KI den Platz.
 * @var int Sekunden
 */
const AWAY_SECONDS = 20;

/**
 * Abstand, in dem eine wartende Anfrage nach dem Tisch schaut.
 * @var int Mikrosekunden
 */
const CHECK_INTERVAL = 200_000;

/**
 * Tische, die so lange niemand besucht hat, werden gelöscht.
 * @var int Sekunden (7 Tage)
 */
const TABLE_LIFETIME = 7 * 86400;

/** Tisch oder Session gibt es nicht (mehr); der Spieler muss sich neu an den Tisch setzen. */
class UnknownSessionException extends RuntimeException
{
}

/**
 * Pfad der Datei eines Tischs. Groß-/Kleinschreibung des Namens ist egal.
 * @param string $name Gültiger Name (NAME_PATTERN)
 * @return string Absoluter Pfad
 */
function table_file(string $name): string
{
    return TABLES_DIR . '/' . rawurlencode(mb_strtolower($name)) . '.json';
}

/**
 * Liest einen Tisch.
 * @param string $name Name des Tischs
 * @return array Der Tisch
 * @throws UnknownSessionException wenn es ihn nicht gibt
 */
function read_table(string $name): array
{
    $file = table_file($name);
    $fh = is_file($file) ? fopen($file, 'r') : false;
    if (!$fh) {
        throw new UnknownSessionException('Diesen Tisch gibt es nicht mehr.');
    }
    flock($fh, LOCK_SH);
    $table = json_decode((string)stream_get_contents($fh), true);
    fclose($fh);
    if (!is_array($table)) {
        throw new UnknownSessionException('Diesen Tisch gibt es nicht mehr.');
    }
    return $table;
}

/**
 * Ändert einen Tisch unter Sperre. Vorher wird vermerkt, wer die Verbindung verloren hat; ändert sich etwas Sichtbares,
 * steigt die Version und der nächste Schritt wird geplant. Wirft $change, bleibt der Tisch, wie er war.
 * @param string $name Name des Tischs
 * @param float $now Aktuelle Zeit (microtime(true))
 * @param callable(array): array $change Bekommt den Tisch und liefert den geänderten
 * @param bool $create true legt einen fehlenden Tisch an
 * @return array Der neue Tisch
 * @throws UnknownSessionException wenn es den Tisch nicht gibt
 * @throws RuntimeException wenn er sich nicht speichern lässt
 */
function update_table(string $name, float $now, callable $change, bool $create = false): array
{
    if (!$create && !is_file(table_file($name))) {
        throw new UnknownSessionException('Diesen Tisch gibt es nicht mehr.');
    }
    $fh = fopen(table_file($name), 'c+');
    if (!$fh) {
        throw new RuntimeException('Der Tisch lässt sich nicht öffnen.');
    }
    try {
        flock($fh, LOCK_EX);
        $before = json_decode((string)stream_get_contents($fh), true);
        if (!is_array($before)) {
            $before = ['version' => 0, 'name' => $name, 'seats' => [null, null, null, null], 'seen' => [0, 0, 0, 0],
                'nextAt' => 0, 'game' => null];
        }
        $table = $change(mark_away($before, $now));
        if ([$table['seats'], $table['game']] !== [$before['seats'], $before['game']]) {
            $table['version']++;
            $table['nextAt'] = $now + step_pause($table);
        }
        if ($table !== $before) {
            // Erst schreiben, dann kürzen: So ist die Datei zu keinem Zeitpunkt leer.
            $json = json_encode($table, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
            rewind($fh);
            if (fwrite($fh, $json) !== strlen($json) || !ftruncate($fh, strlen($json)) || !fflush($fh)) {
                throw new RuntimeException('Der Tisch lässt sich nicht speichern.');
            }
        }
        return $table;
    } finally {
        fclose($fh); // Gibt auch die Sperre frei.
    }
}

/**
 * Löscht Tische, die lange niemand besucht hat.
 * @param float $now Aktuelle Zeit
 * @return void
 */
function delete_old_tables(float $now): void
{
    foreach (glob(TABLES_DIR . '/*.json') as $file) {
        if (filemtime($file) < $now - TABLE_LIFETIME) {
            unlink($file);
        }
    }
}

/**
 * Setzt einen Spieler an den Tisch; einen fehlenden Tisch legt er damit an. Wer schon einen Platz hat (gleiche Session,
 * oder gleicher Name und dort spielt gerade die KI), bekommt ihn zurück.
 * @param string $tableName Name des Tischs
 * @param string $playerName Name des Spielers
 * @param string $session Bisherige Session oder ''
 * @param float $now Aktuelle Zeit
 * @return array{array, int} Der Tisch und der Platz
 * @throws GameException wenn ein Name ungültig oder vergeben oder der Tisch voll ist
 */
function join_table(string $tableName, string $playerName, string $session, float $now): array
{
    if (!preg_match(NAME_PATTERN, $tableName) || !preg_match(NAME_PATTERN, $playerName)) {
        throw new GameException('Namen bestehen aus höchstens 20 Buchstaben und Ziffern.');
    }
    // @: Ein gleichzeitiger Beitritt kann schneller sein; die Warnung stünde sonst vor der JSON-Antwort.
    if (!is_dir(TABLES_DIR) && !@mkdir(TABLES_DIR) && !is_dir(TABLES_DIR)) {
        throw new RuntimeException('Der Ordner für die Tische lässt sich nicht anlegen.');
    }
    delete_old_tables($now);

    $seat = 0;
    $table = update_table($tableName, $now, function (array $table) use ($playerName, $session, $now, &$seat) {
        $seat = array_find_key($table['seats'], fn($s) => $s && hash_equals($s['session'], $session));
        if ($seat === null) {
            $seat = array_find_key($table['seats'],
                fn($s) => $s && mb_strtolower($s['name']) === mb_strtolower($playerName));
            if ($seat !== null && $table['seats'][$seat]['state'] === 'here') {
                throw new GameException("$playerName sitzt schon am Tisch. Falls du das bist: Versuche es gleich noch "
                    . 'einmal.');
            }
            // Vor und nach einer Partie rückt ein Neuer auch für jemanden nach, der die Verbindung verloren hat.
            $seat ??= array_find_key($table['seats'], fn($s) => !$s)
                ?? (is_running($table) ? null : array_find_key($table['seats'], fn($s) => $s['state'] !== 'here'));
            if ($seat === null) {
                throw new GameException('Der Tisch ist voll.');
            }
            $isReturning = mb_strtolower($table['seats'][$seat]['name'] ?? '') === mb_strtolower($playerName);
            $table['seats'][$seat] = [
                'name' => $playerName,
                'session' => bin2hex(random_bytes(16)),
                'state' => 'here',
                'joined' => $isReturning ? $table['seats'][$seat]['joined'] : $now,
            ];
        }
        $table['seats'][$seat]['state'] = 'here';
        $table['seen'][$seat] = $now;
        return $table;
    }, true);
    return [$table, $seat];
}

/**
 * Vermerkt ein Lebenszeichen des Spielers. Hatte er die Verbindung verloren, löst er damit die KI wieder ab.
 * @param string $name Name des Tischs
 * @param string $session Session des Spielers
 * @param float $now Aktuelle Zeit
 * @return array{array, int} Der Tisch und der Platz
 * @throws UnknownSessionException wenn es Tisch oder Session nicht gibt
 */
function visit_table(string $name, string $session, float $now): array
{
    $seat = 0;
    $table = update_table($name, $now, function (array $table) use ($session, $now, &$seat) {
        $seat = find_seat($table, $session);
        $table['seats'][$seat]['state'] = 'here';
        $table['seen'][$seat] = $now;
        return $table;
    });
    return [$table, $seat];
}

/**
 * Führt die Aktion eines Spielers aus. Zu den Aktionen des Spiels (apply_action()) kommen:
 *
 *   leave  –       aufstehen; während einer Partie übernimmt sofort die KI, der Platz bleibt reserviert
 *   start  –       eine Partie beginnen (nur der Gastgeber)
 *   swap   int[]   zwei Plätze tauschen, nicht während einer Partie (nur der Gastgeber)
 *
 * @param string $name Name des Tischs
 * @param string $session Session des Spielers
 * @param string $action Aktion
 * @param mixed $value Wert zur Aktion, ungeprüft
 * @param mixed $move Zählerstand der Züge (move_number()), auf den sich die Aktion bezieht, ungeprüft
 * @param float $now Aktuelle Zeit
 * @return array{array, int} Der Tisch und der Platz
 * @throws GameException wenn die Aktion nicht erlaubt ist
 * @throws UnknownSessionException wenn es Tisch oder Session nicht gibt
 */
function act(string $name, string $session, string $action, mixed $value, mixed $move, float $now): array
{
    $seat = 0;
    $table = update_table($name, $now, function (array $table) use ($session, $action, $value, $move, $now, &$seat) {
        $seat = find_seat($table, $session);
        $table['seats'][$seat]['state'] = 'here';
        $table['seen'][$seat] = $now;

        if (in_array($action, ['start', 'swap'], true)) {
            if (find_host($table) !== $seat) {
                throw new GameException('Das darf nur der Gastgeber.');
            }
            if (is_running($table)) {
                throw new GameException('Die Partie läuft schon.');
            }
        }
        switch ($action) {
            case 'leave':
                if (is_running($table)) {
                    $table['seats'][$seat]['state'] = 'left';
                } else {
                    $table['seats'][$seat] = null;
                }
                return $table;

            case 'start':
                $table['game'] = new_game();
                return $table;

            case 'swap':
                return swap_seats($table, $value);
        }

        if (!$table['game']) {
            throw new GameException('Die Partie hat noch nicht begonnen.');
        }
        // Nach einer Störung kann eine Aktion doppelt oder verspätet ankommen. Ein zweites Passen gälte sonst für den
        // nächsten Zug. Karten sind geschützt, weil man sie nur einmal hat, und eine Bombe darf sich mit einem Zug
        // überschneiden.
        $isRepeatable = $action === 'tichu' || ($action === 'play' && $value !== []);
        if (!$isRepeatable && $move !== move_number($table['game'])) {
            throw new GameException('Das Spiel ist schon weiter.');
        }
        $table['game'] = apply_action($table['game'], $seat, $action, $value);
        return $table;
    });
    return [$table, $seat];
}

/**
 * Wartet, bis sich der Tisch gegenüber der bekannten Version ändert, höchstens WAIT_SECONDS. Führt dabei aus, was am
 * Tisch von selbst geschieht.
 * @param string $name Name des Tischs
 * @param string $session Session des Spielers
 * @param int $since Version, die der Browser schon kennt
 * @return array{array, int} Der Tisch und der Platz
 * @throws UnknownSessionException wenn es Tisch oder Session nicht (mehr) gibt
 */
function wait_for_table(string $name, string $session, int $since): array
{
    $end = microtime(true) + WAIT_SECONDS;
    [$table] = visit_table($name, $session, microtime(true));
    while ($table['version'] === $since && microtime(true) < $end) {
        usleep(CHECK_INTERVAL);
        $table = read_table($name);
        if (is_step_due($table, microtime(true))) {
            $table = run_step($name, microtime(true));
        }
    }
    return [$table, find_seat($table, $session)];
}

/**
 * Ermittelt, ob am Tisch von selbst etwas geschehen muss.
 * @param array $table Tisch
 * @param float $now Aktuelle Zeit
 * @return bool true, wenn run_step() etwas zu tun hat
 */
function is_step_due(array $table, float $now): bool
{
    return ($table['nextAt'] && $table['nextAt'] <= $now) || mark_away($table, $now) !== $table;
}

/**
 * Führt genau einen fälligen Schritt aus. Warten mehrere Anfragen, prüft jede erst unter der Sperre, ob er noch fällig
 * ist.
 * @param string $name Name des Tischs
 * @param float $now Aktuelle Zeit
 * @return array Der neue Tisch
 */
function run_step(string $name, float $now): array
{
    return update_table($name, $now, function (array $table) use ($now) {
        if (!$table['nextAt'] || $table['nextAt'] > $now) {
            return $table;
        }
        $table['nextAt'] = 0;
        if (is_running($table)) {
            $table['game'] = next_step($table);
        }
        return $table;
    });
}

/**
 * Was am Tisch ohne Zutun eines Menschen als Nächstes geschieht: nächste Runde, Bombe oder Zug einer KI, Stich
 * abräumen.
 * @param array $table Tisch mit laufender Partie
 * @return array Der neue Spielstand; unverändert, wenn ein Mensch gefragt ist
 */
function next_step(array $table): array
{
    $game = $table['game'];
    if ($game['phase'] === 'roundover') {
        return start_round($game);
    }
    // Wer nicht gefragt ist, kommt zuerst: Er könnte eine Bombe werfen.
    $pending = pending_actions($game);
    foreach ([...array_diff([0, 1, 2, 3], array_keys($pending)), ...array_keys($pending)] as $player) {
        if (($table['seats'][$player]['state'] ?? '') !== 'here') {
            $step = agent_action($game, $player, true);
        } else {
            $step = ($pending[$player] ?? '') === 'take' ? ['take', null] : null;
        }
        if ($step) {
            return apply_action($game, $player, ...$step);
        }
    }
    return $game;
}

/**
 * Pause bis zum nächsten Schritt: Denkzeit der KI, Zeit für eine Bombe oder zum Lesen der Abrechnung.
 * @param array $table Tisch
 * @return float Sekunden
 */
function step_pause(array $table): float
{
    return match ($table['game']['phase'] ?? '') {
        'roundover' => 15,
        'take' => 2,
        default => random_int(500, 1500) / 1000,
    };
}

/**
 * Vermerkt, wer sich zu lange nicht gemeldet hat.
 * @param array $table Tisch
 * @param float $now Aktuelle Zeit
 * @return array Der Tisch
 */
function mark_away(array $table, float $now): array
{
    foreach ($table['seats'] as $seat => $player) {
        if ($player && $player['state'] === 'here' && $table['seen'][$seat] < $now - AWAY_SECONDS) {
            $table['seats'][$seat]['state'] = 'away';
        }
    }
    return $table;
}

/**
 * Sucht den Platz zu einer Session. Wer gegangen ist, muss sich erst wieder setzen (join_table()).
 * @param array $table Tisch
 * @param string $session Session des Spielers
 * @return int Der Platz (0 bis 3)
 * @throws UnknownSessionException wenn die Session nicht gilt
 */
function find_seat(array $table, string $session): int
{
    return array_find_key($table['seats'],
            fn($player) => $player && $player['state'] !== 'left' && hash_equals($player['session'], $session))
        ?? throw new UnknownSessionException('Du sitzt nicht mehr an diesem Tisch.');
}

/**
 * Gastgeber ist, wer von den Anwesenden am längsten am Tisch sitzt.
 * @param array $table Tisch
 * @return int Platz des Gastgebers, -1 wenn niemand da ist
 */
function find_host(array $table): int
{
    $joined = array_map(fn($player) => $player['joined'],
        array_filter($table['seats'], fn($player) => $player && $player['state'] === 'here'));
    return $joined ? array_search(min($joined), $joined, true) : -1;
}

/**
 * Ermittelt, ob eine Partie läuft.
 * @param array $table Tisch
 * @return bool true von der ersten Runde bis zur Entscheidung
 */
function is_running(array $table): bool
{
    return $table['game'] && $table['game']['phase'] !== 'gameover';
}

/**
 * Tauscht zwei Plätze. Eine beendete Partie wird dabei abgeräumt, denn ihr Ergebnis gehört zu den alten Plätzen.
 * @param array $table Tisch
 * @param mixed $seats Die beiden Plätze, ungeprüft
 * @return array Der neue Tisch
 * @throws GameException wenn es keine zwei Plätze sind
 */
function swap_seats(array $table, mixed $seats): array
{
    if (!is_array($seats) || count($seats) !== 2 || array_diff_key([0, 1], $seats)
        || !in_array($seats[0], [0, 1, 2, 3], true) || !in_array($seats[1], [0, 1, 2, 3], true)) {
        throw new GameException('Zum Tauschen gehören zwei Plätze.');
    }
    [$a, $b] = $seats;
    foreach (['seats', 'seen'] as $field) {
        [$table[$field][$a], $table[$field][$b]] = [$table[$field][$b], $table[$field][$a]];
    }
    $table['game'] = null;
    return $table;
}

/**
 * Zählt die Züge der Partie, damit sich eine Aktion auf einen bestimmten Zug beziehen kann. Ansagen zählen nicht, sie
 * dürfen sich mit einem Zug überschneiden.
 * @param array $game Spielstand
 * @return int Runde * 1000 + Züge in der Runde
 */
function move_number(array $game): int
{
    $moves = array_filter($game['log'], fn($entry) => !in_array($entry['action'], ['grand', 'tichu'], true));
    return count($game['score']) * 1000 + count($moves);
}

/**
 * Der Tisch aus Sicht eines Spielers. Nur diese Funktion liefert Daten an den Browser; fremde Karten, die eigenen noch
 * nicht aufgenommenen Karten und die Sessions fehlen.
 *
 * Felder von game wie im Spielstand (game.php), dazu: hand, given und received des Spielers, counts (Kartenzahl je
 * Spieler), pending (Aktion, auf die gewartet wird, je Spieler; '' = keine), move (move_number()), playable (was der
 * Spieler jetzt spielen darf, je Kombination die Karten mit Leerzeichen getrennt, '' = Passen), suggestion (Vorschlag
 * daraus), bomb (schwächste spielbare Bombe) und canTichu. So kommt der Browser ohne die Regeln aus.
 * @param array $table Tisch
 * @param int $seat Platz des Spielers
 * @return array{version: int, name: string, you: int, host: int, seats: array{name: string, state: string}[],
 *     game: ?array}
 */
function table_view(array $table, int $seat): array
{
    $view = [
        'version' => $table['version'],
        'name' => $table['name'],
        'you' => $seat,
        'host' => find_host($table),
        'seats' => array_map(fn($player) => ['name' => $player['name'] ?? '', 'state' => $player['state'] ?? 'free'],
            $table['seats']),
        'game' => null,
    ];
    $game = $table['game'];
    if ($game) {
        $pending = pending_actions($game);
        $playable = playable_for($game, $seat);
        $bombs = array_filter($playable, fn($combination) => $combination['type'] === 'bomb');
        $view['game'] = [
            'phase' => $game['phase'],
            'turn' => $game['turn'],
            'move' => move_number($game),
            'pending' => array_map(fn($player) => $pending[$player] ?? '', [0, 1, 2, 3]),
            'hand' => $game['hands'][$seat],
            'given' => $game['given'][$seat],
            'received' => $game['received'][$seat],
            'counts' => array_map(count(...), $game['hands']),
            'announcements' => $game['announcements'],
            'trick' => $game['trick'],
            'wish' => $game['wish'],
            'played' => $game['played'],
            'points' => $game['points'],
            'finished' => $game['finished'],
            'log' => $game['log'],
            'score' => $game['score'],
            'playable' => array_map(fn($combination) => implode(' ', $combination['cards']), $playable),
            'suggestion' => suggest_play($playable),
            'bomb' => $bombs ? end($bombs)['cards'] : [],
            'canTichu' => can_announce_tichu($game, $seat),
        ];
    }
    return $view;
}
