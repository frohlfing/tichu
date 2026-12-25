<?php

/**
 * Prüft Karten und Kombinationen (public/api/lib/cards.php und combinations.php): an Beispielen zu den Regeln und an
 * Tausenden zufälligen Händen mit bekanntem Ergebnis (tests/cardsreference.json).
 *
 * Aufruf: php tests/cardstest.php   Ausgabe: Fehler, am Ende die Zahlen; Rückgabewert 1 bei Fehlern.
 */

require_once __DIR__ . '/../public/api/lib/combinations.php';
require_once __DIR__ . '/check.php';

/**
 * Typ und Rang, die genau diese Karten bilden.
 * @param string $text Karten mit Leerzeichen getrennt
 * @return string z. B. "street 9", "–" ohne gültige Kombination
 */
function name_of(string $text): string
{
    $combination = find_combination(build_combinations(cards($text)), cards($text));
    return $combination ? "{$combination['type']} {$combination['rank']}" : '–';
}

/**
 * Anzahl und Prüfsumme von Kombinationen, unabhängig von der Reihenfolge.
 * @param array{type: string, rank: int|float, cards: string[]}[] $combinations Kombinationen
 * @return array{int, string} Anzahl und Prüfsumme
 */
function summary(array $combinations): array
{
    $lines = array_map(function ($combination) {
        sort($combination['cards'], SORT_STRING);
        return "{$combination['type']} {$combination['rank']} " . implode(' ', $combination['cards']);
    }, $combinations);
    sort($lines, SORT_STRING);
    return [count($lines), md5(implode("\n", $lines))];
}

// Karten
check('Deck', 56, count(CARD_RANKS));
check('Punkte des Decks', 100, card_points(array_keys(CARD_RANKS)));
check('Punkte', 5, card_points(cards('Ph GK BD RB RZ R9 R8 R7 R6 B5 G5 G3 B2 Ma')));
check('Sortieren', cards('Ph Dr RA SA S2 Ma Hu'), sort_cards(cards('SA Hu Ph S2 RA Ma Dr')));
$withoutAces = array_keys(array_filter(CARD_RANKS, fn($rank) => $rank !== 14));
check('Übrige Karten', cards('SA BA GA RA'), other_cards($withoutAces));

// Kombinationen
$names = [
    'Hu' => 'single 0', 'Ma' => 'single 1', 'Dr' => 'single 15', 'S5 G5' => 'pair 5', 'S5 Ph' => 'pair 5',
    'Ma Ph' => '–', 'Dr Ph' => '–', 'S5 G5 Ph' => 'triple 5', 'S5 G5 B5 R5' => 'bomb 5', 'S5 G5 B5 Ph' => '–',
    'S5 G5 S6 B6' => 'stair 6', 'SK BK SA Ph' => 'stair 14', 'S5 G5 S7 B7' => '–', 'S5 G5 S6 B6 B7 S7' => 'stair 7',
    'S5 G5 B5 S6 B6' => 'fullhouse 5', 'S5 G5 Ph S6 B6' => 'fullhouse 6', 'S5 G5 B5 S6 Ph' => 'fullhouse 5',
    'S5 G5 B5 R5 Ph' => '–', 'S5 S6 S7 R8' => '–', 'S5 S6 S7 R8 S9' => 'street 9', 'S5 S6 S7 R8 Ph' => 'street 9',
    'S5 S6 Ph R8 S9' => 'street 9', 'SZ RB SD SK Ph' => 'street 14', 'Ph RB SD SK SA' => 'street 14',
    'Ma S2 B3 G4 R5' => 'street 5', 'Ma Ph B3 G4 R5' => 'street 5', 'Ph S2 B3 G4 R5' => 'street 6',
    'Hu Ma S2 B3 G4' => '–', 'SB SD SK SA Dr' => '–', 'S5 S6 S7 S8 S9' => 'bomb 9', 'S5 S6 Ph S8 S9' => 'street 9',
    'Ma S2 S3 S4 S5' => 'street 5',
];
foreach ($names as $text => $name) {
    check($text, $name, name_of($text));
}
check('Phönix eingereiht', cards('RA GK Ph BB SZ'), build_combinations(cards('SZ BB GK RA Ph'))[0]['cards']);

// Spielbar
$single = fn(string $card) => ['type' => 'single', 'rank' => CARD_RANKS[$card], 'cards' => [$card]];
$play = fn(string $hand, ?array $trick, int $wish = 0) => array_map(
    fn($combination) => trim("{$combination['rank']} " . implode(' ', $combination['cards'])),
    playable_combinations(build_combinations(cards($hand)), $trick, $wish));
check('Phönix auf As', ['0', '14.5 Ph'], $play('Ph', $single('SA')));
check('Phönix auf Drache', ['0'], $play('Ph', $single('Dr')));
check('Phönix beim Anspiel', ['1.5 Ph'], $play('Ph', null));
$phoenixOnFive = ['type' => 'single', 'rank' => 5.5, 'cards' => ['Ph']];
check('Auf den Phönix', ['0', '6 S6'], $play('S6 G5', $phoenixOnFive));
check('Bombe auf Drache', ['0', '2 R2 G2 B2 S2'], $play('S2 B2 G2 R2', $single('Dr')));
$bomb = ['type' => 'bomb', 'rank' => 14, 'cards' => cards('RA GA BA SA')];
check('Längere Bombe schlägt höhere', ['0', '6 S6 S5 S4 S3 S2'], $play('S2 S3 S4 S5 S6', $bomb));
check('Wunsch erzwingt', ['8 S8'], $play('S8 S9', $single('S5'), 8));
check('Wunsch nicht erfüllbar', ['0', '9 S9'], $play('S8 S9', $single('B8'), 8));
check('Wunsch oder Bombe', ['2 R2 G2 B2 S2', '8 S8'], $play('S2 B2 G2 R2 S8', $single('S5'), 8));

// Eingaben, die nicht durchgehen dürfen
$own = build_combinations(cards('S5 G5'));
check('Doppelte Karte', null, find_combination($own, ['S5', 'S5']));
check('Unbekannte Karte', null, find_combination($own, ['XX']));
check('Fremde Karte', null, find_combination($own, ['S6']));
check('Passen beim Anspiel', null, find_combination(playable_combinations($own, null), []));

// Zufällige Hände mit bekanntem Ergebnis
$slowest = 0.0;
foreach (json_decode(file_get_contents(__DIR__ . '/cardsreference.json'), true) as $entry) {
    $hand = cards($entry['hand']);
    $start = microtime(true);
    $combinations = build_combinations($hand);
    $partitions = build_partitions($combinations);
    $slowest = max($slowest, microtime(true) - $start);
    [$type, $rank, $trickCards] = $entry['trick'];
    // Auf den Hund folgt ein Anspiel, er liegt nie als Stich auf dem Tisch.
    $trick = $trickCards === 'Hu' ? null : ['type' => $type, 'rank' => $rank, 'cards' => cards($trickCards)];
    $title = "{$entry['hand']} auf $trickCards, Wunsch {$entry['wish']}";
    check("Alle: $title", $entry['all'], summary($combinations));
    check("Anspiel: $title", $entry['lead'], summary(playable_combinations($combinations, null, $entry['wish'])));
    check("Spielbar: $title", $entry['playable'], summary(playable_combinations($combinations, $trick)));
    $wished = playable_combinations($combinations, $trick, $entry['wish']);
    check("Mit Wunsch: $title", $entry['wished'], summary($wished));
    if (isset($entry['partitions'])) {
        check("Partitionen: $title", $entry['partitions'], count(build_partitions($combinations, PHP_INT_MAX)));
    }
    $sorted = sort_cards($hand);
    $complete = array_all($partitions, function ($partition) use ($sorted) {
        $used = array_merge(...array_column($partition, 'cards'));
        return count($used) === count($sorted) && sort_cards($used) === $sorted;
    });
    check("Partitionen vollständig: $title", true, $complete && $partitions !== []);
}

finish(sprintf('längste Berechnung einer Hand %.0f ms', $slowest * 1000));
