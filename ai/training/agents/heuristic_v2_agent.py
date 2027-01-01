"""
heuristik-v2: spielt nach Regeln, die beschreiben, wie gute Menschen spielen.

Jede Möglichkeit bekommt Punkte: Zu jeder Regel, die auf sie zutrifft, zählen die Punkte aus heuristic_v2_rules.py. Gewählt wird die
Möglichkeit mit den meisten Punkten. So lässt sich jede Entscheidung begründen. Wie viele Punkte eine Regel zählt, hat
fit_rules.py aus Partien der Brettspielwelt bestimmt.

Er ist nur Gegner und Messlatte; die KI am Tisch lernt selbst.
"""

import numpy as np
from numba import njit

from agents.heuristic_v2_rules import BOMB_RULES, DRAGON_RULES, GRAND_RULES, MOVE_RULES, SCHUPF_RULES, TICHU_RULES, WISH_RULES
from lib.engine import (ALL_CARDS, ANNOUNCED, BOMB, CARDS, CARD_RANKS, DOG, DRAGON, DRAGON_CARD, FINISHED, FULLHOUSE, GIVEN,
                        HANDS, LENGTH, MAHJONG, OWNER, PAIR, PASS, PHASE, PHOENIX, PLAY, PLAYED_BY, RANK, RANK_MASKS, SINGLE,
                        STAIR, STREET, TAKE, TOTAL, TRICK_POINTS, TRIPLE, TURN, TYPE, bit, build_combinations, count_cards,
                        has_bomb, is_playable, is_round_decided, mark_playable, played_rank)


def _points(rules: dict) -> np.ndarray:
    """Die Punkte einer Tabelle aus heuristic_v2_rules.py."""
    return np.array([points for _, points in rules.values()])


GRAND_POINTS, SCHUPF_POINTS, TICHU_POINTS = _points(GRAND_RULES), _points(SCHUPF_RULES), _points(TICHU_RULES)
MOVE_POINTS, WISH_POINTS = _points(MOVE_RULES), _points(WISH_RULES)
DRAGON_POINTS, BOMB_POINTS = _points(DRAGON_RULES), _points(BOMB_RULES)

START = (13, 11)
"""Ab diesem Rang gelten eine Einzelkarte und ein Paar zu Beginn als stark, siehe find_strong()."""

SCHUPF_ORDER = (1, 0, 2)
"""Zuerst die Karte für den Partner, dann rechts, dann links."""

# Nummern der Regeln, in der Reihenfolge der Tabellen
(G_BASE, G_ACES, G_DRAGON, G_PHOENIX, G_KINGS, G_DOG, G_MAHJONG, G_BOMB, G_MANY_TOPS, G_TURNS, G_OPPONENT, G_BEHIND,
 G_AHEAD) = range(len(GRAND_RULES))
(T_BASE, T_TURNS, T_WEAK, T_ACES, T_DRAGON, T_PHOENIX, T_KINGS, T_BOMB, T_DOG, T_LEAD, T_OPPONENT, T_FEW, T_BEHIND,
 T_AHEAD) = range(len(TICHU_RULES))
(S_PARTNER_RANK, S_PARTNER_ACE, S_PARTNER_DRAGON, S_PARTNER_PHOENIX, S_PARTNER_DOG, S_PARTNER_MAHJONG, S_PARTNER_TICHU_TOP,
 S_PARTNER_TICHU_DOG, S_OWN_TICHU_TOP, S_MANY_TOPS, S_PARTNER_TURNS, S_PARTNER_WEAK, S_PARTNER_LOW, S_RANK, S_HIGH, S_TOP, S_DOG,
 S_DOG_TICHU, S_DOG_PARTNER_TICHU, S_DOG_OWN_TICHU, S_MAHJONG, S_TURNS, S_WEAK, S_BOMB, S_SAME, S_ODD_LEFT, S_EVEN_RIGHT,
 S_PAIR) = range(len(SCHUPF_RULES))
(P_OPPONENT, P_PARTNER, P_PARTNER_HIGH, P_PARTNER_RANK, P_PARTNER_FEW, P_TURNS, P_RANK, P_POINTS, P_FEW, P_TICHU, P_PARTNER_TICHU, P_LAST, P_OWN_TICHU, P_CLOSE, P_FRESH,
 F_TURNS, F_WEAK, F_JUMP, F_HIGH, F_ACE, F_DRAGON, F_PHOENIX, F_IN_PHOENIX, F_TOP_POINTS, F_TOP_EARLY, F_TOP_FEW, F_PARTNER_TOP, F_PARTNER_WEAK, F_TOP_TICHU, F_TOP_OWN,
 F_ONE_LEFT, F_LONG, B_BOMB, B_POINTS, B_DANGER, B_CLOSE, B_TOP, B_DRAGON, B_PARTNER, B_BREAK, A_FINISH, A_FINISH_PARTNER, A_SURE, A_SURE_CLOSE, A_WINNING, A_CLOSE, L_TURNS, L_WEAK, L_PAIR,
 L_TRIPLE, L_FULLHOUSE, L_STAIR, L_STREET, L_LENGTH, L_SINGLE_RANK, L_PAIR_RANK, L_RANK, L_ONE_LEFT, L_DOG, L_DOG_PARTNER,
 L_DOG_OWN, L_DOG_STRONG, L_SURE, L_LOW_STRONG, L_ACE, L_DRAGON, L_PHOENIX, L_IN_PHOENIX, L_OPPONENT_ONE, L_OPPONENT_ONE_RANK, L_OPPONENT_TWO, L_PARTNER_ONE,
 L_MAHJONG, L_MAHJONG_STREET) = range(len(MOVE_RULES))
(W_TO_RIGHT, W_TO_LEFT, W_TO_PARTNER, W_HAS, W_RANK, W_ACE, W_NEEDED) = range(len(WISH_RULES))
(D_CARDS, D_FEW, D_TICHU, D_RIGHT) = range(len(DRAGON_RULES))
(O_BASE, O_POINTS, O_PARTNER, O_DRAGON, O_TICHU, O_FEW, O_FINISH, O_CLOSE, O_OWN_TICHU, O_TURNS, O_TOP, O_PARTNER_TICHU) = range(
    len(BOMB_RULES))


# --- Die Hand einschätzen --------------------------------------------------------------------------------------------

@njit(cache=True)
def _count_groups(counts, phoenix, strong):
    """Züge ohne Straßen und Treppen, und wie viele davon schwach sind: 100 x Züge + schwache."""
    turns = weak = triples = pairs = 0
    for r in range(1, 15):
        k = counts[r]
        if not k:
            continue
        turns += 1
        if k == 1:
            weak += r < strong[0]
        elif k == 2:
            pairs += 1
            weak += r < strong[1]
        elif k == 3:
            triples += 1
    houses = min(triples, pairs)
    turns -= houses
    weak = max(0, weak - houses)
    if phoenix and weak:
        weak -= 1
    return 100 * turns + weak


RUNS = np.array([(1, low, high) for low in range(1, 11) for high in range(low + 4, 15)]
                + [(2, low, high) for low in range(2, 14) for high in range(low + 1, 15)], np.int64)
"""Alle Straßen und Treppen: Karten je Rang, niedrigster und höchster Rang."""


@njit(cache=True)
def _take_run(counts, phoenix, run, rest):
    """
    Nimmt eine Straße oder Treppe heraus; rest nimmt auf, was übrig bleibt.

    :return: 0 = geht nicht, 1 = geht, 2 = geht nur mit dem Phönix.
    """
    width, low, high = RUNS[run]
    missing = 0
    for r in range(low, high + 1):
        if counts[r] < width:
            missing += width - counts[r]
            if missing > phoenix or r == 1:
                return 0
    for r in range(17):
        rest[r] = max(0, counts[r] - width) if low <= r <= high else counts[r]
    return 1 + missing


@njit(cache=True)
def _best_runs(counts, phoenix, strong):
    """Wie _count_groups(), aber mit bis zu zwei Straßen oder Treppen, wenn das Züge spart."""
    best = _count_groups(counts, phoenix, strong)
    rest, last = np.empty(17, np.int64), np.empty(17, np.int64)
    for first in range(len(RUNS)):
        found = _take_run(counts, phoenix, first, rest)
        if not found:
            continue
        joker = phoenix and found == 1
        best = min(best, 100 + _count_groups(rest, joker, strong))
        if rest.sum() >= 4:
            for second in range(first, len(RUNS)):
                other = _take_run(rest, joker, second, last)
                if other:
                    best = min(best, 200 + _count_groups(last, joker and other == 1, strong))
    return best


@njit(cache=True)
def plan_hand(hand, strong):
    """
    Schätzt, wie viele Züge die Hand noch braucht.

    :param strong: Ab welchem Rang eine Einzelkarte und ein Paar stark sind.
    :return: Züge und wie viele davon schwach sind, also vermutlich überstochen werden.
    """
    counts = np.zeros(17, np.int64)
    for r in range(1, 15):
        counts[r] = count_cards(hand & RANK_MASKS[r])
    phoenix = hand & PHOENIX != 0
    value = _best_runs(counts, phoenix, strong)
    if phoenix and value < 100:
        value += 100
    turns, weak = value // 100, value % 100
    if hand & DRAGON_CARD:
        turns += 1
    if hand & DOG:
        turns, weak = turns + 1, weak + 1
    return turns, weak


@njit(cache=True)
def find_strong(s, player):
    """Ab welchem Rang eine Einzelkarte und ein Paar jetzt stark sind: Höchstens drei höhere sind noch im Spiel."""
    hidden = ALL_CARDS & ~s[HANDS + player]
    for p in range(4):
        hidden &= ~s[PLAYED_BY + p]
    singles, pairs = count_cards(hidden & (DRAGON_CARD | PHOENIX)), 0
    single, pair = START
    for r in range(14, 1, -1):
        if singles <= 3:
            single = min(single, r)
        if pairs <= 3:
            pair = min(pair, r)
        count = count_cards(hidden & RANK_MASKS[r])
        singles, pairs = singles + count, pairs + (count >= 2)
    return single, pair


@njit(cache=True)
def _count_tops(hand):
    """Zahl der Topkarten: Drache, Phönix, Asse."""
    return count_cards(hand & (DRAGON_CARD | PHOENIX | RANK_MASKS[14]))


@njit(cache=True)
def _lead(s, player):
    """Vorsprung des eigenen Teams vor der Runde in Punkten."""
    return s[TOTAL + player % 2] - s[TOTAL + 1 - player % 2]


# --- Ansagen ---------------------------------------------------------------------------------------------------------

@njit(cache=True)
def grand_rules(s, player, f):
    """Schreibt die Regeln für die Ansage eines großen Tichus nach f; nicht ansagen zählt 0."""
    hand = s[HANDS + player]
    f[:] = 0
    f[G_BASE] = 1
    f[G_ACES] = count_cards(hand & RANK_MASKS[14])
    f[G_DRAGON] = hand & DRAGON_CARD != 0
    f[G_PHOENIX] = hand & PHOENIX != 0
    f[G_KINGS] = count_cards(hand & RANK_MASKS[13])
    f[G_DOG] = hand & DOG != 0
    f[G_MAHJONG] = hand & MAHJONG != 0
    f[G_BOMB] = has_bomb(hand)
    f[G_MANY_TOPS] = max(0, _count_tops(hand) - 2)
    f[G_TURNS] = plan_hand(hand, START)[0]
    f[G_OPPONENT] = s[ANNOUNCED + (player + 1) % 4] > 0 or s[ANNOUNCED + (player + 3) % 4] > 0
    f[G_BEHIND] = max(0, -_lead(s, player)) / 100
    f[G_AHEAD] = max(0, _lead(s, player)) / 100


@njit(cache=True)
def decide_grand(s, player):
    """Großes Tichu?"""
    if s[ANNOUNCED + (player + 2) % 4]:
        return False
    f = np.empty(len(GRAND_POINTS))
    grand_rules(s, player, f)
    return (f * GRAND_POINTS).sum() > 0


@njit(cache=True)
def tichu_rules(s, player, f):
    """Schreibt die Regeln für die Ansage eines kleinen Tichus nach f; nicht ansagen zählt 0."""
    hand = s[HANDS + player]
    f[:] = 0
    f[T_BASE] = 1
    f[T_TURNS], f[T_WEAK] = plan_hand(hand, START)
    f[T_ACES] = count_cards(hand & RANK_MASKS[14])
    f[T_DRAGON] = hand & DRAGON_CARD != 0
    f[T_PHOENIX] = hand & PHOENIX != 0
    f[T_KINGS] = count_cards(hand & RANK_MASKS[13])
    f[T_BOMB] = has_bomb(hand)
    f[T_DOG] = hand & DOG != 0
    f[T_LEAD] = s[TYPE] == PASS
    f[T_OPPONENT] = s[ANNOUNCED + (player + 1) % 4] > 0 or s[ANNOUNCED + (player + 3) % 4] > 0
    f[T_FEW] = min(count_cards(s[HANDS + (player + 1) % 4]), count_cards(s[HANDS + (player + 3) % 4])) < 8
    f[T_BEHIND] = max(0, -_lead(s, player)) / 100
    f[T_AHEAD] = max(0, _lead(s, player)) / 100


@njit(cache=True)
def can_announce(s, player):
    """Ob der Spieler am Zug ein kleines Tichu ansagen darf und es nicht nach dem Partner täte."""
    return (s[FINISHED] == 0 and not s[ANNOUNCED + player] and not s[ANNOUNCED + (player + 2) % 4]
            and count_cards(s[HANDS + player]) == 14)


@njit(cache=True)
def decide_tichu(s, player):
    """Kleines Tichu, wenn der Spieler am Zug ist?"""
    if not can_announce(s, player):
        return False
    f = np.empty(len(TICHU_POINTS))
    tichu_rules(s, player, f)
    return (f * TICHU_POINTS).sum() > 0


# --- Schupfen --------------------------------------------------------------------------------------------------------

@njit(cache=True)
def schupf_rules(s, player, step, card, plan, f):
    """
    Schreibt die Regeln für eine Schupfkarte nach f.

    :param step: 0 = für rechts, 1 = für den Partner, 2 = für links.
    :param plan: plan_hand() der Hand mit der Karte.
    """
    hand, cards, rank = s[HANDS + player], bit(card), CARD_RANKS[card]
    own, partner, target = s[ANNOUNCED + player] > 0, s[ANNOUNCED + (player + 2) % 4] > 0, s[ANNOUNCED + (player + 1 + step) % 4] > 0
    is_top, is_dog = rank >= 14, cards == DOG
    turns, weak = plan_hand(hand & ~cards, START)
    turns, weak = turns - plan[0], weak - plan[1]
    f[:] = 0
    if step == 1:
        if 2 <= rank <= 14:
            f[S_PARTNER_RANK] = (rank - 2) / 12
        f[S_PARTNER_ACE] = rank == 14
        f[S_PARTNER_DRAGON] = cards == DRAGON_CARD
        f[S_PARTNER_PHOENIX] = cards == PHOENIX
        f[S_PARTNER_DOG] = is_dog
        f[S_PARTNER_MAHJONG] = cards == MAHJONG
        f[S_PARTNER_TICHU_TOP] = partner and is_top
        f[S_PARTNER_TICHU_DOG] = partner and is_dog
        f[S_OWN_TICHU_TOP] = own and is_top
        f[S_MANY_TOPS] = is_top and _count_tops(hand) >= 3
        f[S_PARTNER_TURNS], f[S_PARTNER_WEAK] = turns, weak
        f[S_PARTNER_LOW] = 2 <= rank < 10
    else:
        if 2 <= rank <= 14:
            f[S_RANK] = (rank - 2) / 12
        f[S_HIGH] = 11 <= rank <= 13
        f[S_TOP] = is_top
        f[S_DOG] = is_dog
        f[S_DOG_TICHU] = is_dog and target
        f[S_DOG_PARTNER_TICHU] = is_dog and partner
        f[S_DOG_OWN_TICHU] = is_dog and own
        f[S_MAHJONG] = cards == MAHJONG
        f[S_TURNS], f[S_WEAK] = turns, weak
        given = s[GIVEN + 3 * player]
        f[S_SAME] = step == 2 and given >= 0 and CARD_RANKS[given] == rank
        f[S_ODD_LEFT] = step == 2 and 2 <= rank <= 14 and rank % 2 == 1
        f[S_EVEN_RIGHT] = step == 0 and 2 <= rank <= 14 and rank % 2 == 0
        f[S_PAIR] = 2 <= rank <= 14 and count_cards(hand & RANK_MASKS[rank]) == 2
    f[S_BOMB] = has_bomb(hand) and not has_bomb(hand & ~cards)


@njit(cache=True)
def decide_schupf(s, player):
    """Karten zum Schupfen [an rechts, an Partner, an links]."""
    hand, f, given = s[HANDS + player], np.empty(len(SCHUPF_POINTS)), np.zeros(3, np.int64)
    for step in SCHUPF_ORDER:
        plan, best = plan_hand(s[HANDS + player], START), -np.inf
        for card in range(56):
            if s[HANDS + player] & bit(card):
                schupf_rules(s, player, step, card, plan, f)
                value = (f * SCHUPF_POINTS).sum()
                if value > best:
                    best, given[step] = value, card
        s[HANDS + player] &= ~bit(given[step])
        s[GIVEN + 3 * player + step] = given[step]
    s[HANDS + player] = hand
    s[GIVEN + 3 * player:GIVEN + 3 * player + 3] = -1
    return given[0], given[1], given[2]


# --- Ausspielen ------------------------------------------------------------------------------------------------------

@njit(cache=True)
def _is_sure(s, player, cards, kind, length, rank):
    """Ob kein Gegner die Kombination mehr überstechen kann, Bomben ausgenommen."""
    if cards == DRAGON_CARD:
        return True
    right, left = count_cards(s[HANDS + (player + 1) % 4]), count_cards(s[HANDS + (player + 3) % 4])
    if max(right, left) < length:
        return True
    hidden = ALL_CARDS & ~s[HANDS + player]
    for p in range(4):
        hidden &= ~s[PLAYED_BY + p]
    joker = hidden & PHOENIX != 0
    if kind == SINGLE:
        if hidden & DRAGON_CARD or joker:
            return False
        for r in range(rank // 2 + 1, 15):
            if hidden & RANK_MASKS[r]:
                return False
        return True
    if kind in (PAIR, TRIPLE, FULLHOUSE):
        need = 2 if kind == PAIR else 3
        for r in range(rank // 2 + 1, 15):
            if count_cards(hidden & RANK_MASKS[r]) + joker >= need:
                return False
        return True
    return rank == 28


@njit(cache=True)
def move_rules(s, player, cards, kind, length, rank, plan, after, f):
    """
    Schreibt die Regeln für einen Zug nach f.

    :param cards: Karten, 0 = passen; kind, length und rank wie in build_combinations().
    :param plan: plan_hand() der Hand vor dem Zug.
    :param after: Dasselbe danach.
    """
    f[:] = 0
    hand, partner = s[HANDS + player], (player + 2) % 4
    right, left = (player + 1) % 4, (player + 3) % 4
    owner, points = s[OWNER], s[TRICK_POINTS] / 25
    own_tichu, partner_tichu = s[ANNOUNCED + player] > 0, s[ANNOUNCED + partner] > 0 and s[FINISHED] == 0
    if not cards:
        if owner == partner:
            f[P_PARTNER] = 1
            f[P_PARTNER_HIGH] = s[RANK] >= 24 or s[LENGTH] > 2
            f[P_PARTNER_RANK] = s[RANK] / 28
            f[P_PARTNER_FEW] = count_cards(s[HANDS + partner]) <= 3
            f[P_PARTNER_TICHU] = partner_tichu
        else:
            f[P_OPPONENT] = 1
            f[P_POINTS] = points
            f[P_FEW] = count_cards(s[HANDS + owner]) <= 3
            f[P_TICHU] = s[ANNOUNCED + owner] > 0 and s[FINISHED] == 0
            f[P_LAST] = owner == right
            f[P_RANK] = s[RANK] / 28
        f[P_OWN_TICHU] = own_tichu
        f[P_CLOSE] = plan[0] <= 2
        f[P_TURNS] = plan[0]
        f[P_FRESH] = count_cards(hand) == 14
        return
    turns, weak, rest = after[0] - plan[0] + 1, after[1] - plan[1], hand & ~cards
    level = rank // 2 if cards != PHOENIX else 0
    is_top = cards in (DRAGON_CARD, PHOENIX) or (level == 14 and length < 5)
    few = min(count_cards(s[HANDS + right]), count_cards(s[HANDS + left]))
    if not rest:
        f[A_FINISH] = 1
        f[A_FINISH_PARTNER] = partner_tichu
    else:
        sure = _is_sure(s, player, cards, kind, length, played_rank(s, cards, rank))
        f[A_SURE] = sure
        f[A_SURE_CLOSE] = sure and after[0] <= 2
        f[A_WINNING] = sure and after[1] <= 1
        f[A_CLOSE] = not sure and after[1] == 0
        f[L_SURE] = sure and s[TYPE] == PASS
    if kind == BOMB:
        f[B_BOMB] = 1
        f[B_POINTS] = points
        f[B_CLOSE] = after[0] == 1
        f[B_TOP] = s[TYPE] != PASS and s[RANK] >= 28 and s[LENGTH] < 5
        f[B_DRAGON] = s[CARDS] == DRAGON_CARD
        f[B_PARTNER] = s[TYPE] != PASS and owner == partner
        f[B_DANGER] = s[TYPE] != PASS and owner != partner and (count_cards(s[HANDS + owner]) <= 3 or s[ANNOUNCED + owner] > 0)
        return
    f[B_BREAK] = has_bomb(hand) and not has_bomb(rest)
    if s[TYPE] != PASS:
        f[F_TURNS], f[F_WEAK] = turns, weak
        if cards != PHOENIX and cards != DRAGON_CARD:
            f[F_JUMP] = (rank - s[RANK]) / 10
            f[F_HIGH] = 11 <= level <= 13
        f[F_ACE] = level == 14 and length < 5
        f[F_DRAGON] = cards == DRAGON_CARD
        f[F_PHOENIX] = cards == PHOENIX
        f[F_IN_PHOENIX] = length > 1 and cards & PHOENIX != 0
        if is_top:
            f[F_TOP_POINTS] = points
            f[F_TOP_EARLY] = count_cards(hand) > 10
            f[F_TOP_FEW] = few <= 3
            f[F_PARTNER_TOP] = owner == partner
            f[F_TOP_TICHU] = owner != partner and s[ANNOUNCED + owner] > 0
            f[F_TOP_OWN] = own_tichu
        f[F_PARTNER_WEAK] = weak if owner == partner else 0
        f[F_ONE_LEFT] = after[0] == 1
        f[F_LONG] = length >= 5
        return
    f[L_ONE_LEFT] = after[0] == 1
    if cards == DOG:
        f[L_DOG] = 1
        f[L_DOG_PARTNER] = partner_tichu
        f[L_DOG_OWN] = own_tichu
        f[L_DOG_STRONG] = _count_tops(rest)
        return
    f[L_TURNS], f[L_WEAK] = turns, weak
    f[L_PAIR], f[L_TRIPLE], f[L_FULLHOUSE] = kind == PAIR, kind == TRIPLE, kind == FULLHOUSE
    f[L_STAIR], f[L_STREET], f[L_LENGTH] = kind == STAIR, kind == STREET, length / 5
    f[L_IN_PHOENIX] = length > 1 and cards & PHOENIX != 0
    f[L_MAHJONG], f[L_MAHJONG_STREET] = cards == MAHJONG, length > 1 and cards & MAHJONG != 0
    if kind == SINGLE:
        if level < 15:
            f[L_SINGLE_RANK] = max(0, level - 2) / 12
            f[L_LOW_STRONG] = (1 - f[L_SINGLE_RANK]) * _count_tops(rest)
        f[L_ACE], f[L_DRAGON], f[L_PHOENIX] = level == 14, cards == DRAGON_CARD, cards == PHOENIX
        f[L_OPPONENT_ONE] = few == 1
        f[L_OPPONENT_ONE_RANK] = few == 1 and level >= 12
        f[L_PARTNER_ONE] = count_cards(s[HANDS + partner]) == 1 and level < 10
    elif kind == PAIR:
        f[L_PAIR_RANK] = (level - 2) / 12
        f[L_OPPONENT_TWO] = few == 2
    else:
        f[L_RANK] = (level - 2) / 12


@njit(cache=True)
def _group(cards):
    """Kennzahl der Karten ohne ihre Farben, damit gleichwertige Kombinationen nur einmal eingeschätzt werden."""
    result = np.int64(0)
    for r in range(17):
        result = 5 * result + count_cards(cards & RANK_MASKS[r])
    return result


@njit(cache=True)
def plan_moves(work, n, hand, strong):
    """Schreibt zu jeder spielbaren Kombination plan_hand() der Restkarten nach work[4]."""
    out, values, marks, groups, m = work[0], work[4], work[5], work[1], 0
    for i in range(n):
        if not marks[i]:
            continue
        group, known = _group(out[i, 0]), -1
        for k in range(m):
            if groups[0, k] == group:
                known = groups[1, k]
                break
        if known >= 0:
            values[i, 0], values[i, 1] = values[known, 0], values[known, 1]
        else:
            values[i, 0], values[i, 1] = plan_hand(hand & ~out[i, 0], strong)
            groups[0, m], groups[1, m] = group, i
            m += 1


@njit(cache=True)
def play(work, s, player):
    """
    Wählt den Zug.

    :return: Nummer der Kombination in work[0], -1 = passen.
    """
    hand = s[HANDS + player]
    n = build_combinations(work, hand)
    count, can_pass = mark_playable(work, n, s)
    out, values, marks = work[0], work[4], work[5]
    if count + can_pass == 1:
        return -1 if can_pass else np.argmax(marks[:n])
    strong = find_strong(s, player)
    plan_moves(work, n, hand, strong)
    plan, f, best, best_value = plan_hand(hand, strong), np.empty(len(MOVE_POINTS)), -1, -np.inf
    chances = 0.0
    for i in range(n):
        if marks[i]:
            after = np.int64(values[i, 0]), np.int64(values[i, 1])
            move_rules(s, player, out[i, 0], out[i, 1], out[i, 2], out[i, 3], plan, after, f)
            value = (f * MOVE_POINTS).sum()
            chances += np.exp(value)
            if value > best_value:
                best, best_value = i, value
    if can_pass:
        # Erst passen oder spielen, dann was: Sonst gewänne Passen schon, weil sich die Menschen auf mehrere Karten verteilen.
        zero = np.int64(0)
        move_rules(s, player, zero, zero, zero, zero, plan, plan, f)
        if np.exp((f * MOVE_POINTS).sum()) > chances:
            return -1
    return best


# --- Wunsch, Drache, Bombe ---------------------------------------------------------------------------------------------

@njit(cache=True)
def wish_rules(s, player, rank, f):
    """Schreibt die Regeln für einen Wunsch nach f."""
    given = s[GIVEN + 3 * player:GIVEN + 3 * player + 3]
    f[:] = 0
    f[W_TO_RIGHT] = CARD_RANKS[given[0]] == rank
    f[W_TO_PARTNER] = CARD_RANKS[given[1]] == rank
    f[W_TO_LEFT] = CARD_RANKS[given[2]] == rank
    f[W_HAS] = s[HANDS + player] & RANK_MASKS[rank] != 0
    f[W_RANK] = (rank - 2) / 12
    f[W_ACE] = rank == 14
    f[W_NEEDED] = s[TYPE] == STREET and rank > s[RANK] // 2


@njit(cache=True)
def decide_wish(s, player):
    """Wunsch."""
    f, best, best_value = np.empty(len(WISH_POINTS)), 2, -np.inf
    for rank in range(2, 15):
        wish_rules(s, player, rank, f)
        value = (f * WISH_POINTS).sum()
        if value > best_value:
            best, best_value = rank, value
    return best


@njit(cache=True)
def dragon_rules(s, player, recipient, f):
    """Schreibt die Regeln für das Verschenken des Drachen-Stichs nach f."""
    count = count_cards(s[HANDS + recipient])
    f[:] = 0
    f[D_CARDS] = count / 14
    f[D_FEW] = count <= 2
    f[D_TICHU] = s[ANNOUNCED + recipient] > 0
    f[D_RIGHT] = recipient == (player + 1) % 4


@njit(cache=True)
def decide_dragon(s, player):
    """Gegner, der den Stich mit dem Drachen bekommt."""
    f, right, left = np.empty(len(DRAGON_POINTS)), (player + 1) % 4, (player + 3) % 4
    dragon_rules(s, player, right, f)
    value = (f * DRAGON_POINTS).sum()
    dragon_rules(s, player, left, f)
    return right if value >= (f * DRAGON_POINTS).sum() else left


@njit(cache=True)
def bomb_rules(s, player, cards, f):
    """Schreibt die Regeln für eine Bombe außer der Reihe nach f; keine zu werfen zählt 0."""
    owner, partner, rest = s[OWNER], (player + 2) % 4, s[HANDS + player] & ~cards
    is_partner = owner == partner
    turns = plan_hand(rest, find_strong(s, player))[0] if rest else np.int64(0)
    f[:] = 0
    f[O_BASE] = 1
    f[O_POINTS] = s[TRICK_POINTS] / 25
    f[O_PARTNER] = is_partner
    f[O_DRAGON] = s[CARDS] == DRAGON_CARD
    f[O_TICHU] = not is_partner and s[ANNOUNCED + owner] > 0
    f[O_FEW] = not is_partner and count_cards(s[HANDS + owner]) <= 3
    f[O_FINISH] = not rest
    f[O_CLOSE] = turns == 1
    f[O_OWN_TICHU] = s[ANNOUNCED + player] > 0
    f[O_TURNS] = turns
    f[O_TOP] = s[RANK] >= 28 and s[LENGTH] < 5
    f[O_PARTNER_TICHU] = s[ANNOUNCED + partner] > 0 and s[FINISHED] == 0


@njit(cache=True)
def decide_bomb(work, s, player):
    """
    Bombe außer der Reihe, die schwächste spielbare.

    :return: Karten, Länge, Rang; Karten 0 = keine.
    """
    nothing = (np.int64(0), np.int64(0), np.int64(0))
    if s[TYPE] == PASS or s[PHASE] not in (PLAY, TAKE, DRAGON) or is_round_decided(s) or not has_bomb(s[HANDS + player]):
        return nothing
    out, found = work[0], -1
    for i in range(build_combinations(work, s[HANDS + player])):
        if out[i, 1] != BOMB:
            break
        if is_playable(s, out[i, 0], BOMB, out[i, 2], out[i, 3]):
            found = i
    if found < 0:
        return nothing
    f = np.empty(len(BOMB_POINTS))
    bomb_rules(s, player, out[found, 0], f)
    return (out[found, 0], out[found, 2], out[found, 3]) if (f * BOMB_POINTS).sum() > 0 else nothing
