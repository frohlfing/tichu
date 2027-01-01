"""
Der Hellseher (oracle-…): Er sieht alle Karten, probiert jeden möglichen Zug mit den echten Karten aus und spielt dabei die Runde virtuell zu Ende. Auf seinem
Platz spielt dann der Schummler, auf den anderen das Netz, das dort wirklich sitzt. Ein Probespiel je Zug genügt, denn die Netze entscheiden
in derselben Situation immer gleich.

Er probiert Züge samt kleinem Tichu, Bomben außer der Reihe, den Wunsch und das Verschenken des Drachens. Großes Tichu und Schupfen
entscheidet der Schummler.
"""

import numpy as np
from numba import njit

from agents import heuristic_agent, net_agent
from lib import engine as e
from lib.features import FEATURES
from lib.montecarlo import find_moves
from lib.play import finish_round

FAIR, CHEATER = 0, 1
"""Nummern der Netze: das Netz auf den anderen Plätzen und der Schummler."""


@njit(cache=True)
def outcome(work, s, seats, nets, team):
    """Spielt eine Kopie der Runde zu Ende. Rückgabe: Punktdifferenz aus Sicht des Teams."""
    t = s.copy()
    finish_round(work, t, seats, nets, 0.0, np.zeros(4, np.bool_), np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), 0)
    return t[e.SCORE + team] - t[e.SCORE + 1 - team]


@njit(cache=True)
def deal(s, deck, seer, nets, x, best_x):
    """Austeilen, große Tichus und Schupfen; auf dem Platz seer entscheidet der Schummler."""
    xs, players = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64)
    e.start_round(s, deck)
    for p in range(4):
        e.decide_grand(s, p, net_agent.decide_grand(s, p, nets[CHEATER if p == seer else FAIR], 0.0, x, best_x))
    for p in range(4):
        cards, _ = net_agent.decide_schupf(s, p, nets[CHEATER if p == seer else FAIR], 0.0, x, xs, players, 0, False)
        e.give_cards(s, p, cards[0], cards[1], cards[2])


@njit(cache=True)
def throw_bomb(work, s, seer, nets, x, best_x):
    """Fragt die Spieler außer der Reihe nach einer Bombe wie finish_round(); True, wenn eine geworfen wurde."""
    for i in range(1, 5 if s[e.PHASE] == e.DRAGON else 4):
        p = (s[e.TURN] + i) % 4
        index, _ = net_agent.decide_bomb(work, s, p, nets[CHEATER if p == seer else FAIR], 0.0, x, best_x)
        if index >= 0:
            e.play_cards(s, p, work[0][index, 0], np.int64(e.BOMB), work[0][index, 2], work[0][index, 3])
            return True
    return False


@njit(cache=True)
def play_net(work, s, player, net, x, best_x):
    """Ein Zug, ein Wunsch, ein verschenkter Drache oder ein einkassierter Stich mit dem Netz wie in finish_round()."""
    phase = s[e.PHASE]
    if phase == e.PLAY:
        index, _ = net_agent.play(work, s, player, net, 0.0, x, best_x, True)
        if index < 0:
            zero = np.int64(0)
            e.play_cards(s, player, zero, zero, zero, zero)
        else:
            e.play_cards(s, player, work[0][index, 0], work[0][index, 1], work[0][index, 2], work[0][index, 3])
    elif phase == e.WISH:
        e.make_wish(s, net_agent.decide_wish(s, player, net, 0.0, x, best_x))
    elif phase == e.DRAGON and not e.is_round_decided(s):
        e.take_trick(s, net_agent.decide_dragon(s, player, net, 0.0, x, best_x))
    else:
        e.take_trick(s, heuristic_agent.decide_dragon(s, player) if phase == e.DRAGON else player)


@njit(cache=True)
def outcome_ahead(spaces, s, seer, seats, nets):
    """Wie outcome(), aber beim nächsten eigenen Zug mit Auswahl nimmt der Hellseher noch einmal den besten statt den des Schummlers."""
    t, x, best_x = s.copy(), np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    team, work = seer % 2, spaces[2]
    while t[e.PHASE] != e.OVER:
        if throw_bomb(work, t, seer, nets, x, best_x):
            continue
        if t[e.PHASE] == e.PLAY and t[e.TURN] == seer:
            moves, _ = find_moves(work, t, seer, nets[CHEATER], 100000)
            if len(moves) > 1:
                best = -1000
                for j in range(len(moves)):
                    u = t.copy()
                    if moves[j, 4]:
                        u[e.ANNOUNCED + seer] = 1
                    e.play_cards(u, seer, moves[j, 0], moves[j, 1], moves[j, 2], moves[j, 3])
                    best = max(best, outcome(spaces[1], u, seats, nets, team))
                return best
        play_net(work, t, t[e.TURN], nets[CHEATER if t[e.TURN] == seer else FAIR], x, best_x)
    return t[e.SCORE + team] - t[e.SCORE + 1 - team]


@njit(cache=True)
def search(spaces, s, seer, seats, nets, expected, ahead):
    """
    Probiert alles, was der Hellseher jetzt tun kann, und trägt die beste Möglichkeit ein, wenn sie mehr bringt als die Wahl des Schummlers.

    :param spaces: Drei Arbeitsspeicher.
    :param expected: Ergebnis der Runde, wenn er jetzt wie der Schummler entscheidet.
    :param ahead: Bei seinen Zügen auch den nächsten eigenen Zug durchprobieren.
    :return: Neues erwartetes Ergebnis und ob er etwas getan hat.
    """
    work, other = spaces[0], spaces[1]
    team, phase, turn, best, chosen = seer % 2, s[e.PHASE], s[e.TURN], expected, s
    acted = False
    if phase == e.PLAY and turn == seer:
        # Wirft vorher noch jemand eine Bombe, darf er auch abwarten; sonst plant er selbst, und nur der beste seiner Züge zählt
        waits = ahead and throw_bomb(work, s.copy(), seer, nets, np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8))
        moves, _ = find_moves(work, s, seer, nets[CHEATER], 100000)
        if ahead and not waits and len(moves) > 1:
            best = -1000
        if len(moves) > 1:
            for j in range(len(moves)):
                t = s.copy()
                if moves[j, 4]:
                    t[e.ANNOUNCED + seer] = 1
                e.play_cards(t, seer, moves[j, 0], moves[j, 1], moves[j, 2], moves[j, 3])
                points = outcome_ahead(spaces, t, seer, seats, nets) if ahead else outcome(other, t, seats, nets, team)
                if points > best:
                    best, chosen, acted = points, t, True
    elif phase == e.WISH and turn == seer:
        for rank in range(15):
            if rank != 1:
                t = s.copy()
                e.make_wish(t, rank)
                points = outcome_ahead(spaces, t, seer, seats, nets) if ahead else outcome(other, t, seats, nets, team)
                if points > best:
                    best, chosen, acted = points, t, True
    elif phase in (e.PLAY, e.TAKE, e.DRAGON) and not e.is_round_decided(s):
        if phase == e.DRAGON and turn == seer:
            for step in (1, 3):
                t = s.copy()
                e.take_trick(t, (seer + step) % 4)
                points = outcome_ahead(spaces, t, seer, seats, nets) if ahead else outcome(other, t, seats, nets, team)
                if points > best:
                    best, chosen, acted = points, t, True
        if s[e.TYPE] != e.PASS and e.has_bomb(s[e.HANDS + seer]):
            n, out = e.build_combinations(work, s[e.HANDS + seer]), work[0]
            for i in range(n):
                if out[i, 1] != e.BOMB:
                    break
                if e.is_playable(s, out[i, 0], out[i, 1], out[i, 2], out[i, 3]):
                    t = s.copy()
                    e.play_cards(t, seer, out[i, 0], out[i, 1], out[i, 2], out[i, 3])
                    points = outcome_ahead(spaces, t, seer, seats, nets) if ahead else outcome(other, t, seats, nets, team)
                    if points > best:
                        best, chosen, acted = points, t, True
    if acted:
        s[:] = chosen
    return best, acted


@njit(cache=True)
def play_oracle(spaces, s, deck, seer, nets, look):
    """
    Spielt eine Runde: Auf dem Platz seer sitzt der Hellseher, sonst das faire Netz. Der Stand der Partie in s bleibt, wie er ist.

    :param look: So viele eigene Züge im Voraus probiert er (0 bis 2), bei 0 spielt der Schummler.
    :return: Wie oft er anders entschied als der Schummler, und ob das Ergebnis schlechter war als erwartet oder bei einem Zug davon abwich (muss 0 sein).
    """
    x, best_x, seats = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8), np.zeros((4, 7), np.int64)
    seats[seer] = CHEATER
    deal(s, deck, seer, nets, x, best_x)
    work, team, changed = spaces[0], seer % 2, 0
    expected = promised = outcome(spaces[1], s, seats, nets, team)
    while s[e.PHASE] != e.OVER:
        if look:
            if look > 1:
                expected = outcome_ahead(spaces, s, seer, seats, nets)
            expected, acted = search(spaces, s, seer, seats, nets, expected, look > 1)
            promised = max(promised, expected)
            if acted:
                changed += 1
                continue
        if not throw_bomb(work, s, seer, nets, x, best_x):
            play_net(work, s, s[e.TURN], nets[CHEATER if s[e.TURN] == seer else FAIR], x, best_x)
    points = s[e.SCORE + team] - s[e.SCORE + 1 - team]
    return changed, points < promised or look < 2 and points != promised


@njit(cache=True, nogil=True)
def duel(deals, seed, nets, look):
    """
    Ein Hellseher mit drei fairen Netzen und zum Vergleich ein Schummler auf demselben Platz mit denselben Karten; jede Verteilung einmal in
    jedem Team.

    :param look: Siehe play_oracle().
    :return: Je Verteilung Punkte je Runde des Hellsehers und des Schummlers; [Ansagen, davon geschafft] klein und groß für beide; geänderte
             Entscheidungen und Runden mit unerwartetem Ergebnis.
    """
    np.random.seed(seed)
    spaces, s = (e.new_workspace(), e.new_workspace(), e.new_workspace()), np.zeros(e.SIZE, np.int64)
    result, tichus, counts = np.zeros((deals, 2)), np.zeros((2, 4), np.int64), np.zeros(2, np.int64)
    for i in range(deals):
        deck = np.random.permutation(56)
        for seer in range(2):
            for who in range(2):
                changed, wrong = play_oracle(spaces, s, deck, seer, nets, 0 if who else look)
                counts[0] += changed
                counts[1] += wrong
                result[i, who] += (s[e.SCORE + seer] - s[e.SCORE + 1 - seer]) / 2
                level = s[e.ANNOUNCED + seer]
                if level:
                    tichus[who, 2 * level - 2] += 1
                    tichus[who, 2 * level - 1] += s[e.ORDER] == seer
    return result, tichus, counts
