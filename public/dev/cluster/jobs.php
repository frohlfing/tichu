<?php

/**
 * Jobs des Clusters: welche es gibt, wer sie rechnet und wie weit sie sind.
 * Zu jedem Job gehört der Ordner data/cluster/jobs/<Name>/ mit den Dateien des Trainingslaufs und claim.json (wer ihn rechnet).
 */

require_once __DIR__ . '/../../../config.php';

/**
 * Ordner mit dem Paket und den Ergebnissen.
 * @var string
 */
const CLUSTER_DIR = DATA_DIR . '/cluster';

/**
 * Meldet sich ein Rechner so viele Sekunden nicht, wird sein Job wieder frei.
 * @var int
 */
const EXPIRES = 3600;

/**
 * Dateien eines Trainingslaufs, siehe ai/training/train.py.
 * @var string
 */
const JOB_FILES = '~^(config\.json|metrics\.jsonl|state\.pt|nets/\d{6}\.pt)$~D';

/**
 * Nach so vielen Sekunden ohne neuen Durchlauf gilt ein Training als unterbrochen.
 * @var int
 */
const PAUSE = 1800;

/**
 * Schätzt, wann ein Job fertig ist, aus dem Tempo der letzten 20 Durchläufe. Eine Pause zählt nicht mit.
 * @param string[] $lines Zeilen aus metrics.jsonl
 * @param int $total Runden am Ende
 * @return int|null Zeitpunkt, null = noch zu wenig Durchläufe
 */
function estimate_finish(array $lines, int $total): ?int
{
    $entries = array_map(fn($line) => json_decode($line, true), array_slice($lines, -21));
    for ($i = count($entries) - 1; $i > 0; $i--) {
        if ($entries[$i]['time'] - $entries[$i - 1]['time'] > PAUSE) {
            $entries = array_slice($entries, $i);
            break;
        }
    }
    $first = array_first($entries);
    $last = array_last($entries);
    if (count($entries) < 3) {
        return null;
    }
    $speed = ($last['rounds'] - $first['rounds']) / max(1, $last['time'] - $first['time']);
    $start = time() - $last['time'] > PAUSE ? time() : $last['time'];
    return (int)($start + ($total - $last['rounds']) / $speed);
}

/**
 * Liest den Stand aller Jobs in der Reihenfolge der Liste.
 * @param array $package Inhalt von package.json
 * @return array<string, array> Je Job name, machine ('' = noch niemand), age (Sekunden seit der letzten Meldung), done,
 *                              rounds (gespielt), total (Runden am Ende), finish (geschätzter Zeitpunkt oder null), files (vorhandene Dateien mit ihrer Größe)
 */
function read_jobs(array $package): array
{
    $jobs = [];
    foreach ($package['jobs'] as $job) {
        $dir = CLUSTER_DIR . "/jobs/{$job['name']}";
        $claim = json_decode((string)@file_get_contents("$dir/claim.json"), true) ?? ['machine' => '', 'time' => 0, 'done' => false];
        $files = [];
        foreach ([...glob("$dir/*"), ...glob("$dir/nets/*")] as $path) {
            $name = substr($path, strlen($dir) + 1);
            if (preg_match(JOB_FILES, $name)) {
                $files[$name] = filesize($path);
            }
        }
        // Jeder Durchlauf hängt eine Zeile an, die letzte hat den neuesten Stand
        $lines = isset($files['metrics.jsonl']) ? file("$dir/metrics.jsonl", FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) : [];
        $jobs[$job['name']] = [
            'name' => $job['name'],
            'machine' => $claim['machine'],
            'age' => time() - $claim['time'],
            'done' => $claim['done'],
            'rounds' => $lines ? json_decode(end($lines), true)['rounds'] ?? 0 : 0,
            'total' => $job['rounds'],
            'finish' => estimate_finish($lines, $job['rounds']),
            'files' => (object)$files,
        ];
    }
    return $jobs;
}

/**
 * Version von node.py laut User-Agent; vor Version 2 fehlte sie.
 * @return int
 */
function node_version(): int
{
    return preg_match('~^tichu-node/(\d+)$~', $_SERVER['HTTP_USER_AGENT'] ?? '', $match) ? (int)$match[1] : 1;
}

/**
 * Liest, welche Rechner sich in den letzten 24 Stunden gemeldet haben.
 * @return array<string, array> Je Rechner time (letzte Meldung), version, gpu (Grafikkarte, '' = keine, null = noch unbekannt) und device (lernt mit GPU oder CPU), nach Namen sortiert
 */
function read_machines(): array
{
    $machines = json_decode((string)@file_get_contents(CLUSTER_DIR . '/machines.json'), true) ?? [];
    ksort($machines);
    return array_filter($machines, fn($machine) => $machine['time'] > time() - 86400);
}

/**
 * Merkt sich, dass sich ein Rechner gemeldet hat.
 * @param string $name Rechner
 * @param string|null $gpu Grafikkarte laut node.py, null = nicht mitgeteilt, dann bleibt die bisherige
 * @param string|null $device GPU oder CPU, null wie bei $gpu
 */
function write_machine(string $name, ?string $gpu, ?string $device): void
{
    $machines = read_machines();
    $machines[$name] = ['time' => time(), 'version' => node_version(), 'gpu' => $gpu ?? $machines[$name]['gpu'] ?? null,
        'device' => $device ?? $machines[$name]['device'] ?? 'CPU'];
    file_put_contents(CLUSTER_DIR . '/machines.json', json_encode($machines), LOCK_EX);
}

/**
 * Merkt sich, wer einen Job rechnet.
 * @param string $name Job
 * @param string $machine Rechner
 * @param bool $done Ist er fertig?
 */
function write_claim(string $name, string $machine, bool $done): void
{
    $dir = CLUSTER_DIR . "/jobs/$name";
    if (!is_dir($dir)) {
        mkdir($dir, 0775, true);
    }
    file_put_contents("$dir/claim.json", json_encode(['machine' => $machine, 'time' => time(), 'done' => $done]), LOCK_EX);
}
