<?php

/**
 * Gemeinsamer Teil der Trainingsseiten training.php, training2.php und training3.php: liest die Läufe und Messwerte aus data/report/ und
 * beantwortet den Aufruf mit ?data.
 *
 * GET ...?data -> {"versions": alle Agenten im Vergleich, "missed": versäumte Tichus (missed.py), "arena": Endbewertung (arena.py), "arena2": die von Teil 2, "duel": Anwärter direkt gegen die KI am Tisch, "duel2": Probespieler gegen dasselbe Netz ohne Probespiele, "scale": Skala von Zufall bis Hellseher (scale.py), "runs": [{name, running, config, metrics, decisions, criteria}]}
 */

require_once __DIR__ . '/report_data.php';
require_once __DIR__ . '/../../api/lib/http.php';

/**
 * Liest alle Läufe.
 * @return array[] Je Lauf name, running, config, metrics (jede Messung, dazu der letzte Durchlauf) und, falls gemessen,
 *                 decisions (decisions.py) und criteria (criteria.py)
 */
function read_runs(): array
{
    $runs = [];
    foreach (run_dirs() as $dir) {
        $lines = is_file("$dir/metrics.jsonl") ? file("$dir/metrics.jsonl") : [];
        // Die letzte Zeile kann gerade erst halb geschrieben sein.
        $metrics = array_values(array_filter(array_map(fn($line) => json_decode($line, true), $lines)));
        $last = array_key_last($metrics);
        $runs[] = [
            'name' => basename($dir),
            'running' => is_running(basename($dir)),
            'config' => read_result("$dir/config.json"),
            'metrics' => array_values(array_filter($metrics, fn($entry, $i) => isset($entry['match']) || isset($entry['heuristic'])
                || isset($entry['agree']) || isset($entry['hits']) || $i === $last,
                ARRAY_FILTER_USE_BOTH)),
            'decisions' => read_result("$dir/decisions.json"),
            'criteria' => read_result("$dir/criteria.json"),
        ];
    }
    return $runs;
}

header('Cache-Control: no-store');
if (isset($_GET['data'])) {
    json_response(200, [
        'versions' => read_result(REPORT_DIR . '/versions.json') ?? [],
        'missed' => read_result(REPORT_DIR . '/missed.json') ?? [],
        'arena' => read_result(REPORT_DIR . '/arena.json'),
        'arena2' => read_result(REPORT_DIR . '/arena2.json'),
        'duel' => read_result(REPORT_DIR . '/duel.json'),
        'duel2' => read_result(REPORT_DIR . '/duel2.json'),
        'scale' => read_result(REPORT_DIR . '/scale.json'),
        'runs' => read_runs(),
    ]);
}
