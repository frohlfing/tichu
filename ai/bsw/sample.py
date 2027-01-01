"""
Prüft für report.py, ob die Stichprobe zum Lernen (ai/training/prepare.py) zur Gesamtheit passt, aus der sie gezogen ist.

Verglichen werden drei Mengen, ausgezählt wird immer nur, was Vorbilder tun:
- Gesamtheit: zufällige Runden aus allen Partien, die infrage kommen. Vielspieler prägen sie.
- Gesamtheit, in der jedes Vorbild gleich viel zählt: dieselben Runden, gewichtet wie bei der Ziehung.
- Stichprobe: Sie soll bis auf Zufall zur zweiten Menge passen.
"""

import sqlite3
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from numba import njit

sys.path.append(str(Path(__file__).resolve().parents[1] / "training"))
import prepare  # noqa: E402

ROUNDS = 400000
"""So viele Runden stehen für die Gesamtheit."""

TURNS, HANDS, SIZES, BOMBS, WINNER, DOUBLE, PLAYED, FIELDS = 0, 2, 6, 11, 12, 13, 14, 18
"""Spalten von count_moves(): Züge (gesamt, gepasst), Handkarten, ausgespielte Karten, Bomben, erster Platz, Doppelsieg,
in der Runde schon gespielte Karten."""


@njit(cache=True)
def count_moves(lengths, moves, good):
    """
    Zählt je Runde, was die Vorbilder ausspielen.

    :return: [Runde, Spalte], siehe TURNS bis FIELDS.
    """
    result = np.zeros((len(lengths), FIELDS), np.int64)
    position = 0
    for r in range(len(lengths)):
        left, end, first = np.full(4, 14), position + lengths[r], -1
        finished = 0
        while position < end:
            player, size = moves[position] & 3, moves[position] >> 2
            cards = moves[position + 1:position + 1 + size]
            position += 1 + size
            if good[r, player]:
                result[r, TURNS] += 1
                result[r, PLAYED + (56 - left.sum()) // 14] += 1
                result[r, TURNS + 1] += size == 0
                result[r, HANDS + (0 if left[player] > 10 else 1 if left[player] > 6 else 2 if left[player] > 3 else 3)] += 1
                if size:
                    result[r, SIZES + (size - 1 if size < 4 else 3 if size == 4 else 4)] += 1
                    # Vier gleiche oder mindestens fünf derselben Farbe, ohne Sonderkarten
                    same = size >= 4 and cards.min() > 1 and cards.max() < 54
                    for card in cards:
                        same = same and ((card - 2) // 4 == (cards[0] - 2) // 4 if size == 4 else (card - 2) % 4 == (cards[0] - 2) % 4)
                    result[r, BOMBS] += same
            left[player] -= size
            if size and left[player] == 0:
                finished += 1
                if finished == 1:
                    first = player
                elif finished == 2:
                    result[r, DOUBLE] = (first + 2) % 4 == player
        result[r, WINNER] = first
    return result


def measures(data: dict, years: np.ndarray) -> list:
    """
    Zählt alle Merkmale aus.

    :param data: Runden wie in prepare.read_rounds().
    :param years: Jahr je Partie-ID.
    :return: Je Merkmal Gruppe, Name, Treffer je Runde, Fälle je Runde und ob es ein Mittelwert statt ein Anteil ist.
    """
    good, totals = data["good"].astype(np.int64), data["totals"]
    seats, one = good.sum(1), np.ones(len(good), np.int64)
    found = count_moves(data["lengths"], data["moves"], data["good"])
    winner = np.arange(4) == found[:, WINNER:WINNER + 1]
    decks, given = data["decks"].reshape(-1, 4, 14), data["given"].reshape(-1, 4, 3)
    grand, small = (data["announced"] == -2) * good, (data["announced"] > -2) * good
    rows = [("Ansagen", "großes Tichu", grand.sum(1), seats), ("Ansagen", "kleines Tichu", small.sum(1), seats),
            ("Ansagen", "großes Tichu geschafft", (grand * winner).sum(1), grand.sum(1)),
            ("Ansagen", "kleines Tichu geschafft", (small * winner).sum(1), small.sum(1)),
            ("Blatt", "Topkarten in den ersten acht Karten", ((decks[:, :, :8] > 49).sum(2) * good).sum(1), seats, True),
            ("Blatt", "Topkarten in 14 Karten", ((decks > 49).sum(2) * good).sum(1), seats, True)]
    kinds = (("Hund", 0, 0), ("Mah Jong", 1, 1), ("2 bis 9", 2, 33), ("10 bis König", 34, 49), ("Ass, Drache, Phönix", 50, 55))
    for group, places in (("Schupfen an den Partner", [1]), ("Schupfen an die Gegner", [0, 2])):
        for name, low, high in kinds:
            fits = (given[:, :, places] >= low) & (given[:, :, places] <= high)
            rows.append((group, name, (fits.sum(2) * good).sum(1), len(places) * seats))
    turns, plays = found[:, TURNS], found[:, TURNS] - found[:, TURNS + 1]
    rows += [("Handkarten, wenn man dran ist", name, found[:, HANDS + i], turns)
             for i, name in enumerate(("11 bis 14", "7 bis 10", "4 bis 6", "1 bis 3"))]
    rows += [("Karten, die in der Runde schon gespielt sind", name, found[:, PLAYED + i], turns)
             for i, name in enumerate(("0 bis 13", "14 bis 27", "28 bis 41", "42 bis 55"))]
    rows.append(("Ausspielen", "gepasst", found[:, TURNS + 1], turns))
    rows += [("Ausspielen", name, found[:, SIZES + i], plays) for i, name in enumerate(
        ("1 Karte", "2 Karten", "3 Karten", "4 Karten", "5 oder mehr Karten"))]
    rows.append(("Ausspielen", "Bombe", found[:, BOMBS], plays))
    wish = data["wish"]
    rows += [("Wunsch", name, (wish >= low) & (wish <= high), wish >= 2)
             for name, low, high in (("2 bis 9", 2, 9), ("10 bis König", 10, 13), ("Ass", 14, 14))]
    high, low = totals.max(1), totals.min(1)
    rows += [("Verlauf der Runde", "Mah Jong mit Wunsch gespielt", wish >= 2, one), ("Verlauf der Runde", "Drache verschenkt", data["dragon"] >= 0, one),
             ("Verlauf der Runde", "Doppelsieg", found[:, DOUBLE], one),
             ("Stand vor der Runde", "0 : 0", (high == 0) & (low == 0), one), ("Stand vor der Runde", "beide unter 500", high < 500, one),
             ("Stand vor der Runde", "ein Team ab 800", high >= 800, one),
             ("Stand vor der Runde", "ein Team ab 800, 400 oder mehr vorn", (high >= 800) & (high - low >= 400), one)]
    rows += [("Punkte jedes Teams vor der Runde", name, ((totals >= a) & (totals <= b)).sum(1), 2 * one) for name, a, b in (
        ("unter 0", -9999, -1), ("0 bis 199", 0, 199), ("200 bis 399", 200, 399), ("400 bis 599", 400, 599),
        ("600 bis 799", 600, 799), ("ab 800", 800, 9999))]
    result = data["score"][:, None] * np.array([1, -1, 1, -1])
    rows += [("Ergebnis der Runde für das Vorbild", name, ((result >= a) & (result <= b) & (good > 0)).sum(1), seats) for name, a, b in (
        ("200 oder mehr verloren", -9999, -200), ("5 bis 195 verloren", -199, -1), ("unentschieden", 0, 0),
        ("5 bis 195 gewonnen", 1, 199), ("200 oder mehr gewonnen", 200, 9999))]
    rows.append(("Nummer der Runde in der Partie", "mittlere Nummer", data["numbers"].astype(np.int64) + 1, one, True))
    rows += [("Nummer der Runde in der Partie", name, (data["numbers"] >= a - 1) & (data["numbers"] < b), one) for name, a, b in (
        ("1", 1, 1), ("2 bis 4", 2, 4), ("5 bis 8", 5, 8), ("9 bis 12", 9, 12), ("ab 13", 13, 999))]
    rates, past, year = 100 * data["rates"], data["experiences"], years[data["games"]]
    rows += [("Vorbilder", "mittlere Gewinnquote in %", (rates * good).sum(1), seats, True)]
    rows += [("Vorbilder", name, ((past >= a) & (past < b) & (good > 0)).sum(1), seats) for name, a, b in (
        ("Erfahrung 50 bis 199", 50, 200), ("Erfahrung 200 bis 999", 200, 1000), ("Erfahrung ab 1.000", 1000, 10 ** 9))]
    rows += [("Jahr", name, (year >= a) & (year <= b), one) for name, a, b in (
        ("2007 bis 2010", 2007, 2010), ("2011 bis 2015", 2011, 2015), ("2016 bis 2020", 2016, 2020), ("ab 2021", 2021, 2100))]
    return [(*row, False)[:5] for row in rows]


def share(hits: np.ndarray, cases: np.ndarray, weights: np.ndarray) -> tuple:
    """Gewichteter Anteil und sein Standardfehler; die Runden gelten als unabhängig."""
    total = (weights * cases).sum()
    value = (weights * hits).sum() / total
    return value, np.sqrt(((weights * (hits - value * cases)) ** 2).sum()) / total


def read_seats(db: sqlite3.Connection, pool) -> np.ndarray:
    """Partie-ID, Spieler-ID und Zahl der Runden je Platz eines Vorbilds, aus allen Partien, die infrage kommen."""
    last = db.execute("SELECT MAX(id) FROM games").fetchone()[0]
    step = last // 64 + 1
    return np.concatenate(pool.map(prepare.read_seats, [(a, a + step - 1) for a in range(1, last + 1, step)], 1))


def fewest_rounds(seats: np.ndarray) -> tuple:
    """
    Sucht je Partie das Vorbild mit den wenigsten Runden. Hat es n und zieht man höchstens k je Vorbild, ist jede Runde der
    Partie mit der Wahrscheinlichkeit k / n dabei, höchstens 1.

    :return: Partie-IDs, Zahl der Runden und n je Partie, dazu je Platz die Nummer der Partie.
    """
    games, first, place = np.unique(seats[:, 0], return_index=True, return_inverse=True)
    fewest = np.full(len(games), 2 ** 40)
    np.minimum.at(fewest, place, np.bincount(seats[:, 1], seats[:, 2]).astype(np.int64)[seats[:, 1]])
    return games, seats[first, 2], fewest, place


def rounds_each(lengths: np.ndarray, fewest: np.ndarray, count: int) -> int:
    """Wie viele Runden je Vorbild nötig sind, um auf count Runden zu kommen."""
    low, high = 0, int(fewest.max())
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if (lengths * np.minimum(1, middle / fewest)).sum() < count else (low, middle)
    return high


def compare(db: sqlite3.Connection, processes: int) -> list:
    """
    Vergleicht Gesamtheit und Stichprobe.

    :return: Je Merkmal Gruppe, Name, drei Werte, Standardfehler des Abstands der beiden letzten und ob es ein Mittelwert ist.
    """
    with np.load(prepare.TARGET) as file:
        sample = {name: file[name] for name in file.files}
    last = db.execute("SELECT MAX(id) FROM games").fetchone()[0]
    years = np.zeros(last + 1, np.int64)
    for game, year in db.execute("SELECT id, log_year FROM games"):
        years[game] = year
    with Pool(processes) as pool:
        games, lengths, fewest, _ = fewest_rounds(read_seats(db, pool))
        starts = np.concatenate([[0], np.cumsum(lengths)])
        rounds = np.sort(np.random.default_rng(2).choice(starts[-1], ROUNDS, False))
        game = np.searchsorted(starts, rounds, "right") - 1
        picks = np.stack([games[game], rounds - starts[game]], 1)
        parts = pool.map(prepare.read_rounds, np.array_split(picks, 64), 1)
    data = {name: np.concatenate([part[name] for part in parts]) for name in parts[0]}
    chances = np.minimum(1, rounds_each(lengths, fewest, round(len(sample["score"]) * prepare.RESERVE)) / fewest)
    weights = chances[np.searchsorted(games, data["games"])]
    result = []
    for (group, name, hits, cases, mean), (*_, own_hits, own_cases, _) in zip(measures(data, years), measures(sample, years)):
        everyone, _ = share(hits, cases, np.ones(len(cases)))
        expected, error = share(hits, cases, weights)
        value, own_error = share(own_hits, own_cases, np.ones(len(own_cases)))
        result.append((group, name, everyone, expected, value, float(np.hypot(error, own_error)), mean))
    return result
