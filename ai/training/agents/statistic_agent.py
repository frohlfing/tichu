"""
statistik-v1-agent und statistik-v2-agent: spielen nach den Regeln des heuristik-agent, kennen aber die exakten
Wahrscheinlichkeiten. Rechenweg und Ergebnis stehen in docs/Wahrscheinlichkeitsberechnung.md.

Nur das Ausspielen ist anders; alles übrige entscheidet der heuristik-agent.
"""

import numpy as np
from numba import njit

from agents.heuristic_agent import OPEN, rated_play, simple_play
from lib.chances import (FULLHOUSE_LIKE, PAIR_LIKE, STAIR_LIKE, STREET_LIKE, miss_chance, miss_flush, miss_single)
from lib.engine import (ALL_CARDS, BOMB, DOG, FULLHOUSE, HANDS, PAIR, PASS, PHOENIX, PLAYED_BY, RANK, RANK_MASKS,
                        SINGLE, STAIR, TRIPLE, TYPE, bit, count_cards)


@njit(cache=True)
def add_chances(work, n, s, player, version):
    """
    Exakte Chancen [lo, hi] je Kombination in work[4], jeder Mitspieler für sich gerechnet.

    Version 1: lo = irgendein Mitspieler hat eine niedrigere, hi = irgendeiner hat eine höhere Kombination gleicher Art oder
    eine Bombe. Die Mitspieler gelten als unabhängig voneinander, ebenso Bomben und höhere Kombinationen.

    Version 2: beides als Durchschnitt der drei Mitspieler, und lo zählt nur, soweit niemand überstechen kann. Sonst läge lo
    früh in der Runde fast immer bei 1 und würde nichts unterscheiden.
    """
    out, values = work[0], work[4]
    played = s[PLAYED_BY] | s[PLAYED_BY + 1] | s[PLAYED_BY + 2] | s[PLAYED_BY + 3]
    hidden = ALL_CARDS & ~played & ~s[HANDS + player]
    size = count_cards(hidden)
    counts = np.zeros(17, np.int64)
    for r in range(17):
        counts[r] = count_cards(hidden & RANK_MASKS[r])
    suits = np.zeros((4, 15), np.int64)
    for r in range(2, 15):
        for suit in range(4):
            suits[suit, r] = hidden & bit(2 + 4 * (r - 2) + suit) != 0
    trick_rank = s[RANK] // 2 if s[TYPE] != PASS else 0
    any_bomb = miss_chance(counts, PAIR_LIKE, 4, 0, 99) * miss_flush(suits, size, 5, 5)

    for i in range(n):
        cards, kind, length, rank = out[i, 0], out[i, 1], out[i, 2], out[i, 3] // 2
        if i and out[i, 1] == out[i - 1, 1] and out[i, 2] == out[i - 1, 2] and out[i, 3] == out[i - 1, 3]:
            values[i] = values[i - 1]
            continue
        if cards == DOG:
            values[i, 0], values[i, 1] = 0.0, 1.0
            continue
        if kind == BOMB:
            lower = np.zeros(15)
            higher = miss_flush(suits, size, length, rank) if length > 4 else (
                miss_chance(counts, PAIR_LIKE, 4, rank, 99) * miss_flush(suits, size, 5, 5))
        elif kind == SINGLE:
            if cards == PHOENIX:
                # Er schlägt alles bis zum As und wird von allem gestochen, was höher ist als der Stich.
                low, high = counts[1:15].sum(), counts[max(trick_rank, 1) + 1:16].sum()
            else:
                low = counts[1:rank].sum() + (counts[16] if rank > 1 else 0)
                high = counts[rank + 1:16].sum() + (counts[16] if rank < 15 else 0)
            lower, higher = miss_single(counts, low), miss_single(counts, high) * any_bomb
        else:
            if kind == PAIR or kind == TRIPLE:
                shape, need = PAIR_LIKE, length
            elif kind == FULLHOUSE:
                shape, need = FULLHOUSE_LIKE, 0
            else:
                shape, need = (STAIR_LIKE, length // 2) if kind == STAIR else (STREET_LIKE, length)
            lower = miss_chance(counts, shape, need, 0, rank)
            higher = miss_chance(counts, shape, need, rank, 99) * any_bomb
        miss_lower, miss_higher, sum_lower, sum_higher = 1.0, 1.0, 0.0, 0.0
        for offset in range(1, 4):
            count = min(count_cards(s[HANDS + (player + offset) % 4]), 14)
            if count:
                miss_lower *= lower[count]
                miss_higher *= higher[count]
                sum_lower += 1 - lower[count]
                sum_higher += 1 - higher[count]
        values[i, 0], values[i, 1] = 1 - miss_lower, 1 - miss_higher
        if version == 2:
            values[i, 0], values[i, 1] = sum_lower / 3 * (1 - sum_higher / 3), sum_higher / 3


@njit(cache=True)
def play(work, s, player, version):
    """
    Wählt den Zug.

    :param version: 1 oder 2, siehe add_chances().
    :return: Nummer der Kombination in work[0], -1 = passen.
    """
    n, can_pass, index = simple_play(work, s, player)
    if index != OPEN:
        return index
    add_chances(work, n, s, player, version)
    return rated_play(work, n, can_pass, s, player)
