"""
Spielt Runden: Agenten gegeneinander, mit Aufzeichnung der Spielsituationen zum Lernen. Wie die Agenten entscheiden, steht in agents/.

Welcher Agent was entscheidet, steht je Platz und Art der Entscheidung in einer Tabelle (seats). So lässt sich auch eine
einzelne Entscheidung einem anderen Agenten geben (decisions.py).
"""

import numpy as np
from numba import njit

from agents import heuristic_agent, heuristic_v2_agent, net_agent, random_agent, statistic_agent
from lib import engine as e
from lib.features import FEATURES

HEURISTIC, RANDOM, STATISTIC_V1, STATISTIC_V2, HEURISTIC_V2 = -1, -2, -3, -4, -5
"""Agenten; ab 0 ist es die Nummer eines Netzes (net_agent)."""

GRAND, SCHUPF, TICHU, MOVE, WISH, DRAGON, BOMB = range(7)
"""Arten von Entscheidungen; BOMB = Bombe außer der Reihe."""


def full_agent(number: int, whole: bool = True, bombs: str = "net") -> np.ndarray:
    """
    Wer für einen Agenten was entscheidet.

    :param number: Agent.
    :param whole: Ob ein Netz alles entscheidet; sonst wählt es nur den Zug, der heuristik-v1 den Rest.
    :param bombs: "rule": Über Bomben außer der Reihe entscheidet trotzdem der heuristik-v1.
    :return: Agent je Art der Entscheidung.
    """
    row = np.full(7, number)
    if number in (STATISTIC_V1, STATISTIC_V2) or not whole:
        row[:] = HEURISTIC
        row[MOVE] = number
    if bombs == "rule":
        row[BOMB] = HEURISTIC
    return row


@njit(cache=True)
def play_round(work, s, deck, seats, nets, epsilon, record, xs, players, start):
    """
    Spielt eine Runde. Der Stand der Partie in s bleibt, wie er ist.

    :param seats: Agent je Platz und Art der Entscheidung [4, 7]: HEURISTIC, HEURISTIC_V2, RANDOM, STATISTIC_V1,
                  STATISTIC_V2 oder Nummer des Netzes.
    :param record: Je Platz, ob die Entscheidungen seines Netzes aufgezeichnet werden.
    :param xs: Merkmale der aufgezeichneten Spielsituationen, ab Zeile start; players nimmt die Spieler auf.
    :return: Nächste freie Zeile.
    """
    x, best_x = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    e.start_round(s, deck)
    for p in range(4):
        agent = seats[p, GRAND]
        if agent >= 0:
            announce = net_agent.decide_grand(s, p, nets[agent], epsilon, x, best_x)
            if record[p]:
                xs[start], players[start] = best_x, p
                start += 1
        elif agent == HEURISTIC_V2:
            announce = heuristic_v2_agent.decide_grand(s, p)
        else:
            announce = random_agent.decide_grand() if agent == RANDOM else heuristic_agent.decide_grand(work, s, p)
        e.decide_grand(s, p, announce)
    for p in range(4):
        agent = seats[p, SCHUPF]
        if agent >= 0:
            cards, start = net_agent.decide_schupf(s, p, nets[agent], epsilon, x, xs, players, start, record[p])
            right, partner, left = cards[0], cards[1], cards[2]
        elif agent == RANDOM:
            right, partner, left = random_agent.decide_schupf(s, p)
        elif agent == HEURISTIC_V2:
            right, partner, left = heuristic_v2_agent.decide_schupf(s, p)
        else:
            right, partner, left = heuristic_agent.decide_schupf(work, s, p)
        e.give_cards(s, p, right, partner, left)
    return finish_round(work, s, seats, nets, epsilon, record, xs, players, start)


@njit(cache=True)
def finish_round(work, s, seats, nets, epsilon, record, xs, players, start):
    """Spielt eine Runde nach dem Schupfen zu Ende, auch mittendrin. Parameter wie bei play_round()."""
    x, best_x = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    while s[e.PHASE] != e.OVER:
        turn, phase = s[e.TURN], s[e.PHASE]
        # Bomben außer der Reihe; beim Verschenken des Drachens darf auch der Spieler selbst noch
        thrown = False
        for i in range(1, 5 if phase == e.DRAGON else 4):
            p = (turn + i) % 4
            agent = seats[p, BOMB]
            if agent == RANDOM:
                continue
            if agent >= 0:
                index, options = net_agent.decide_bomb(work, s, p, nets[agent], epsilon, x, best_x)
                if record[p] and options > 1:
                    xs[start], players[start] = best_x, p
                    start += 1
                cards, length, rank = work[0][index, 0], work[0][index, 2], work[0][index, 3]
                thrown = index >= 0
            elif agent == HEURISTIC_V2:
                cards, length, rank = heuristic_v2_agent.decide_bomb(work, s, p)
                thrown = cards != 0
            else:
                cards, length, rank = heuristic_agent.decide_bomb(work, s, p)
                thrown = cards != 0
            if thrown:
                e.play_cards(s, p, cards, np.int64(e.BOMB), length, rank)
                break
        if thrown:
            continue
        if phase == e.PLAY:
            agent, announcer = seats[turn, MOVE], seats[turn, TICHU]
            if announcer >= 0:
                # Entscheidet dasselbe Netz über den Zug, sagt es dabei gleich mit an.
                announce = announcer != agent and net_agent.decide_tichu(work, s, turn, nets[announcer], x, best_x)
            elif announcer == RANDOM:
                announce = random_agent.decide_tichu(s, turn)
            elif announcer == HEURISTIC_V2:
                announce = heuristic_v2_agent.decide_tichu(s, turn)
            else:
                announce = heuristic_agent.decide_tichu(work, s, turn)
            if announce:
                s[e.ANNOUNCED + turn] = 1
            if agent == HEURISTIC:
                index = heuristic_agent.play(work, s, turn)
            elif agent == HEURISTIC_V2:
                index = heuristic_v2_agent.play(work, s, turn)
            elif agent == STATISTIC_V1 or agent == STATISTIC_V2:
                index = statistic_agent.play(work, s, turn, 1 if agent == STATISTIC_V1 else 2)
            elif agent == RANDOM:
                index = random_agent.play(work, s, turn)
            else:
                index, options = net_agent.play(work, s, turn, nets[agent], epsilon, x, best_x, announcer == agent)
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
            agent = seats[turn, WISH]
            if agent >= 0:
                rank = net_agent.decide_wish(s, turn, nets[agent], epsilon, x, best_x)
                if record[turn]:
                    xs[start], players[start] = best_x, turn
                    start += 1
            elif agent == HEURISTIC_V2:
                rank = heuristic_v2_agent.decide_wish(s, turn)
            else:
                rank = random_agent.decide_wish() if agent == RANDOM else heuristic_agent.decide_wish(s, turn)
            e.make_wish(s, rank)
        elif phase == e.DRAGON:
            agent = seats[turn, DRAGON]
            if agent >= 0 and not e.is_round_decided(s):
                recipient = net_agent.decide_dragon(s, turn, nets[agent], epsilon, x, best_x)
                if record[turn]:
                    xs[start], players[start] = best_x, turn
                    start += 1
            elif agent == RANDOM:
                recipient = random_agent.decide_dragon(turn)
            elif agent == HEURISTIC_V2:
                recipient = heuristic_v2_agent.decide_dragon(s, turn)
            else:
                recipient = heuristic_agent.decide_dragon(s, turn)
            e.take_trick(s, recipient)
        else:
            e.take_trick(s, turn)
    return start


@njit(cache=True)
def make_seats(side, a, b, partner):
    """Sitzordnung: Agent a spielt für Team side, b für das andere. Partner von a ist partner, in einem Team aus zweien also a."""
    seats = np.empty((4, 7), np.int64)
    for p in range(4):
        seats[p] = a if p == side else partner if p % 2 == side else b
    return seats


@njit(cache=True)
def is_game_over(s):
    """Ob die Partie entschieden ist."""
    return max(s[e.TOTAL], s[e.TOTAL + 1]) >= 1000 and s[e.TOTAL] != s[e.TOTAL + 1]


@njit(cache=True)
def add_score(s):
    """Zählt das Ergebnis der Runde zum Stand der Partie."""
    s[e.TOTAL] += s[e.SCORE]
    s[e.TOTAL + 1] += s[e.SCORE + 1]


@njit(cache=True)
def win_chance(chances, own, other):
    """
    Chance, die Partie bei diesem Stand zu gewinnen, wenn beide Teams gleich gut spielen.

    :param chances: Tabelle aus win_chances.py [(eigene Punkte + 1000) / 5, (Punkte der Gegner + 1000) / 5].
    """
    if max(own, other) >= 1000:
        return 0.5 if own == other else 1.0 if own > other else 0.0
    return chances[max(0, (own + 1000) // 5), max(0, (other + 1000) // 5)]


@njit(cache=True, nogil=True)
def play_many(rounds, seed, nets, row, human, share_old, share_h1, share_human, epsilon, chances, stretch, trace, alone=False):
    """
    Selbstspiel: Netz 0 lernt. Sein Team spielt gegen sich selbst, gegen Netz 1 (älterer Stand), gegen den heuristik-v1
    oder gegen den Menschenkenner (Netz 2), der dabei in der Hälfte der Partien auch sein Partner ist.

    :param row: Was das Netz entscheidet (full_agent()).
    :param human: Dasselbe für den Menschenkenner.
    :param share_old: Anteil der Partien gegen Netz 1, ebenso share_h1 und share_human.
    :param alone: Netz 0 spielt immer allein, auf den anderen Plätzen Netz 1; human sagt dann, was es entscheidet, die Anteile gelten nicht.
    :param chances: Tabelle für win_chance(). Dann spielt es ganze Partien und lernt auf gewonnene Partien; ist sie leer,
                    spielt es einzelne Runden und lernt auf Punkte.
    :param stretch: Je Stand, durch wie viel die Änderung der Gewinnchance geteilt wird (win_chances.py).
    :param trace: Wie viel vom Rundenergebnis je Entscheidung zurückgereicht wird. 1 = Lernziel ist nur das Ergebnis; sonst
                  kommt der Rest aus der Bewertung, die das Netz bei den späteren Entscheidungen desselben Spielers abgibt.
    :return: Merkmale, Ergebnis je Spielsituation aus Sicht des Spielers (Punkte / 100 oder gestreckte Änderung der Gewinnchance),
             Lernziel je Spielsituation, Nummer der Runde und des Spielers darin (4 x Runde + Spieler).
    """
    np.random.seed(seed)
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    limit = rounds * 80 + 1000
    xs, ys = np.empty((limit, FEATURES), np.uint8), np.empty(limit, np.float32)
    goals, later = np.empty(limit, np.float32), np.empty(4)
    players, groups = np.empty(limit, np.int64), np.empty(limit, np.int64)
    h1, old = np.full(7, HEURISTIC), row.copy()
    old[row >= 0] = 1
    whole_games, new_game = len(chances) > 0, True
    n = side = 0
    seats, record = make_seats(0, row, row, row), np.ones(4, np.bool_)
    for number in range(rounds):
        if n + 1000 > limit:
            break
        if new_game:
            kind, side = np.random.random(), np.random.randint(0, 2)
            other = share_old + share_h1 + share_human
            seats = make_seats(side, row, old if kind < share_old else h1 if kind < share_old + share_h1 else human if kind < other else row, row)
            for p in range(4):
                record[p] = p % 2 == side or kind >= other
            if alone:
                kind = 1.0
                seats = make_seats(side, row, human, human)
                for p in range(4):
                    record[p] = p == side
            if share_old + share_h1 <= kind < other and np.random.random() < 0.5:
                partner = side + 2 * np.random.randint(0, 2)
                seats[partner], record[partner] = human, False
            s[e.TOTAL] = s[e.TOTAL + 1] = 0
            if whole_games and np.random.random() < 0.5:
                # Die Hälfte beginnt mittendrin, damit alle Stände oft genug vorkommen; die Summe ist immer glatt.
                s[e.TOTAL] = 5 * np.random.randint(-40, 200)
                s[e.TOTAL + 1] = 100 * np.random.randint(-2, 10) + -s[e.TOTAL] % 100
        first, before = n, (s[e.TOTAL], s[e.TOTAL + 1])
        n = play_round(work, s, np.random.permutation(56), seats, nets, epsilon, record, xs, players, n)
        if whole_games:
            add_score(s)
            new_game = is_game_over(s)
            results = [(win_chance(chances, s[e.TOTAL + t], s[e.TOTAL + 1 - t])
                        - win_chance(chances, before[t], before[1 - t]))
                       / win_chance(stretch, before[t], before[1 - t]) for t in range(2)]
        else:
            result = (s[e.SCORE] - s[e.SCORE + 1]) / 100
            results = [result, -result]
        for p in range(4):
            later[p] = results[p % 2]
        # Von hinten nach vorn: Das Lernziel mischt das Ergebnis mit den späteren Bewertungen.
        for i in range(n - 1, first - 1, -1):
            p = players[i]
            ys[i], goals[i], groups[i] = results[p % 2], later[p], 4 * number + p
            if trace < 1:
                later[p] = trace * later[p] + (1 - trace) * net_agent.net_value(nets[0], xs[i])
    return xs[:n].copy(), ys[:n].copy(), goals[:n].copy(), groups[:n].copy()


@njit(cache=True, nogil=True)
def duel(deals, seed, nets, a, b, partner):
    """
    Misst Agent a gegen b: jede Kartenverteilung zweimal mit vertauschten Teams, jede Runde für sich.

    :param a: Agent je Art der Entscheidung (full_agent()), ebenso b.
    :param partner: Dasselbe für den Partner von a.
    :return: Punkte je Runde aus Sicht von a, je Verteilung; dazu für a und b [Ansagen, davon geschafft] klein und groß.
    """
    np.random.seed(seed)
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    xs, players = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64)
    nobody, result, tichus = np.zeros(4, np.bool_), np.zeros(deals), np.zeros((2, 4), np.int64)
    for i in range(deals):
        deck = np.random.permutation(56)
        for side in range(2):
            play_round(work, s, deck, make_seats(side, a, b, partner), nets, 0.0, nobody, xs, players, 0)
            result[i] += (s[e.SCORE + side] - s[e.SCORE + 1 - side]) / 2
            for p in range(4):
                level = s[e.ANNOUNCED + p]
                if level:
                    team = 0 if p % 2 == side else 1
                    tichus[team, 2 * level - 2] += 1
                    tichus[team, 2 * level - 1] += s[e.ORDER] == p
    return result, tichus


@njit(cache=True, nogil=True)
def win_games(games, seed, nets, a, b, partner):
    """
    Spielt ganze Partien bis 1000 Punkte: je zwei mit denselben Karten und vertauschten Teams.

    :return: Je Paar der Anteil der Partien, die a gewinnt (0, 0,5 oder 1).
    """
    np.random.seed(seed)
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    xs, players, nobody = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), np.zeros(4, np.bool_)
    won = np.zeros(games // 2)
    for i in range(len(won)):
        decks = np.empty((60, 56), np.int64)
        for k in range(len(decks)):
            decks[k] = np.random.permutation(56)
        for side in range(2):
            s[:] = 0
            seats, number = make_seats(side, a, b, partner), 0
            while not is_game_over(s):
                deck = decks[number] if number < len(decks) else np.random.permutation(56)
                play_round(work, s, deck, seats, nets, 0.0, nobody, xs, players, 0)
                add_score(s)
                number += 1
            won[i] += (s[e.TOTAL + side] > s[e.TOTAL + 1 - side]) / 2
    return won
