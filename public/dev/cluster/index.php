<?php

/**
 * Training der KI auf mehreren Rechnern: Startdateien zum Herunterladen und der Stand der Jobs.
 *
 * GET /dev/cluster/                -> die Seite
 * GET /dev/cluster/?start=windows  -> start.cmd
 * GET /dev/cluster/?start=ubuntu   -> start.sh
 */

require_once __DIR__ . '/jobs.php';

/**
 * Startdatei je System.
 * @var array<string, string>
 */
const START_FILES = ['windows' => 'start.cmd', 'ubuntu' => 'start.sh'];

/**
 * Uhrzeit, an einem anderen Tag mit Datum.
 * @param int $time Zeitpunkt
 * @return string
 */
function clock(int $time): string
{
    return date(date('Ymd') === date('Ymd', $time) ? 'H:i' : 'd.m. H:i', $time);
}

$package = json_decode((string)@file_get_contents(CLUSTER_DIR . '/package.json'), true);
date_default_timezone_set('Europe/Berlin');
$jobs = $package ? read_jobs($package) : [];
header('Cache-Control: no-store');
if (isset($_GET['start'])) {
    $name = is_string($_GET['start']) ? START_FILES[$_GET['start']] ?? '' : '';
    if (!$name || !is_file(CLUSTER_DIR . "/$name")) {
        http_response_code(404);
        exit('Datei nicht gefunden');
    }
    header('Content-Type: application/octet-stream');
    header("Content-Disposition: attachment; filename=\"$name\"");
    readfile(CLUSTER_DIR . "/$name");
    exit;
}
?>
<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="60">
<title>Tichu: Training auf mehreren Rechnern</title>
<style>
:root { color-scheme: light dark; }
body { max-width: 820px; margin: 0 auto; padding: 24px 16px; font: 16px/1.5 system-ui, sans-serif; }
h1 { font-size: 22px; }
h2 { font-size: 17px; margin-top: 32px; }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
th, td { padding: 6px 8px; border-bottom: 1px solid #8884; text-align: right; }
th:first-child, td:first-child { padding-left: 0; text-align: left; overflow-wrap: anywhere; }
</style>
</head>
<body>
<h1>Tichu: Training auf mehreren Rechnern</h1>
<?php if (!$package): ?>
<p>Es liegt kein Paket bereit.</p>
<?php else: ?>
<ol>
    <li>Startdatei herunterladen: <a href="?start=windows">Windows</a> oder <a href="?start=ubuntu">Ubuntu</a></li>
    <li>In einen eigenen Ordner legen und starten, unter Ubuntu mit <code>sh start.sh</code></li>
</ol>
<p>Beim ersten Mal werden gut 400 MB geladen. Zum Anhalten das Fenster schließen, zum Fortsetzen die Startdatei wieder öffnen.</p>
<h2>Nodes</h2>
<table>
<tr><th>Node</th><th>Version</th><th>Grafikkarte</th><th>Status</th><th>Letzte Meldung</th></tr>
<?php foreach (read_machines() as $name => $machine): ?>
<?php $job = array_find($jobs, fn($job) => $job['machine'] === $name && !$job['done']) ?>
<tr>
    <td><?= htmlspecialchars($name) ?></td>
    <td><?= $machine['version'] ?></td>
    <td><?= htmlspecialchars(match ($machine['gpu'] ?? null) { null => '?', '' => 'keine', default => $machine['gpu'] }) ?></td>
    <td><?= $job ? 'Rechnet (' . ($machine['device'] ?? 'CPU') . ')' : 'Frei' ?></td>
    <td><?= clock($machine['time']) ?></td>
</tr>
<?php endforeach ?>
</table>
<h2>Jobs</h2>
<table>
<tr><th>Job</th><th>Node</th><th>Fortschritt</th><th>Fertig etwa</th><th>Letzte Meldung</th></tr>
<?php foreach ($jobs as $job): ?>
<tr>
    <td><?= htmlspecialchars($job['name']) ?></td>
    <td><?= htmlspecialchars($job['machine']) ?></td>
    <td><?= $job['done'] ? 'fertig' : floor(100 * $job['rounds'] / $job['total']) . ' %' ?></td>
    <td><?= $job['done'] || !$job['finish'] ? '' : clock($job['finish']) ?></td>
    <td><?= $job['machine'] === '' ? 'wartet' : clock(time() - $job['age']) ?></td>
</tr>
<?php endforeach ?>
</table>
<?php endif ?>
</body>
</html>
