<?php

/**
 * Aufzeichnungen der Partien am Tisch, um die KI zu verbessern: jede gespielte Runde und jedes gemeldete Fehlverhalten.
 * Beides steht als eine JSON-Zeile je Eintrag unter data/online/, mit den Namen der Spieler.
 *
 * Ein Eintrag enthält die ausgeteilten Karten (deals, je Spieler [erste acht, die übrigen sechs]) und alle Aktionen der
 * Runde. Damit lässt sie sich mit start_round() und apply_action() (game.php) Zug für Zug nachspielen.
 */

require_once __DIR__ . '/net.php';

/**
 * Ordner der Aufzeichnungen.
 * @var string Absoluter Pfad, ohne abschließenden Slash
 */
const RECORDS_DIR = DATA_DIR . '/online';

/**
 * Legt den Ordner der Aufzeichnungen an, falls er fehlt.
 * @return void
 * @throws RuntimeException wenn das nicht geht
 */
function ensure_records_dir(): void
{
    // @: Ein anderer Tisch kann den Ordner gleichzeitig anlegen; die Warnung stünde sonst vor der JSON-Antwort.
    if (!is_dir(RECORDS_DIR) && !@mkdir(RECORDS_DIR) && !is_dir(RECORDS_DIR)) {
        throw new RuntimeException('Der Ordner für die Aufzeichnungen lässt sich nicht anlegen.');
    }
}

/**
 * Beginnt die Aufzeichnung einer Runde.
 * @param array $game Spielstand direkt nach dem Austeilen
 * @return array{deals: string[][][], actions: array[]} Die Aufzeichnung
 */
function new_record(array $game): array
{
    return ['deals' => array_map(null, $game['hands'], $game['stock']), 'actions' => []];
}

/**
 * Speichert eine beendete Runde.
 * @param array $table Tisch
 * @param float $now Aktuelle Zeit
 * @return void
 */
function save_round(array $table, float $now): void
{
    append_record('rounds', describe_round($table, $now));
}

/**
 * Speichert eine Meldung mit der Runde bis zu diesem Moment.
 * @param array $table Tisch
 * @param int $seat Platz des Spielers, der sie schreibt
 * @param int|null $about Platz der KI, um die es geht, null = allgemeiner Fehler
 * @param string $text Beschreibung
 * @param mixed $move Zählerstand der Züge, bei dem der Spieler zu schreiben begann, ungeprüft
 * @param float $now Aktuelle Zeit
 * @return void
 */
function save_report(array $table, int $seat, ?int $about, string $text, mixed $move, float $now): void
{
    append_record('reports', ['text' => $text, 'from' => $seat, 'about' => $about, 'move' => is_int($move) ? $move : null,
        ...describe_round($table, $now)]);
}

/**
 * Stellt zusammen, was zum Nachspielen einer Runde nötig ist.
 * @param array $table Tisch
 * @param float $now Aktuelle Zeit
 * @return array Der Eintrag
 */
function describe_round(array $table, float $now): array
{
    return [
        'time' => date('c', (int)$now),
        'table' => $table['name'],
        'seats' => array_map(fn($player) => $player ? ['name' => $player['name'], 'state' => $player['state'],
            'auto' => !empty($player['auto'])] : null, $table['seats']),
        'options' => $table['options'],
        'net' => in_array($table['options']['net'], net_names(), true) ? $table['options']['net'] : '', // '' = feste Regeln
        'phase' => $table['game']['phase'],
        'score' => $table['game']['score'],
        ...$table['record'],
    ];
}

/**
 * Hängt einen Eintrag an eine Datei an.
 * @param string $file rounds, reports oder games
 * @param array $entry Eintrag
 * @return void
 * @throws RuntimeException wenn das nicht geht
 */
function append_record(string $file, array $entry): void
{
    ensure_records_dir();
    $line = json_encode($entry, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR) . "\n";
    if (file_put_contents(RECORDS_DIR . "/$file.jsonl", $line, FILE_APPEND | LOCK_EX) !== strlen($line)) {
        throw new RuntimeException('Die Aufzeichnung lässt sich nicht speichern.');
    }
}
