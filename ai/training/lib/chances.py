"""
Exakte Wahrscheinlichkeiten: Hat eine Hand aus zufälligen verdeckten Karten eine bestimmte Kombination?

Gezählt werden die Hände, die sie NICHT haben. Dafür geht das Verfahren die Ränge der Reihe nach durch und merkt sich je
Zwischenstand (z. B. "Folge von drei Karten läuft gerade"), wie viele Hände mit 0 bis 14 Karten dorthin führen. Beschrieben in
docs/Wahrscheinlichkeitsberechnung.md, geprüft mit test_chances.py.
"""

from math import comb

import numpy as np
from numba import njit

COMB = np.array([[comb(n, k) for k in range(15)] for n in range(57)], np.float64)
"""Binomialkoeffizienten; alle Werte sind als Kommazahl exakt."""

PAIR_LIKE, FULLHOUSE_LIKE, STAIR_LIKE, STREET_LIKE, FLUSH_LIKE = range(5)
"""Arten von Kombinationen, die _step() unterscheidet; Paar, Drilling und Viererbombe sind PAIR_LIKE."""


@njit(cache=True)
def _step(shape, state, count, hit, phoenix, need, rank):
    """
    Nächster Zwischenstand, wenn die Hand von diesem Rang count Karten hat.

    :param hit: Ob eine Kombination mit diesem Rang zählt.
    :param need: Karten je Rang bei PAIR_LIKE, sonst Zahl der Glieder der Folge.
    :return: -1, wenn die Hand die Kombination hat.
    """
    if shape == PAIR_LIKE:
        return -1 if hit and count + phoenix >= need else 0
    if shape == FULLHOUSE_LIKE:
        if not phoenix:
            # 0 = nichts, 1 = ein Paar oder unpassender Drilling, 2 = passender Drilling
            if count < 2:
                return state
            if state == 2 or (state and hit and count >= 3):
                return -1
            return 2 if hit and count >= 3 else 1
        # 0 = nichts, 1 = nur Einzelne, 2 = unpassendes Paar, 3 = passendes Paar, 4 = nur passender Drilling
        if count == 0:
            return state
        if state == 4:
            return -1
        if count == 1:
            return max(state, 1)
        if state == 3 or (hit and state == 2):
            return -1
        if not hit:
            return 2
        if count == 2:
            return 3
        return -1 if state else 4
    # Folgen: laufende Länge ohne Phönix * 16 + längste laufende Länge, in der er stecken darf
    plain, best = state // 16, state % 16
    full = 2 if shape == STAIR_LIKE else 1
    if count >= full:
        plain, best = plain + 1, best + 1 if phoenix else 0
    else:
        # In der Straße steht der Phönix nur dann ganz unten, wenn sie bis zum As reicht (sonst gehört er nach oben).
        allowed = phoenix and count == full - 1 and (shape == STAIR_LIKE or (
            rank >= 2 and (plain >= 1 or rank == 15 - need)))
        plain, best = 0, plain + 1 if allowed else 0
    best = max(plain, best)
    if best >= need and hit:
        return -1
    return min(plain, 15) * 16 + min(best, 15)


@njit(cache=True)
def _misses(counts, shape, phoenix, need, above, below):
    """Zahl der Hände je Kartenzahl ohne passende Kombination; nur Karten der Ränge 1 bis 14 aus counts."""
    now, new = np.zeros((256, 15)), np.zeros((256, 15))
    now[0, 0] = 1
    for rank in range(1, 15):
        if not counts[rank] and shape == PAIR_LIKE:
            continue
        new[:] = 0
        for state in range(256):
            if not now[state].any():
                continue
            for count in range(counts[rank] + 1):
                after = _step(shape, state, count, above < rank < below, phoenix, need, rank)
                if after >= 0:
                    ways = COMB[counts[rank], count]
                    for k in range(15 - count):
                        new[after, k + count] += now[state, k] * ways
        now, new = new, now
    result = np.zeros(15)
    for state in range(256):
        result += now[state]
    return result


@njit(cache=True)
def _add_others(ways, others, phoenix):
    """Hände um beliebige andere Karten ergänzen, dazu um den Phönix."""
    result = np.zeros(15)
    for k in range(15 - phoenix):
        for n in range(15 - phoenix - k):
            result[k + n + phoenix] += ways[k] * COMB[others, n]
    return result


@njit(cache=True)
def _share(ways, hidden):
    """Anteil an allen Händen je Kartenzahl."""
    result = np.ones(15)
    for k in range(min(hidden, 14) + 1):
        result[k] = ways[k] / COMB[hidden, k]
    return result


@njit(cache=True)
def miss_chance(counts, shape, need, above, below):
    """
    Wahrscheinlichkeit je Kartenzahl der Hand, KEINE Kombination mit einem Rang zwischen above und below zu haben.

    :param counts: Zahl der verdeckten Karten je Rang (0 = Hund bis 15 = Drache, 16 = Phönix).
    :param shape: PAIR_LIKE, FULLHOUSE_LIKE, STAIR_LIKE oder STREET_LIKE.
    :param need: Karten je Rang bei PAIR_LIKE, sonst Zahl der Glieder der Folge; 4 = Viererbombe, ohne Phönix.
    """
    hidden = counts.sum()
    has_phoenix = counts[16] > 0 and not (shape == PAIR_LIKE and need == 4)
    ranked = counts.copy()
    if shape != STREET_LIKE:
        ranked[1] = 0  # Der Mah Jong zählt nur in Straßen.
    others = hidden - ranked[1:15].sum() - has_phoenix
    ways = _add_others(_misses(ranked, shape, 0, need, above, below), others, 0)
    if has_phoenix:
        ways += _add_others(_misses(ranked, shape, 1, need, above, below), others, 1)
    return _share(ways, hidden)


@njit(cache=True)
def miss_single(counts, matching):
    """Wahrscheinlichkeit je Kartenzahl der Hand, keine der passenden Einzelkarten zu haben (matching: ihre Zahl)."""
    return _share(COMB[counts.sum() - matching].copy(), counts.sum())


@njit(cache=True)
def miss_flush(suits, hidden, length, above):
    """
    Wahrscheinlichkeit je Kartenzahl der Hand, keine höhere oder längere Farbbombe zu haben.

    :param suits: Verdeckte Karten [Farbe, Rang], 1 = noch im Spiel.
    :param length: Länge der eigenen Farbbombe und above ihr Rang; 5 und 5 für irgendeine Farbbombe.
    """
    ways, others = np.zeros(15), hidden
    ways[0] = 1
    for suit in range(4):
        others -= suits[suit].sum()
        # Zwischenstand = Länge der laufenden Folge
        now = np.zeros((15, 15))
        now[0, 0] = 1
        for rank in range(2, 15):
            new = np.zeros((15, 15))
            for run in range(14):
                new[0] += now[run]
                longer = run + 1
                if suits[suit, rank] and not (longer > length or (longer == length and rank > above)):
                    new[longer, 1:] += now[run, :14]
            now = new
        both = np.zeros(15)
        for run in range(15):
            for k in range(15):
                if now[run, k]:
                    both[k:] += now[run, k] * ways[:15 - k]
        ways = both
    return _share(_add_others(ways, others, 0), hidden)
