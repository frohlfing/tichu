"""
Prüft die Wahrscheinlichkeiten von statistik-v1 und -v2 (lib/chances.py):

- zufällige Spielsituationen mit wenigen verdeckten Karten, verglichen mit dem Aufzählen aller Hände (lib/hands.py),
- ausgesuchte Fälle mit bekanntem Ergebnis aus test_chances.json.

Aufruf: python ai/training/test_chances.py [--seconds 30]
"""

import argparse
import itertools
import json
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np

from lib.chances import (FULLHOUSE_LIKE, PAIR_LIKE, STAIR_LIKE, STREET_LIKE, miss_chance, miss_flush, miss_single)
from lib.engine import BOMB, CARD_RANKS, FULLHOUSE, PAIR, SINGLE, STAIR, STREET, TRIPLE
from lib.hands import LABELS, NAMES, has_combination, has_flush

SHAPES = {PAIR: (PAIR_LIKE, 2), TRIPLE: (PAIR_LIKE, 3), FULLHOUSE: (FULLHOUSE_LIKE, 0), STAIR: (STAIR_LIKE, 0),
          STREET: (STREET_LIKE, 0), BOMB: (PAIR_LIKE, 4)}
"""Typ => Art und nötige Karten je Rang für lib/chances.py."""


def chance_combination(cards: list, size: int, kind: int, length: int, above: int, below: int) -> float:
    """Wahrscheinlichkeit, dass eine Hand eine Kombination mit einem Rang zwischen above und below hat."""
    counts = np.bincount(CARD_RANKS[cards], minlength=17)
    if kind == SINGLE:
        # Der Phönix sticht alles bis zum As und wird selbst von allem ab der 2 gestochen.
        matching = counts[above + 1:min(below, 16)].sum() + (counts[16] if below > 1 and above < 15 else 0)
        return 1 - miss_single(counts, matching)[size]
    shape, need = SHAPES[kind]
    return 1 - miss_chance(counts, shape, need or length // (2 if kind == STAIR else 1), above, below)[size]


def chance_flush(cards: list, size: int, length: int, above: int) -> float:
    """Wahrscheinlichkeit, dass eine Hand eine längere oder höhere Farbbombe hat; mit 5 und 5 irgendeine."""
    suits = np.zeros((4, 15), np.int64)
    for card in cards:
        if 2 <= card < 54:
            suits[(card - 2) % 4, 2 + (card - 2) // 4] = 1
    return 1 - miss_flush(suits, len(cards), length, above)[size]


def random_checks() -> list:
    """Eine zufällige Spielsituation: Liste von (Name, berechnet, gezählt)."""
    cards = random.sample(range(56), random.randint(5, 13))
    size = random.randint(1, len(cards))
    hands = list(itertools.combinations(cards, size))
    kind = random.choice(list(NAMES))
    length = {SINGLE: 1, PAIR: 2, TRIPLE: 3, FULLHOUSE: 5, STAIR: 2 * random.randint(2, 7), BOMB: 4,
              STREET: random.randint(5, 14)}[kind]
    rank = random.randint({SINGLE: 1, STAIR: length // 2 + 1, STREET: length}.get(kind, 2), 14)
    result = []
    for name, above, below in (("höher", rank, 99), ("niedriger", 0, rank)):
        counted = sum(has_combination(hand, kind, length, above, below) for hand in hands)
        result.append((f"{NAMES[kind]}, {name}", chance_combination(cards, size, kind, length, above, below),
                       counted / len(hands)))
    length, rank = random.choice([(5, 5), (5, random.randint(6, 14)), (6, random.randint(7, 14))])
    result.append(("Farbbombe", chance_flush(cards, size, length, rank),
                   sum(has_flush(hand, length, rank) for hand in hands) / len(hands)))
    return result


def known_limits(side: str, labels: str, size: int, combination: list) -> tuple:
    """
    Berechnet einen Fall aus test_chances.json.

    :param side: "higher" (überstechen, auch mit Bomben) oder "lower" (etwas Niedrigeres haben).
    :param combination: Typ, Länge, Rang; Rang 0 = Hund, 16 = Phönix im Anspiel.
    :return: Unter- und Obergrenze: Wie oft eine Hand höher ist und zugleich eine Bombe hat, ist nicht bekannt.
    """
    cards, (kind, length, rank) = [LABELS.index(label) for label in labels.split()], combination
    if not size or kind == SINGLE and rank == 0:
        value = float(size > 0 and side == "higher")  # Der Hund gibt das Anspiel ab, das ist wie überstochen.
        return value, value
    if kind == SINGLE and rank == 16:  # Der gespielte Phönix kann sich nicht selbst schlagen: als Hund zählen.
        cards, rank = [0 if card == 55 else card for card in cards], 1 if side == "higher" else 15
    if side == "lower":
        value = 1.0 if kind == BOMB else chance_combination(cards, size, kind, length, 0, rank)
        return value, value
    if kind == BOMB and length > 4:
        value = chance_flush(cards, size, length, rank)
        return value, value
    parts = [chance_combination(cards, size, kind, length, rank, 99), chance_flush(cards, size, 5, 5)]
    if kind != BOMB:
        parts.append(chance_combination(cards, size, BOMB, 4, 0, 99))
    return max(parts), min(sum(parts), 1.0)


def main() -> None:
    """
    Führt die Prüfungen aus und nennt die Fehler.
    """
    parser = argparse.ArgumentParser(description="Wahrscheinlichkeiten prüfen")
    parser.add_argument("--seconds", type=float, default=30, help="Dauer der zufälligen Prüfungen")
    args = parser.parse_args()
    count = Counter()

    def check(name: str, passed: bool, text: str) -> None:
        count[name] += 1
        if not passed:
            count["FEHLER " + name] += 1
            print("FEHLER", name, text)

    for *case, expected, text in json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8")):
        low, high = known_limits(*case)
        check("Ausgesuchter Fall", low - 1e-9 <= expected <= high + 1e-9, f"{case} {text}: {low} bis {high}, erwartet {expected}")
    end = time.time() + args.seconds
    while time.time() < end:
        for name, actual, counted in random_checks():
            check(name, abs(actual - counted) < 1e-9, f"berechnet {actual}, gezählt {counted}")
    for name, number in sorted(count.items()):
        print(f"{number:6} {name}")
    if any(name.startswith("FEHLER") for name in count):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
