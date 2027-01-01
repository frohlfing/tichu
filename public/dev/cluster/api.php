<?php

/**
 * Training der KI auf mehreren Rechnern: verteilt das Programm und die Jobs an die Nodes und sammelt die Ergebnisse ein.
 * Ein Job ist ein Trainingslauf. Gerechnet wird hier nichts. Alles liegt in data/cluster/, das Paket baut ai/training/pack.py.
 *
 * GET  /dev/cluster/api.php                                    -> package.json: {"files": {Name: {size, hash}}, "jobs": [{name, rounds, set, ...}]}
 * GET  /dev/cluster/api.php?file=program.zip                   -> ein Teil des Pakets; mit "Range: bytes=N-" geht es nach einem Abbruch weiter
 * GET  /dev/cluster/api.php?status                             -> alle Jobs: [{name, machine, age, done, rounds, total, files}], siehe jobs.php
 * GET  /dev/cluster/api.php?job=nnet-426k-v1a&name=state.pt    -> eine Datei des Trainingslaufs
 * POST /dev/cluster/api.php?claim&machine=pc1                  -> nächster Job für diesen Rechner (wie bei ?status), leer = keiner frei; Inhalt: {"gpu": Grafikkarte, "device": "GPU" oder "CPU"}
 * POST /dev/cluster/api.php?job=...&machine=pc1&name=state.pt  -> nimmt eine Datei an; 409, wenn inzwischen ein anderer Rechner den Job hat
 * POST /dev/cluster/api.php?job=...&machine=pc1&alive          -> Lebenszeichen; 409 oder 404: aufhören, der Job ist neu vergeben oder gestrichen
 * POST /dev/cluster/api.php?job=...&machine=pc1&done           -> der Job ist fertig
 *
 * Aufgerufen wird das nur von den Programmen, die Seite dazu ist index.php. Es gibt keine Anmeldung, der Server gehört deshalb nur
 * ins Heimnetz. Hochladen lassen sich nur Trainingsergebnisse, nie Programme.
 */

require_once __DIR__ . '/../../api/lib/http.php';
require_once __DIR__ . '/jobs.php';

/**
 * Größte Datei eines Trainingslaufs in Bytes.
 * @var int
 */
const MAX_BYTES = 16 << 20;

/**
 * Sendet eine Datei, bei "Range: bytes=N-" ab dieser Stelle.
 * @param string $path Datei
 * @param string $name Name beim Herunterladen
 * @return never
 */
function send_file(string $path, string $name): never
{
    if (!is_file($path)) {
        json_error(404, 'Datei nicht gefunden');
    }
    set_time_limit(0);
    while (ob_get_level()) {
        ob_end_clean(); // sonst läge die ganze Datei im Speicher
    }
    $size = filesize($path);
    $from = preg_match('/^bytes=(\d+)-$/', $_SERVER['HTTP_RANGE'] ?? '', $match) ? (int)$match[1] : 0;
    if ($from && $from >= $size) {
        header("Content-Range: bytes */$size");
        json_error(416, 'Die Datei ist schon vollständig');
    }
    if ($from) {
        http_response_code(206);
        header("Content-Range: bytes $from-" . ($size - 1) . "/$size");
    }
    header('Content-Type: application/octet-stream');
    header('Content-Length: ' . ($size - $from));
    header("Content-Disposition: attachment; filename=\"$name\"");
    header('Cache-Control: no-store');
    $file = fopen($path, 'rb');
    fseek($file, $from);
    fpassthru($file);
    exit;
}

$package = json_decode((string)@file_get_contents(CLUSTER_DIR . '/package.json'), true) ?? json_error(404, 'Es liegt kein Paket bereit');

if (isset($_GET['file'])) {
    // Nur Dateien, die im Paket stehen
    is_string($_GET['file']) && isset($package['files'][$_GET['file']]) || json_error(404, 'Datei nicht gefunden');
    send_file(CLUSTER_DIR . '/' . $_GET['file'], $_GET['file']);
}
$machine = $_GET['machine'] ?? '';
if ($_SERVER['REQUEST_METHOD'] === 'POST' && (!is_string($machine) || !preg_match('/^[a-z0-9-]{1,40}$/D', $machine))) {
    json_error(400, 'Ungültiger Rechnername');
}
// Immer nur ein Rechner zur Zeit, sonst bekämen zwei denselben Job
$lock = fopen(CLUSTER_DIR . '/lock', 'c');
flock($lock, LOCK_EX);
$jobs = read_jobs($package);
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    // Nur beim Holen eines Jobs steht dabei, womit er rechnet; device erst ab Version 4
    $about = isset($_GET['claim']) ? json_decode(file_get_contents('php://input', length: 1000), true) : null;
    $gpu = is_array($about) ? $about['gpu'] ?? null : null;
    write_machine($machine, is_string($gpu) ? substr(preg_replace('/[^ -~]/', '', $gpu), 0, 200) : null,
        is_array($about) && ($about['device'] ?? '') === 'GPU' ? 'GPU' : (is_array($about) ? 'CPU' : null));
}

if (isset($_GET['status'])) {
    json_response(200, array_values($jobs));
}
if (isset($_GET['claim']) && $_SERVER['REQUEST_METHOD'] === 'POST') {
    // Zuerst der eigene angefangene Job, sonst der erste freie der Liste
    $open = array_filter($jobs, fn($job) => !$job['done']);
    $job = array_find($open, fn($job) => $job['machine'] === $machine)
        ?? array_find($open, fn($job) => $job['machine'] === '' || $job['age'] > EXPIRES);
    if ($job) {
        write_claim($job['name'], $machine, false);
    }
    json_response(200, $job ?? []);
}
if (!isset($_GET['job'])) {
    json_response(200, $package);
}
$job = is_string($_GET['job']) ? $jobs[$_GET['job']] ?? null : null;
$job || json_error(404, 'Diesen Job gibt es nicht');
$name = $_GET['name'] ?? '';
$message = $_SERVER['REQUEST_METHOD'] === 'POST' && (isset($_GET['done']) || isset($_GET['alive'])); // ohne Datei
if (!$message && (!is_string($name) || !preg_match(JOB_FILES, $name))) {
    json_error(400, 'Ungültiger Dateiname');
}
$path = CLUSTER_DIR . "/jobs/{$job['name']}/$name";
if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    flock($lock, LOCK_UN);
    send_file($path, basename($path));
}
if ($job['machine'] !== $machine || $job['done']) {
    json_error(409, 'Diesen Job rechnet inzwischen ein anderer');
}
if (!$message) {
    $body = file_get_contents('php://input', length: MAX_BYTES + 1);
    if ($body === '' || strlen($body) > MAX_BYTES || strlen($body) !== (int)($_SERVER['CONTENT_LENGTH'] ?? 0)) {
        json_error(400, 'Die Datei ist leer, zu groß oder unvollständig');
    }
    if (!is_dir(dirname($path))) {
        mkdir(dirname($path), 0775, true);
    }
    // Erst daneben schreiben, damit niemand eine halbe Datei bekommt
    file_put_contents("$path.new", $body);
    rename("$path.new", $path);
}
write_claim($job['name'], $machine, isset($_GET['done']));
json_response(200, ['ok' => true]);
