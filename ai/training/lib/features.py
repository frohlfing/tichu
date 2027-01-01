"""
Eingabe des Netzes: die Spielsituation nach einer Entscheidung als ganze Zahlen, nur mit dem, was der Spieler weiß.

Beschrieben wird die Spielsituation gleich nach dem Zug, noch vor dem Einkassieren. Alle Entscheidungen teilen sich dieselben
Merkmale; ab Nummer 381 steht, um was für eine Entscheidung es geht (bei einem gewöhnlichen Zug ist dort alles 0). Plätze zählen
relativ zum Spieler: 0 = selbst, 1 = rechts, 2 = Partner, 3 = links.

Neue Merkmale kommen immer hinten dazu: Ältere Netze kennen sie nicht und übergehen sie (lib/net.py).
"""

import numpy as np
from numba import njit

from lib import engine as e

INPUTS = 1267
"""Zahl der Merkmale."""

AT_GRAND, AT_SCHUPF, AT_WISH, AT_DRAGON, AT_BOMB, AT_TURN = 381, 382, 385, 386, 388, 389
"""Art der Entscheidung: großes Tichu; Schupfen an rechts, Partner, links; Wunsch; Drache an rechts, links; keine Bombe
außer der Reihe, dahinter, wer am Zug ist (1, 2, 3)."""

AT_FLUSH, AT_TOTAL, AT_MISSING, AT_RECEIVED = 400, 403, 405, 421
"""Eigene Farbbombe nach der Entscheidung (ja, Länge, höchster Rang); Stand der Partie (eigenes Team, Gegner); dahinter
je Team, ob ihm höchstens so viele Punkte bis 1000 fehlen wie in MISSING; erhaltene Schupfkarten je Geber und Rang."""

AT_NOTES, NOTES, AT_FLUSH_LEFT = 472, 71, 685
"""Notizzettel: je Mitspieler NOTES Merkmale, worauf er gepasst hat und welchen gewünschten Rang er nicht hat (siehe _write_notes()); dahinter,
ob noch jemand eine Farbbombe haben kann und bis zu welchem Rang."""

AT_MOVES, MOVE, LISTED = 687, 29, 20
"""Zugliste: für die letzten LISTED Züge, der neueste zuerst, je MOVE Merkmale: Spieler (4), Typ (7, keiner = gepasst), eröffnet den Stich, mit Phönix, Länge, Rang (1 bis 15)."""

OPEN, OPEN_CARDS = INPUTS + 2 * e.MOVE_COUNT, 3 * 56
"""Ganz hinten: die Karten von rechts, Partner und links, wie die eigenen in _card_bits(). Das weiß der Spieler nicht, es ist nur für Lehrer und Schummler."""

FEATURES = OPEN + OPEN_CARDS
"""Länge einer Zeile. Hinter den Merkmalen stehen alle Züge der Runde, der neueste zuerst, für Netze mit Gedächtnis; je Zug zwei Zahlen: Spieler (2 Bits), Typ (3),
eröffnet den Stich, mit Phönix, eine 1; dahinter Länge (4) und Rang (4). Zuletzt kommen die offenen Karten."""

MISSING = np.array([50, 100, 150, 200, 300, 400, 500, 700])
"""Grenzen für die fehlenden Punkte."""


def _scales() -> np.ndarray:
    """Faktor je Merkmal, der die ganzen Zahlen auf etwa 0 bis 1 bringt."""
    scale = np.ones(INPUTS, np.float32)
    scale[185] = 1 / 14                 # Länge der obersten Kombination
    scale[186] = 1 / 30                 # ihr Rang
    scale[240:291] = 1 / 2              # gespielte Karten je Rang
    scale[370:375] = 1 / 20             # Punkte in Fünfern
    scale[401:403] = 1 / 14             # Länge und Rang der Farbbombe
    scale[403:405] = 1 / 100            # Stand der Partie in Zehnern
    for i in range(3):
        scale[AT_NOTES + NOTES * i + 54:AT_NOTES + NOTES * i + 58] = 1 / 14     # Drilling, Straße, Treppe, Full House
    scale[AT_FLUSH_LEFT + 1] = 1 / 14
    scale[AT_MOVES + 13::MOVE] = 1 / 14     # Länge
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
def _write_notes(x, s, player, unseen):
    """
    Der Notizzettel. Je Mitspieler die niedrigste Einzelkarte (1 bis 14), auf die er gepasst hat, vom Partner und vom Gegner; ebenso
    das niedrigste Paar (2 bis 14); Drilling, Straße, Treppe, Full House als 15 - Rang (je niedriger, desto mehr verrät es,
    0 = nie gepasst); der gewünschte Rang (2 bis 14), wenn er ihn nicht haben kann.

    :param unseen: Karten, die die anderen noch haben.
    """
    most = 0  # Karten des Mitspielers mit den meisten
    for i in range(1, 4):
        other, start = (player + i) % 4, AT_NOTES + NOTES * (i - 1)
        lowest = s[e.LOWEST + 8 * other:e.LOWEST + 8 * other + 8]
        for k in range(2):
            if lowest[k]:
                x[start + 14 * k + lowest[k] - 1] = 1
            if lowest[2 + k]:
                x[start + 28 + 13 * k + lowest[2 + k] - 2] = 1
        for k in range(4):
            if lowest[4 + k]:
                x[start + 54 + k] = 15 - lowest[4 + k]
        if s[e.WITHOUT + other]:
            x[start + 58 + s[e.WITHOUT + other] - 2] = 1
        most = max(most, e.count_cards(s[e.HANDS + other]))
    # Fünf Karten einer Farbe hintereinander: Gleiche Farbe heißt je Rang vier Nummern weiter.
    if most >= 5:
        runs = unseen & ~(e.DOG | e.MAHJONG | e.DRAGON_CARD | e.PHOENIX)
        runs &= runs >> 4 & runs >> 8 & runs >> 12 & runs >> 16
        for rank in range(10, 1, -1):
            if runs & e.RANK_MASKS[rank]:
                x[AT_FLUSH_LEFT], x[AT_FLUSH_LEFT + 1] = 1, rank + 4
                break


@njit(cache=True)
def _write_moves(x, s, player):
    """Die Züge der Runde vor dieser Entscheidung: die letzten als Merkmale, alle in Kurzform."""
    for i in range(e.MOVE_COUNT):
        move, start = s[e.MOVES + i], AT_MOVES + MOVE * i
        if not move:
            break
        other, kind, rank = ((move & 3) - player) % 4, move >> 2 & 7, move >> 11 & 31
        x[INPUTS + 2 * i] = other | move & 124 | 128
        x[INPUTS + 2 * i + 1] = move >> 7 & 15 | rank << 4
        if i >= LISTED:
            continue
        x[start + other] = 1
        if kind == e.PASS:
            continue
        x[start + 4 + kind] = 1
        x[start + 11], x[start + 12], x[start + 13] = move >> 5 & 1, move >> 6 & 1, move >> 7 & 15
        if rank:
            x[start + 13 + rank] = 1


@njit(cache=True)
def write_features(x, s, player, cards, kind, length, rank):
    """
    Schreibt die Merkmale der Spielsituation, nachdem der Spieler am Zug die Kombination gespielt hat (cards = 0: gepasst).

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
    # Farbbombe, die auf der Hand bleibt
    flush = e.best_flush(rest)
    if flush:
        x[AT_FLUSH], x[AT_FLUSH + 1], x[AT_FLUSH + 2] = 1, flush // 16, flush % 16
    # Stand der Partie in Zehnern, um 1000 verschoben
    for i in range(2):
        total = s[e.TOTAL + (player + i) % 2]
        x[AT_TOTAL + i] = min(255, max(0, (total + 1000) // 10))
        for k in range(len(MISSING)):
            x[AT_MISSING + len(MISSING) * i + k] = 1000 - total <= MISSING[k]
    # Welche Karte kam beim Schupfen von wem?
    if s[e.PHASE] != e.SCHUPF:
        for i in range(1, 4):
            card = s[e.GIVEN + 3 * ((player + i) % 4) + 3 - i]
            x[AT_RECEIVED + 17 * (i - 1) + e.CARD_RANKS[card]] = 1
    _write_notes(x, s, player, e.ALL_CARDS & ~played & ~hand)
    _write_moves(x, s, player)
    for i in range(3):
        _card_bits(x, OPEN + 56 * i, s[e.HANDS + (player + i + 1) % 4])
