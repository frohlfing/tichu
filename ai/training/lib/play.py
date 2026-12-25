"""
Spielt Runden: Agenten gegeneinander, mit Aufzeichnung der Lagen zum Lernen. Wie die Agenten entscheiden, steht in agents/.
"""

import numpy as np
from numba import njit

from agents import heuristic_agent, net_agent, random_agent, statistic_agent
from lib import engine as e
from lib.features import FEATURES

HEURISTIC, RANDOM, STATISTIC_V1, STATISTIC_V2 = -1, -2, -3, -4
"""Agenten eines Platzes; ab 0 ist es die Nummer eines Netzes (net_agent)."""


@njit(cache=True)
def play_round(work, s, deck, seats, nets, whole, epsilon, record, xs, players, start):
    """
    Spielt eine Runde.

    :param seats: Agent je Platz: HEURISTIC, RANDOM, STATISTIC_V1, STATISTIC_V2 oder Nummer des Netzes.
    :param whole: Je Platz, ob das Netz alles entscheidet; sonst wählt es nur den Zug, der heuristik-agent den Rest.
    :param record: Je Platz, ob seine Entscheidungen aufgezeichnet werden.
    :param xs: Merkmale der aufgezeichneten Lagen, ab Zeile start; players nimmt die Spieler auf.
    :return: Nächste freie Zeile.
    """
    x, best_x = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    e.start_round(s, deck)
    for p in range(4):
        if whole[p]:
            announce = net_agent.decide_grand(s, p, nets[seats[p]], epsilon, x, best_x)
            if record[p]:
                xs[start], players[start] = best_x, p
                start += 1
        else:
            announce = seats[p] != RANDOM and heuristic_agent.decide_grand(work, s, p)
        e.decide_grand(s, p, announce)
    for p in range(4):
        if whole[p]:
            cards, start = net_agent.decide_schupf(s, p, nets[seats[p]], epsilon, x, xs, players, start, record[p])
            right, partner, left = cards[0], cards[1], cards[2]
        elif seats[p] == RANDOM:
            right, partner, left = random_agent.decide_schupf(s, p)
        else:
            right, partner, left = heuristic_agent.decide_schupf(work, s, p)
        e.give_cards(s, p, right, partner, left)
    while s[e.PHASE] != e.OVER:
        turn, phase = s[e.TURN], s[e.PHASE]
        # Bomben außer der Reihe; beim Verschenken des Drachens darf auch der Spieler selbst noch
        thrown = False
        for i in range(1, 5 if phase == e.DRAGON else 4):
            p = (turn + i) % 4
            if seats[p] == RANDOM:
                continue
            if whole[p]:
                index, options = net_agent.decide_bomb(work, s, p, nets[seats[p]], epsilon, x, best_x)
                if record[p] and options > 1:
                    xs[start], players[start] = best_x, p
                    start += 1
                cards, length, rank = work[0][index, 0], work[0][index, 2], work[0][index, 3]
                thrown = index >= 0
            else:
                cards, length, rank = heuristic_agent.decide_bomb(work, s, p)
                thrown = cards != 0
            if thrown:
                e.play_cards(s, p, cards, np.int64(e.BOMB), length, rank)
                break
        if thrown:
            continue
        seat = seats[turn]
        if phase == e.PLAY:
            if not whole[turn] and seat != RANDOM and heuristic_agent.decide_tichu(work, s, turn):
                s[e.ANNOUNCED + turn] = 1
            if seat == HEURISTIC:
                index = heuristic_agent.play(work, s, turn)
            elif seat == STATISTIC_V1 or seat == STATISTIC_V2:
                index = statistic_agent.play(work, s, turn, 1 if seat == STATISTIC_V1 else 2)
            elif seat == RANDOM:
                index = random_agent.play(work, s, turn)
            else:
                index, options = net_agent.play(work, s, turn, nets[seat], epsilon, x, best_x, whole[turn])
                if record[turn] and options > 1:
                    xs[start], players[start] = best_x, turn
                    start += 1
            if index < 0:
                zero = np.int64(0)
                e.play_cards(s, turn, zero, zero, zero, zero)
            else:
                cards, kind, length, rank = work[0][index]
                e.play_cards(s, turn, cards, kind, length, rank)
        elif phase == e.WISH:
            if whole[turn]:
                rank = net_agent.decide_wish(s, turn, nets[seat], epsilon, x, best_x)
                if record[turn]:
                    xs[start], players[start] = best_x, turn
                    start += 1
            else:
                rank = random_agent.decide_wish() if seat == RANDOM else heuristic_agent.decide_wish(s, turn)
            e.make_wish(s, rank)
        elif phase == e.DRAGON:
            if whole[turn] and not e.is_round_decided(s):
                recipient = net_agent.decide_dragon(s, turn, nets[seat], epsilon, x, best_x)
                if record[turn]:
                    xs[start], players[start] = best_x, turn
                    start += 1
            elif seat == RANDOM:
                recipient = random_agent.decide_dragon(turn)
            else:
                recipient = heuristic_agent.decide_dragon(s, turn)
            e.take_trick(s, recipient)
        else:
            e.take_trick(s, turn)
    return start


@njit(cache=True, nogil=True)
def play_many(rounds, seed, nets, whole, share_old, share_h1, epsilon):
    """
    Selbstspiel: Netz 0 lernt. Je Runde spielt sein Team gegen sich selbst, gegen Netz 1 (älterer Stand) oder gegen den
    heuristik-agent (H1).

    :param whole: Ob die Netze alles entscheiden oder nur den Zug.
    :return: Merkmale, Ergebnis je Lage aus Sicht des Spielers / 100.
    """
    np.random.seed(seed)
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    limit = rounds * 80 + 1000
    xs, ys = np.empty((limit, FEATURES), np.uint8), np.empty(limit, np.float32)
    players = np.empty(limit, np.int64)
    n = 0
    for _ in range(rounds):
        if n + 1000 > limit:
            break
        kind, side = np.random.random(), np.random.randint(0, 2)
        other = 1 if kind < share_old else HEURISTIC if kind < share_old + share_h1 else 0
        seats = np.array([0 if p % 2 == side else other for p in range(4)])
        first = n
        n = play_round(work, s, np.random.permutation(56), seats, nets, (seats >= 0) & whole, epsilon, seats == 0, xs,
                       players, n)
        result = (s[e.SCORE] - s[e.SCORE + 1]) / 100
        for i in range(first, n):
            ys[i] = result if players[i] % 2 == 0 else -result
    return xs[:n].copy(), ys[:n].copy()


@njit(cache=True, nogil=True)
def duel(deals, seed, nets, a, b, whole):
    """
    Misst Agent a gegen b: jede Kartenverteilung zweimal mit vertauschten Teams.

    :param whole: Je Netz, ob es alles entscheidet oder nur den Zug.
    :return: Punkte je Runde aus Sicht von a, je Verteilung; dazu für a und b [Ansagen, davon geschafft] klein und groß.
    """
    np.random.seed(seed)
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    xs, players = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64)
    nobody, result, tichus = np.zeros(4, np.bool_), np.zeros(deals), np.zeros((2, 4), np.int64)
    for i in range(deals):
        deck = np.random.permutation(56)
        for side in range(2):
            seats = np.array([a if p % 2 == side else b for p in range(4)])
            all_by_net = np.array([seats[p] >= 0 and whole[max(0, seats[p])] for p in range(4)])
            play_round(work, s, deck, seats, nets, all_by_net, 0.0, nobody, xs, players, 0)
            result[i] += (s[e.SCORE + side] - s[e.SCORE + 1 - side]) / 2
            for p in range(4):
                level = s[e.ANNOUNCED + p]
                if level:
                    team = 0 if p % 2 == side else 1
                    tichus[team, 2 * level - 2] += 1
                    tichus[team, 2 * level - 1] += s[e.ORDER] == p
    return result, tichus
