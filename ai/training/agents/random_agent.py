"""
random-agent: würfelt jede Entscheidung. Er sagt nie Tichu an und wirft keine Bomben außer der Reihe.
"""

import numpy as np
from numba import njit

from lib import engine as e


@njit(cache=True)
def decide_schupf(s, player):
    """Karten zum Schupfen [an rechts, an Partner, an links]."""
    hand = s[e.HANDS + player]
    right = e.pick_card(hand)
    partner = e.pick_card(hand & ~e.bit(right))
    left = e.pick_card(hand & ~e.bit(right) & ~e.bit(partner))
    return right, partner, left


@njit(cache=True)
def pick_play(marks, n, can_pass, options):
    """Zufällige Möglichkeit: Nummer der Kombination, -1 = passen."""
    skip = np.random.randint(0, options)
    for i in range(-1 if can_pass else 0, n):
        if i < 0 or marks[i]:
            if not skip:
                return i
            skip -= 1
    return -1


@njit(cache=True)
def play(work, s, player):
    """
    Wählt den Zug.

    :return: Nummer der Kombination in work[0], -1 = passen.
    """
    n = e.build_combinations(work, s[e.HANDS + player])
    count, can_pass = e.mark_playable(work, n, s)
    if count + can_pass == 1:
        return -1 if can_pass else np.argmax(work[5][:n])
    return pick_play(work[5], n, can_pass, count + can_pass)


@njit(cache=True)
def decide_wish():
    """Wunsch."""
    return np.random.randint(2, 15)


@njit(cache=True)
def decide_dragon(player):
    """Gegner, der den Stich mit dem Drachen bekommt."""
    return (player + 1 + 2 * np.random.randint(0, 2)) % 4
