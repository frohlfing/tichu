<?php

/**
 * Tische. Jeder Tisch ist eine Datei data/tables/<Name>.json; gelesen und geändert wird sie unter Sperre.
 *
 * Felder eines Tischs:
 *   version  zählt jede sichtbare Änderung
 *   name     Name des Tischs
 *   seats    vier Plätze, null = frei, sonst {name, session, state, joined, auto}; state ist here (Mensch spielt), away
 *            (Verbindung verloren) oder left (gegangen); auto: Die KI zieht für ihn, bis er es wieder ausschaltet
 *   seen     je Platz die Zeit der letzten Anfrage
 *   nextAt   Zeit, zu der es von selbst weitergeht (KI, Stich abräumen, nächste Runde), 0 = nichts geplant
 *   options  Einstellungen des Tischs (DEFAULT_OPTIONS)
 *   game     Spielstand (game.php) oder null vor der ersten Partie
 *   record   Aufzeichnung der laufenden Runde (records.php), null vor der ersten Partie
 *   rating   Buchführung für die Wertung der Partie und danach ihr Ergebnis (ratings.php), null vor der ersten Partie
 *   reporter Platz des Spielers, der gerade ein Fehlverhalten notiert, sonst null; so lange ruht das Spiel
 *
 * Wo kein Mensch spielt, spielt die KI. Während einer Partie bleibt der Platz für den Menschen reserviert: Mit seiner
 * Session oder seinem Namen löst er die KI wieder ab.
 *
 * Es läuft kein Dauerprozess: Die wartenden Anfragen der Spieler (wait_for_table()) führen aus, was fällig ist. Ist
 * niemand da, ruht der Tisch.
 */

require_once __DIR__ . '/agent.php';
require_once __DIR__ . '/ratings.php';
require_once __DIR__ . '/records.php';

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

/**
 * Längster Text einer Meldung.
 * @var int Zeichen
 */
const MAX_REPORT_LENGTH = 2000;

/**
 * Einstellungen eines neuen Tischs; ändern darf sie der Gastgeber, auch während einer Partie.
 *
 *   openHands   allen am Tisch alle Handkarten offen zeigen
 *   forceWish   Hausregel: Wer den Mah Jong spielt, muss sich etwas wünschen
 *   blockTichu  Hausregel: kein Tichu, wenn der Partner schon angesagt hat
 *   net         Netz, mit dem die KI spielt (net_names() in net.php)
 *   times       Zeiten in Sekunden. Der Server braucht think (Denkzeit der KI im Mittel), take (Stich bleibt liegen, Zeit
 *               für eine Bombe) und result (Abrechnung einer Runde), der Browser play (nach jedem Zug), dog (nach dem Hund),
 *               flight (Karten fliegen), bomb und score (Effekte) und hold (Tichu-Knopf halten)
 * @var array
 */
const DEFAULT_OPTIONS = [
    'openHands' => false,
    'forceWish' => true,
    'blockTichu' => false,
    'net' => DEFAULT_NET,
    'times' => ['think' => 1, 'take' => 2, 'result' => 15, 'play' => 0.25, 'dog' => 0.4, 'flight' => 0.8, 'bomb' => 0.8,
        'score' => 0.5, 'hold' => 0.6],
];

/**
 * So lange ist ein Tisch für die Anfrage reserviert, die für die KI vorausrechnet. Bricht sie ab, übernimmt danach eine andere.
 * @var int Sekunden, mehr als MAX_THINKING
 */
const THINKING_RESERVED = 8;

/**
 * Längste einstellbare Zeit.
 * @var int Sekunden
 */
const MAX_TIME = 60;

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
    return with_defaults($table);
}

/**
 * Ergänzt fehlende Felder, z. B. an einem Tisch aus einer älteren Fassung.
 * @param array $table Tisch
 * @return array Der Tisch
 */
function with_defaults(array $table): array
{
    $table['options'] = array_replace_recursive(DEFAULT_OPTIONS, $table['options'] ?? []);
    if (!in_array($table['options']['net'], net_names(), true)) {
        $table['options']['net'] = DEFAULT_NET; // die Datei ist nicht mehr da
    }
    return $table + ['record' => null, 'rating' => null, 'reporter' => null];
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
        $before = with_defaults($before);
        $table = $change(mark_away($before, $now));
        // Wer beim Notieren verschwindet, hält das Spiel nicht länger auf.
        if ($table['reporter'] !== null && ($table['seats'][$table['reporter']]['state'] ?? '') !== 'here') {
            $table['reporter'] = null;
        }
        $visible = fn(array $table) => [$table['seats'], $table['options'], $table['game'], $table['reporter']];
        if ($visible($table) !== $visible($before)) {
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
 *   options  array  Einstellungen ändern, nur die genannten (nur der Gastgeber)
 *   auto   bool    die KI für sich ziehen lassen oder wieder selbst spielen
 *   report  bool|array  ein Fehlverhalten der KI notieren: true hält das Spiel an, false setzt es fort, {about, text}
 *                  speichert die Meldung und setzt es fort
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

        if (in_array($action, ['start', 'swap', 'options'], true) && find_host($table) !== $seat) {
            throw new GameException('Das darf nur der Gastgeber.');
        }
        if (in_array($action, ['start', 'swap'], true) && is_running($table)) {
            throw new GameException('Die Partie läuft schon.');
        }
        $isTableAction = in_array($action, ['leave', 'swap', 'options', 'auto', 'report'], true);
        if ($table['reporter'] !== null && !$isTableAction) {
            throw new GameException('Das Spiel ruht, bis die Meldung geschrieben ist.');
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
                return start_recording([...$table, 'rating' => new_rating_log()], new_game());

            case 'swap':
                return swap_seats($table, $value);

            case 'options':
                $table['options'] = change_options($table, $value);
                return note_open_hands($table);

            case 'auto':
                $table['seats'][$seat]['auto'] = $value === true;
                return $table;

            case 'report':
                return report($table, $seat, $value, $move, $now);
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
        check_house_rules($table, $seat, $action, $value);
        return play_action($table, $seat, $action, $value, false, $now);
    });
    return [$table, $seat];
}

/**
 * Beginnt eine Runde und ihre Aufzeichnung.
 * @param array $table Tisch
 * @param array $game Spielstand direkt nach dem Austeilen
 * @return array Der Tisch
 */
function start_recording(array $table, array $game): array
{
    return [...$table, 'game' => $game, 'record' => new_record($game)];
}

/**
 * Führt eine Aktion aus und zeichnet sie auf; die beendete Runde wird gespeichert.
 * @param array $table Tisch mit laufender Partie
 * @param int $seat Platz des Spielers
 * @param string $action Aktion
 * @param mixed $value Wert zur Aktion, ungeprüft
 * @param bool $isAgent Ob die KI entschieden hat
 * @param float $now Aktuelle Zeit
 * @return array Der Tisch
 * @throws GameException wenn die Aktion nicht erlaubt ist
 */
function play_action(array $table, int $seat, string $action, mixed $value, bool $isAgent, float $now): array
{
    $table['game'] = apply_action($table['game'], $seat, $action, $value);
    $table = note_decider(note_open_hands($table), $seat, $action, $isAgent);
    if ($table['record']) {
        // Diese beiden brauchen keinen Wert; ein mitgeschickter ist ungeprüft.
        $value = in_array($action, ['tichu', 'take'], true) ? null : $value;
        $table['record']['actions'][] = ['player' => $seat, 'action' => $action, 'value' => $value, 'ai' => $isAgent];
        if (in_array($table['game']['phase'], ['roundover', 'gameover'], true)) {
            save_round($table, $now);
        }
    }
    if ($table['rating'] && $table['game']['phase'] === 'gameover') {
        try {
            $table['rating']['result'] = finish_rating($table, $now);
        } catch (RuntimeException $e) {
            error_log("Tilo: {$e->getMessage()}"); // Daran soll das Ende der Partie nicht scheitern.
            $table['rating']['result'] = ['reason' => 'Die Wertung ließ sich nicht speichern.', 'changes' => [null, null, null, null]];
        }
    }
    return $table;
}

/**
 * Merkt sich, wer entschieden hat; danach richtet sich, für wen die Partie zählt (finish_rating()).
 * @param array $table Tisch mit laufender Partie
 * @param int $seat Platz
 * @param string $action Aktion
 * @param bool $isAgent Ob die KI entschieden hat
 * @return array Der Tisch
 */
function note_decider(array $table, int $seat, string $action, bool $isAgent): array
{
    if ($table['rating'] && $action !== 'take') { // Den Stich nimmt der Tisch, das entscheidet niemand.
        $key = rating_key($isAgent ? $table['options']['net'] : $table['seats'][$seat]['name'], $isAgent);
        $table['rating']['deciders'][$seat][$key] = ($table['rating']['deciders'][$seat][$key] ?? 0) + 1;
    }
    return $table;
}

/**
 * Merkt sich, wenn in der laufenden Partie alle Karten offen liegen; dann zählt sie nicht.
 * @param array $table Tisch
 * @return array Der Tisch
 */
function note_open_hands(array $table): array
{
    if ($table['rating'] && $table['options']['openHands'] && is_running($table)) {
        $table['rating']['isOpen'] = true;
    }
    return $table;
}

/**
 * Hält das Spiel an, damit ein Spieler ein Fehlverhalten der KI notieren kann, setzt es fort oder speichert die Meldung.
 * @param array $table Tisch
 * @param int $seat Platz des Spielers
 * @param mixed $value true, false oder {about: Platz der KI oder null, text}, ungeprüft
 * @param mixed $move Zählerstand der Züge, bei dem er zu schreiben begann, ungeprüft
 * @param float $now Aktuelle Zeit
 * @return array Der Tisch
 * @throws GameException wenn das nicht geht
 */
function report(array $table, int $seat, mixed $value, mixed $move, float $now): array
{
    if ($value === true) {
        if (!$table['game']) {
            throw new GameException('Die Partie hat noch nicht begonnen.');
        }
        if (($table['reporter'] ?? $seat) !== $seat) {
            throw new GameException($table['seats'][$table['reporter']]['name'] . ' notiert gerade etwas.');
        }
        $table['reporter'] = $seat;
        return $table;
    }
    if ($value !== false) {
        $text = is_string($value['text'] ?? null) ? trim($value['text']) : '';
        $about = $value['about'] ?? null;
        if ($text === '' || mb_strlen($text) > MAX_REPORT_LENGTH || !in_array($about, [null, 0, 1, 2, 3], true)) {
            throw new GameException('Eine Meldung braucht einen Text von höchstens ' . MAX_REPORT_LENGTH . ' Zeichen.');
        }
        if (!$table['record']) {
            throw new GameException('Diese Runde wird nicht aufgezeichnet.');
        }
        save_report($table, $seat, $about, $text, $move, $now);
    }
    if ($table['reporter'] === $seat) {
        $table['reporter'] = null;
    }
    return $table;
}

/**
 * Ändert Einstellungen.
 * @param array $table Tisch
 * @param mixed $changes Die neuen Werte, ungeprüft; was fehlt, bleibt
 * @return array Alle Einstellungen
 * @throws GameException wenn ein Wert nicht geht
 */
function change_options(array $table, mixed $changes): array
{
    $options = $table['options'];
    foreach (is_array($changes) ? $changes : [''] as $name => $value) {
        if ($name === 'times' && is_array($value)) {
            foreach ($value as $time => $seconds) {
                $isNumber = is_int($seconds) || is_float($seconds);
                if (!isset($options['times'][$time]) || !$isNumber || $seconds < 0 || $seconds > MAX_TIME) {
                    throw new GameException('Diese Zeit geht nicht.');
                }
                $options['times'][$time] = $seconds;
            }
        } elseif ($name === 'net') {
            if (!in_array($value, net_names(), true)) {
                throw new GameException('Diese KI gibt es nicht.');
            }
            $options['net'] = $value;
        } elseif (is_bool($options[$name] ?? null) && is_bool($value)) {
            $options[$name] = $value;
        } else {
            throw new GameException('Diese Einstellung gibt es nicht.');
        }
    }
    return $options;
}

/**
 * Prüft die einstellbaren Hausregeln. Die KI hält sie von selbst ein: Sie wünscht sich immer etwas und sagt nie nach dem
 * Partner Tichu an.
 * @param array $table Tisch mit laufender Partie
 * @param int $seat Platz des Spielers
 * @param string $action Aktion
 * @param mixed $value Wert zur Aktion, ungeprüft
 * @return void
 * @throws GameException wenn eine Hausregel die Aktion verbietet
 */
function check_house_rules(array $table, int $seat, string $action, mixed $value): void
{
    if ($action === 'wish' && $value === 0 && $table['options']['forceWish']) {
        throw new GameException('Du musst dir etwas wünschen.');
    }
    if (($action === 'tichu' || ($action === 'grand' && $value === true)) && $table['options']['blockTichu']
        && $table['game']['announcements'][($seat + 2) % 4]) {
        throw new GameException('Dein Partner hat schon Tichu angesagt.');
    }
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
    $start = microtime(true);
    $thinker = null; // Platz der KI, die vorausrechnet
    $table = update_table($name, $now, function (array $table) use ($now, &$thinker) {
        if (!$table['nextAt'] || $table['nextAt'] > $now) {
            return $table;
        }
        $table['nextAt'] = 0;
        if (!is_running($table) || $table['reporter'] !== null) {
            return $table;
        }
        $thinker = find_thinker($table);
        if ($thinker === null) {
            return next_step($table, $now);
        }
        $table['nextAt'] = $now + THINKING_RESERVED; // So lange rechnet keine andere Anfrage dasselbe noch einmal
        return $table;
    });
    if ($thinker === null) {
        return $table;
    }
    // Ohne Sperre, sonst müssten alle am Tisch so lange warten, auch mit einer Bombe.
    $step = agent_action($table['game'], $thinker, true);
    $now += microtime(true) - $start;
    return update_table($name, $now, fn(array $current) =>
        // Hat sich inzwischen etwas geändert, gilt das Ergebnis nicht mehr; dann ist schon ein neuer Schritt geplant.
        $current['version'] === $table['version'] && $current['nextAt'] === $table['nextAt']
            ? play_action([...$current, 'nextAt' => 0], $thinker, $step[0], $step[1], true, $now)
            : $current);
}

/**
 * Sucht die KI, die vor dem nächsten Schritt vorausrechnet (montecarlo.php). Das dauert bis zu MAX_THINKING.
 * @param array $table Tisch mit laufender Partie
 * @return int|null Ihr Platz; null, wenn der nächste Schritt schnell geht, auch weil vorher jemand eine Bombe wirft
 */
function find_thinker(array $table): ?int
{
    $game = $table['game'];
    select_net($table['options']['net']);
    $player = $game['turn'];
    if ($player < 0 || !is_agent($table, $player) || !needs_trials($game, $player)) {
        return null;
    }
    return array_any([0, 1, 2, 3], fn($other) => $other !== $player && is_agent($table, $other) && agent_action($game, $other, true))
        ? null : $player;
}

/**
 * Ermittelt, ob auf einem Platz die KI spielt.
 * @param array $table Tisch
 * @param int $player Platz
 * @return bool true ohne anwesenden Menschen oder wenn sie für ihn zieht
 */
function is_agent(array $table, int $player): bool
{
    $seat = $table['seats'][$player];
    return ($seat['state'] ?? '') !== 'here' || !empty($seat['auto']);
}

/**
 * Was am Tisch ohne Zutun eines Menschen als Nächstes geschieht: nächste Runde, Bombe oder Zug einer KI, Stich
 * abräumen.
 * @param array $table Tisch mit laufender Partie
 * @param float $now Aktuelle Zeit
 * @return array Der Tisch; unverändert, wenn ein Mensch gefragt ist
 */
function next_step(array $table, float $now): array
{
    $game = $table['game'];
    if ($game['phase'] === 'roundover') {
        return start_recording($table, start_round($game));
    }
    // Wer nicht gefragt ist, kommt zuerst: Er könnte eine Bombe werfen.
    $pending = pending_actions($game);
    foreach ([...array_diff([0, 1, 2, 3], array_keys($pending)), ...array_keys($pending)] as $player) {
        if (is_agent($table, $player)) {
            select_net($table['options']['net']);
            $step = agent_action($game, $player, true);
        } else {
            $step = ($pending[$player] ?? '') === 'take' ? ['take', null] : null;
        }
        if ($step) {
            return play_action($table, $player, $step[0], $step[1], $step[0] !== 'take', $now);
        }
    }
    return $table;
}

/**
 * Pause bis zum nächsten Schritt: Denkzeit der KI, Zeit für eine Bombe oder zum Lesen der Abrechnung.
 * @param array $table Tisch
 * @return float Sekunden
 */
function step_pause(array $table): float
{
    $times = $table['options']['times'];
    return match ($table['game']['phase'] ?? '') {
        'roundover' => $times['result'],
        'take' => $times['take'],
        default => $times['think'] * random_int(500, 1500) / 1000,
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
    $table['game'] = $table['record'] = $table['rating'] = null;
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
 * nicht aufgenommenen Karten und die Sessions fehlen. Einzige Ausnahme ist die Einstellung openHands.
 *
 * Felder von game wie im Spielstand (game.php), dazu: hand, given und received des Spielers, counts (Kartenzahl je
 * Spieler), pending (Aktion, auf die gewartet wird, je Spieler; '' = keine), move (move_number()), playable (was der
 * Spieler jetzt spielen darf, je Kombination die Karten mit Leerzeichen getrennt, '' = Passen), suggestion (Vorschlag
 * daraus), bomb (schwächste spielbare Bombe), canTichu und hands (alle Handkarten, null ohne openHands). So kommt der
 * Browser ohne die Regeln aus.
 * @param array $table Tisch
 * @param int $seat Platz des Spielers
 * @return array{version: int, name: string, you: int, host: int, options: array, nets: string[], reporter: ?int,
 *     seats: array{name: string, state: string, auto: bool, rating: ?array}[], rated: ?array, game: ?array}
 *     rating: Tilo (rating_view()); rated: Ergebnis der Wertung nach der Partie (finish_rating())
 */
function table_view(array $table, int $seat): array
{
    $ratings = read_ratings();
    $view = [
        'version' => $table['version'],
        'name' => $table['name'],
        'you' => $seat,
        'host' => find_host($table),
        'options' => $table['options'],
        'nets' => net_names(),
        'reporter' => $table['reporter'],
        'seats' => array_map(fn($player) => ['name' => $player['name'] ?? '', 'state' => $player['state'] ?? 'free',
            'auto' => !empty($player['auto']),
            'rating' => rating_view($player['name'] ?? '', $table['options']['net'], $ratings)], $table['seats']),
        'rated' => $table['rating']['result'] ?? null,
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
            'hands' => $table['options']['openHands'] ? $game['hands'] : null,
        ];
    }
    return $view;
}
