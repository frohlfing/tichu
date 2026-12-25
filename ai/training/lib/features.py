"""
Eingabe des Netzes: die Lage nach einer Entscheidung als ganze Zahlen, nur mit dem, was der Spieler weiß.

Beschrieben wird die Lage gleich nach dem Zug, noch vor dem Einkassieren. Alle Entscheidungen teilen sich dieselben
Merkmale; ab Nummer 381 steht, um was für eine Entscheidung es geht (bei einem gewöhnlichen Zug ist dort alles 0). Plätze zählen relativ zum Spieler: 0 = selbst,
1 = rechts, 2 = Partner, 3 = links.
"""

import numpy as np
from numba import njit

from lib import engine as e

FEATURES = 400
"""Zahl der Merkmale."""

AT_GRAND, AT_SCHUPF, AT_WISH, AT_DRAGON, AT_BOMB, AT_TURN = 381, 382, 385, 386, 388, 389
"""Art der Entscheidung: großes Tichu; Schupfen an rechts, Partner, links; Wunsch; Drache an rechts, links; keine Bombe
außer der Reihe, dahinter, wer am Zug ist (1, 2, 3)."""


def _scales() -> np.ndarray:
    """Faktor je Merkmal, der die ganzen Zahlen auf etwa 0 bis 1 bringt."""
    scale = np.ones(FEATURES, np.float32)
    scale[185] = 1 / 14                 # Länge der obersten Kombination
    scale[186] = 1 / 30                 # ihr Rang
    scale[240:291] = 1 / 2              # gespielte Karten je Rang
    scale[370:375] = 1 / 20             # Punkte in Fünfern
    return scale


SCALES = _scales()


@njit(cache=True)
def _card_bits(x, start, cards):
    """56 Merkmale: je Rang mindestens 1, 2, 3, 4 Karten, dazu die vier Sonderkarten."""
    for r in range(2, 15):
        for k in range(e.count_cards(cards & e.RANK_MASKS[r])):
            x[start + 4 * (r - 2) + k] = 1
    x[start + 52] = cards & e.DOG != 0
    x[start + 53] = cards & e.MAHJONG != 0
    x[start + 54] = cards & e.DRAGON_CARD != 0
    x[start + 55] = cards & e.PHOENIX != 0


@njit(cache=True)
def write_features(x, s, player, cards, kind, length, rank):
    """
    Schreibt die Merkmale der Lage, nachdem der Spieler am Zug die Kombination gespielt hat (cards = 0: gepasst).

    :param x: Zeile mit FEATURES Einträgen (uint8).
    """
    x[:] = 0
    hand = s[e.HANDS + player]
    rest = hand & ~cards
    played = s[e.PLAYED_BY] | s[e.PLAYED_BY + 1] | s[e.PLAYED_BY + 2] | s[e.PLAYED_BY + 3]
    _card_bits(x, 0, rest)
    _card_bits(x, 56, e.ALL_CARDS & ~played & ~hand)
    _card_bits(x, 112, cards)

    # Oberste Kombination nach dem Zug (168): Typ, Besitzer, Länge, Rang; wer auf sie gepasst hat
    if cards:
        top_kind, top_length, owner = kind, length, 0
        top_rank = e.played_rank(s, cards, rank)
    else:
        top_kind, top_length, top_rank, owner = s[e.TYPE], s[e.LENGTH], s[e.RANK], (s[e.OWNER] - player) % 4
    if top_kind != e.PASS:
        x[168 + top_kind] = 1
        x[176 + owner] = 1
    x[185], x[186] = top_length, top_rank
    x[180] = (cards or s[e.CARDS]) == e.DRAGON_CARD
    x[181] = cards == 0
    for i in range(1, 4):
        x[181 + i] = not cards and s[e.PASSED + (player + i) % 4] != 0

    # Handkarten der anderen (187): genau 0 bis 14, dazu je acht Plätze Reserve
    for i in range(1, 4):
        x[187 + 15 * (i - 1) + e.count_cards(s[e.HANDS + (player + i) % 4])] = 1
    # Wunsch (232) offen, danach je Rang ab 342
    wish = s[e.WISHED]
    if wish and not cards & e.RANK_MASKS[wish]:
        x[232] = 1
        x[342 + wish - 2] = 1
    # Was die anderen gespielt haben (240), abgegebene Karten, die noch nicht gespielt sind (291)
    for i in range(1, 4):
        other = s[e.PLAYED_BY + (player + i) % 4]
        for r in range(17):
            x[240 + 17 * (i - 1) + r] = e.count_cards(other & e.RANK_MASKS[r])
        card = s[e.GIVEN + 3 * player + i - 1]
        if card >= 0 and not other & e.bit(card):
            x[291 + 17 * (i - 1) + e.CARD_RANKS[card]] = 1
    # Ansagen (355), wer zuerst fertig war (363), wie viele fertig sind (368)
    for i in range(4):
        announced = s[e.ANNOUNCED + (player + i) % 4]
        if announced:
            x[355 + 2 * i + announced - 1] = 1
    finished = s[e.FINISHED] + (rest == 0)
    x[363 + (4 if not finished else (s[e.ORDER] - player) % 4 if s[e.FINISHED] else 0)] = 1
    x[368] = finished >= 1
    x[369] = finished >= 2
    # Punkte in Fünfern (370): im Stich, dann je Platz; um 25 verschoben, damit nichts negativ wird
    x[370] = (s[e.TRICK_POINTS] + e.card_points(cards) + 25) // 5
    for i in range(4):
        x[371 + i] = (s[e.POINTS + (player + i) % 4] + 25) // 5
    x[375 + min(5, e.count_cards(rest))] = 1
