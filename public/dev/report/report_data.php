<?php

/**
 * Gemeinsamer Teil aller Berichtsseiten: Sie lesen nur aus data/report/. Zum Anzeigen auf einem anderen Server genügen deshalb
 * public/dev/report/ und data/report/.
 *
 * Auf dem Rechner, auf dem gemessen wird, holt update_report() vorher die neuen Ergebnisse aus data/training/ und data/bsw/.
 */

require_once __DIR__ . '/../../../config.php';

/**
 * Ordner mit allem, was die Berichte zeigen.
 * @var string
 */
const REPORT_DIR = DATA_DIR . '/report';

/**
 * Ordner, in den die Skripte in ai/training/ schreiben; gibt es nur dort, wo gemessen wird.
 * @var string
 */
const TRAINING_DIR = DATA_DIR . '/training';

/**
 * Ergebnisse, die nicht zu einem einzelnen Lauf gehören.
 * @var string[]
 */
const SHARED_FILES = ['versions.json', 'missed.json', 'arena.json', 'arena2.json', 'duel.json', 'duel2.json', 'rating3.json', 'scale.json'];

/**
 * Ergebnisse je Lauf.
 * @var string[]
 */
const RUN_FILES = ['config.json', 'metrics.jsonl', 'decisions.json', 'criteria.json', 'rating.json'];

/**
 * Kopiert eine Datei, wenn sie neuer ist als die Kopie.
 * @param string $from Quelle; darf fehlen
 * @param string $to Kopie
 */
function copy_newer(string $from, string $to): void
{
    if (is_file($from) && (!is_file($to) || filemtime($from) > filemtime($to))) {
        copy($from, $to);
    }
}

/**
 * Bringt data/report/ auf den neuesten Stand. Ohne data/training/ bleibt alles, wie es ist.
 */
function update_report(): void
{
    if (!is_dir(TRAINING_DIR)) {
        return;
    }
    if (!is_dir(REPORT_DIR . '/runs')) {
        mkdir(REPORT_DIR . '/runs', recursive: true);
    }
    copy_newer(DATA_DIR . '/bsw/report.json', REPORT_DIR . '/bsw.json');
    foreach (SHARED_FILES as $file) {
        copy_newer(TRAINING_DIR . "/$file", REPORT_DIR . "/$file");
    }
    foreach (glob(TRAINING_DIR . '/*/config.json') ?: [] as $config) {
        $name = basename(dirname($config));
        if (!is_dir(REPORT_DIR . "/runs/$name")) {
            mkdir(REPORT_DIR . "/runs/$name");
        }
        foreach (RUN_FILES as $file) {
            copy_newer(TRAINING_DIR . "/$name/$file", REPORT_DIR . "/runs/$name/$file");
        }
    }
    // Umbenannte und gelöschte Läufe verschwinden auch hier
    foreach (glob(REPORT_DIR . '/runs/*', GLOB_ONLYDIR) ?: [] as $dir) {
        if (!is_file(TRAINING_DIR . '/' . basename($dir) . '/config.json')) {
            array_map(fn($file) => @unlink("$dir/$file"), RUN_FILES);
            @rmdir($dir);
        }
    }
}

/**
 * Ordner aller Läufe im Bericht.
 * @return string[]
 */
function run_dirs(): array
{
    return array_map('dirname', glob(REPORT_DIR . '/runs/*/config.json') ?: []);
}

/**
 * Prüft, ob ein Lauf gerade rechnet: train.py erneuert die Datei running alle zwei Sekunden.
 * @param string $name Name des Laufs
 * @return bool
 */
function is_running(string $name): bool
{
    return time() - (int)@filemtime(TRAINING_DIR . "/$name/running") < 10;
}

/**
 * Liest ein Ergebnis.
 * @param string $file JSON-Datei, vollständiger Pfad
 * @return array|null null, wenn es noch keins gibt
 */
function read_result(string $file): ?array
{
    return is_file($file) ? json_decode(file_get_contents($file), true) : null;
}

update_report();
