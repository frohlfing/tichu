"""
Schaut nach, ob Karten eine Kombination enthalten, ohne Rechentricks. Damit lassen sich Wahrscheinlichkeiten durch Aufzählen aller
Hände kontrollieren.

Karten sind die Nummern 0 bis 55: Hund, Mah Jong, S2, B2, G2, R2, S3, ... RA, Drache, Phönix.
"""

import itertools
from collections import Counter

from lib.engine import BOMB, FULLHOUSE, PAIR, SINGLE, STAIR, STREET, TRIPLE

LABELS = ["Hu", "Ma", *(suit + rank for rank in "23456789ZBDKA" for suit in "SBGR"), "Dr", "Ph"]
"""Kürzel der Karten."""

RANKS = [0, 1, *(rank for rank in range(2, 15) for _ in range(4)), 15, 16]
"""Rang jeder Karte."""

NAMES = {SINGLE: "Einzelkarte", PAIR: "Paar", TRIPLE: "Drilling", FULLHOUSE: "Full House", STAIR: "Treppe",
         STREET: "Straße", BOMB: "Viererbombe"}
"""Bezeichnung je Typ."""


def count_ranks(cards) -> list:
    """Zahl der Karten je Rang (0 = Hund bis 16 = Phönix)."""
    counts = [0] * 17
    for card in cards:
        counts[RANKS[card]] += 1
    return counts


def has_combination(cards, kind: int, length: int, above: int, below: int) -> bool:
    """Ob die Karten eine Kombination mit einem Rang zwischen above und below enthalten, durch Ausprobieren."""
    counts = Counter(RANKS[card] for card in cards)
    phoenix = counts.pop(16, 0)
    for rank in range(max(above + 1, 2 if kind != SINGLE else 1), min(below, 15)):
        if kind == PAIR and counts[rank] + phoenix >= 2 or kind == TRIPLE and counts[rank] + phoenix >= 3:
            return True
        if kind == BOMB and counts[rank] == 4:
            return True
        if kind == FULLHOUSE and any(max(0, 3 - counts[rank]) + max(0, 2 - counts[r]) <= phoenix
                                     and counts[rank] and counts[r] for r in range(2, 15) if r != rank):
            return True
        if kind in (STAIR, STREET):
            size, each = (length // 2, 2) if kind == STAIR else (length, 1)
            ranks = range(rank - size + 1, rank + 1)
            missing = [r for r in ranks if counts[r] < each]
            if ranks[0] < (2 if kind == STAIR else 1):
                continue
            if not missing:
                return True
            if (phoenix and len(missing) == 1 and counts[missing[0]] == each - 1 and missing != [1]
                    and (kind == STAIR or missing[0] != ranks[0] or rank == 14)):
                return True
    if kind == SINGLE:
        # Der Phönix sticht alles bis zum As und wird selbst von allem ab der 2 gestochen.
        return any(above < r < below for r in counts) or bool(phoenix) and (below > 15 and above < 15
                                                                            or below <= 15 and below > 1)
    return False


def has_flush(cards, length: int, above: int) -> bool:
    """Ob die Karten eine Farbbombe enthalten, die länger oder bei gleicher Länge höher ist."""
    have = set(cards)
    for suit, top, size in itertools.product(range(4), range(6, 15), range(5, 14)):
        if (size > length or size == length and top > above) and top - size >= 1:
            if all(2 + 4 * (r - 2) + suit in have for r in range(top - size + 1, top + 1)):
                return True
    return False
