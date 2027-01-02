<?php

/**
 * Übersicht der Berichte: Bewertung der KI am Tisch, Training und Brettspielwelt. Gelesen wird nur aus
 * data/report/.
 *
 * GET /dev/report/ -> die Seite
 */

require_once __DIR__ . '/report_data.php';

/**
 * Ermittelt, welche Netze am Tisch zur Wahl stehen; beide Namen stehen im Kopf der Gewichte (export.py).
 * @return array<string, string> Name am Tisch => Name des Laufs, das neueste zuerst
 */
function table_nets(): array
{
    $nets = [];
    foreach (glob(__DIR__ . '/../../../data/training/final/*.php') ?: [] as $file) {
        if (preg_match('~// ([\w-]+), .* Lauf ([\w-]+),~', file_get_contents($file, length: 500), $head)) {
            $nets[$head[1]] = $head[2];
        }
    }
    krsort($nets, SORT_NATURAL);
    return $nets;
}

/**
 * Zahl in deutscher Schreibweise.
 * @param float $value Wert
 * @param int $digits Nachkommastellen
 * @return string
 */
function number(float $value, int $digits = 0): string
{
    return number_format($value, $digits, ',', '.');
}

$runs = run_dirs();
$running = array_filter($runs, fn($dir) => is_running(basename($dir)));
$report = read_result(REPORT_DIR . '/bsw.json') ?? [];
$sample = array_column($report['training']['blocks'][0]['rows'] ?? [], 1, 0);
header('Cache-Control: no-store');
?>
<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tichu: Berichte</title>
<link rel="stylesheet" href="report.css">
<style>
.tiles { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.tile { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; color: inherit; text-decoration: none; }
a.tile:hover, a.tile:focus-visible { border-color: var(--blue); }
.wide { grid-column: 1 / -1; }
h2 { font-size: 17px; margin: 0; }
h3 { font-size: 14px; margin: 0; }
.halves { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 32px; margin: 16px 0; }
.value { font-size: 34px; line-height: 1.2; font-weight: 600; }
.value small { font-size: 15px; font-weight: 400; color: var(--muted); }
.meter { height: 12px; margin: 6px 0; background: var(--line); border-radius: 4px; }
.meter i { display: block; height: 100%; min-width: 2px; background: var(--blue); border-radius: 4px; }
.row { display: flex; justify-content: space-between; gap: 12px; font-variant-numeric: tabular-nums; }
.row + .meter { margin-bottom: 12px; }
.name { overflow-wrap: anywhere; }
@media (max-width: 700px) { .tiles, .halves { grid-template-columns: minmax(0, 1fr); } }
</style>
</head>
<body>
<main>
    <header><h1>Tichu: Berichte</h1></header>
    <div class="tiles">
        <a class="tile" href="bsw.php">
            <h2>Brettspielwelt</h2>
            <p>Auswertung der Partien, aus denen die KI menschliches Spiel lernt.</p>
<?php if ($sample): ?>
            <div><?= $sample['Partien'] ?? '–' ?> Partien von <?= $sample['– davon Vorbilder'] ?? '–' ?> Vorbildern in der Stichprobe</div>
<?php endif ?>
        </a>
        <a class="tile" href="training.php">
            <h2>Training, Teil 1: Das Netz lernt spielen</h2>
            <p>Vom ersten Netz zu tichu-316k-v1: Generation 1 bis 4 und Endbewertung.</p>
            <div><?= count($runs) ?> Netze, <?= $running ? 'gerade rechnet ' . (count($running) === 1 ? 'eins' : count($running)) : 'es läuft kein Training' ?></div>
        </a>
        <a class="tile" href="training2.php">
            <h2>Training, Teil 2: Das Netz bekommt bessere Lehrer</h2>
            <p>Von tichu-316k-v1 zu tichu-316k-v2: Generation 5 bis 7 und Endbewertung.</p>
        </a>
        <a class="tile" href="training3.php">
            <h2>Training, Teil 3: Die KI denkt voraus</h2>
            <p>Von tichu-316k-v2 zu tichu-316k-v3: Generation 8 und 9, Endbewertung und Skala.</p>
        </a>
<?php $tableNets = table_nets();
$montecarlo = read_result(REPORT_DIR . '/rating3.json');
foreach ($tableNets as $table => $net):
    $rating = read_result(REPORT_DIR . "/runs/$net/rating.json") ?? (($montecarlo['name'] ?? '') === $net ? $montecarlo : null);
    if ($rating) {
        ['judge' => $judge, 'reference' => $reference, 'error' => $errors] = $rating;
        [$error, $spread] = $errors[$net];
        $rivals = [$reference => array_search($reference, $tableNets) ?: 'die Referenz', $judge => 'den Menschenkenner',
            'heuristik-v2' => 'den heuristik-v2', 'heuristik-v1' => 'den heuristik-v1'];
        $rivals = array_intersect_key($rivals, $rating['won']);
    } ?>
        <section class="tile wide">
            <h2>KI am Tisch: <?= $table ?></h2>
            <p class="name">Lauf <?= $net ?></p>
<?php if ($rating): ?>
            <div class="halves">
                <div>
                    <h3>Menschlichkeit</h3>
                    <div class="value"><?= number($error, 3) ?> <small>± <?= number(1.96 * $spread, 3) ?> Fehler</small></div>
                    <div class="meter"><i style="width: <?= 100 * $error ?>%"></i></div>
                    <p>0 = wählt immer, was gute Menschen üblicherweise tun; 1 = nie. Je einiger sich Menschen sind, desto mehr zählt eine
                        Entscheidung. Zum Vergleich: <?= $reference ?> liegt bei <?= number($errors[$reference][0], 3) ?>.</p>
                </div>
                <div>
                    <h3>Spielstärke: gewonnene Partien</h3>
<?php foreach ($rivals as $name => $title): [$won, $wonSpread] = $rating['won'][$name] ?>
                    <div class="row"><span title="<?= $name ?>">gegen <?= $title ?></span><b><?= number($won, 1) ?> % ± <?= number(1.96 * $wonSpread, 1) ?></b></div>
                    <div class="meter"><i style="width: <?= $won ?>%"></i></div>
<?php endforeach ?>
<?php if (isset($rivals[$judge])): ?>
                    <p>50 % heißt gleich stark. Der Menschenkenner ahmt gute Spieler nach und ersetzt die erfahrenen Menschen, gegen die wir
                        nicht messen können.</p>
<?php else: ?>
                    <p>50 % heißt gleich stark. Der Gegner benutzt dasselbe Netz, probiert seine Züge aber nicht vorher aus.</p>
<?php endif ?>
                </div>
            </div>
            <p>Geprüft mit Partien, die im Training nie vorkamen: <?= number($rating['choices']) ?> Entscheidungen aus
                <?= number($rating['rounds']) ?> Runden der Brettspielwelt und je Gegner <?= number($rating['games']) ?> Partien mit neu
                gemischten Karten. Gemessen am <?= date('d.m.Y, H:i', $rating['time']) ?> Uhr.</p>
<?php else: ?>
            <p>Noch nicht bewertet. Aufruf im Projektordner: ai\.venv\Scripts\python ai/training/rate.py <?= $net ?></p>
<?php endif ?>
        </section>
<?php endforeach ?>
    </div>
</main>
</body>
</html>
