<?php

/**
 * Spielkarten. Eine Karte ist überall (Tisch, API, Frontend, Bilddateien) ihr Kürzel aus Farbe und Wert:
 *
 *   Farben: S = Schwarz/Schwert, B = Blau/Pagode, G = Grün/Jade, R = Rot/Stern
 *   Werte:  2 bis 9, Z = Zehn, B = Bube, D = Dame, K = König, A = As
 *   Sonderkarten: Hu = Hund, Ma = Mah Jong, Dr = Drache, Ph = Phönix
 */

/**
 * Das Kartendeck (56 Karten) in aufsteigender Reihenfolge mit dem Rang jeder Karte.
 * @var array<string, int> Karte => Rang
 */
const CARD_RANKS = [
    'Hu' => 0,
    'Ma' => 1,
    'S2' => 2, 'B2' => 2, 'G2' => 2, 'R2' => 2,
    'S3' => 3, 'B3' => 3, 'G3' => 3, 'R3' => 3,
    'S4' => 4, 'B4' => 4, 'G4' => 4, 'R4' => 4,
    'S5' => 5, 'B5' => 5, 'G5' => 5, 'R5' => 5,
    'S6' => 6, 'B6' => 6, 'G6' => 6, 'R6' => 6,
    'S7' => 7, 'B7' => 7, 'G7' => 7, 'R7' => 7,
    'S8' => 8, 'B8' => 8, 'G8' => 8, 'R8' => 8,
    'S9' => 9, 'B9' => 9, 'G9' => 9, 'R9' => 9,
    'SZ' => 10, 'BZ' => 10, 'GZ' => 10, 'RZ' => 10,
    'SB' => 11, 'BB' => 11, 'GB' => 11, 'RB' => 11,
    'SD' => 12, 'BD' => 12, 'GD' => 12, 'RD' => 12,
    'SK' => 13, 'BK' => 13, 'GK' => 13, 'RK' => 13,
    'SA' => 14, 'BA' => 14, 'GA' => 14, 'RA' => 14,
    'Dr' => 15,
    'Ph' => 16,
];

/**
 * Punkte der Karten nach Rang; alle übrigen zählen nichts.
 * @var array<int, int> Rang => Punkte
 */
const RANK_POINTS = [5 => 5, 10 => 10, 13 => 10, 15 => 25, 16 => -25];

/**
 * Sortiert Karten absteigend (Phönix und Drache zuerst, gleicher Rang nach Farbe).
 * @param string[] $cards Karten
 * @return string[] Die sortierten Karten
 */
function sort_cards(array $cards): array
{
    return array_values(array_intersect(array_reverse(array_keys(CARD_RANKS)), $cards));
}

/**
 * Zählt die Punkte der Karten.
 * @param string[] $cards Karten
 * @return int Summe der Punkte
 */
function card_points(array $cards): int
{
    return array_sum(array_map(fn($card) => RANK_POINTS[CARD_RANKS[$card]] ?? 0, $cards));
}

/**
 * Ermittelt, ob eine Karte mit dem Rang dabei ist (z. B. der gewünschte Kartenwert).
 * @param string[] $cards Karten
 * @param int $rank Gesuchter Rang
 * @return bool true, wenn der Rang vorkommt
 */
function has_rank(array $cards, int $rank): bool
{
    return array_any($cards, fn($card) => CARD_RANKS[$card] === $rank);
}

/**
 * Alle Karten des Decks, die nicht dabei sind.
 * @param string[] $cards Karten
 * @return string[] Die übrigen Karten, aufsteigend
 */
function other_cards(array $cards): array
{
    return array_values(array_diff(array_keys(CARD_RANKS), $cards));
}

/**
 * Ermittelt, ob der Wert eine Liste verschiedener Karten ist (Prüfung der Eingabe eines Spielers).
 * @param mixed $value Ungeprüfter Wert
 * @return bool true bei einer Kartenliste, auch einer leeren
 */
function is_card_list(mixed $value): bool
{
    return is_array($value) && array_all($value, fn($card) => is_string($card) && isset(CARD_RANKS[$card]))
        && count(array_unique($value)) === count($value);
}
