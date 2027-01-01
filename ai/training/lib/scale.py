"""
Spielt Partien für die Skala von Zufall bis Hellseher (scale.py): Ein Platz wird geprüft, auf den drei anderen sitzt immer dasselbe Netz.
"""

import numpy as np
from numba import njit

from lib import engine as e
from lib.features import FEATURES
from lib.montecarlo import think
from lib.oracle import deal, play_net, play_oracle, throw_bomb
from lib.play import add_score, is_game_over, play_round

AGENT, TRIALS, CHEATER, ORACLE = range(4)
"""Arten von Spielern auf dem geprüften Platz: Netz oder Regeln, Probespieler, Schummler, Hellseher."""


@njit(cache=True)
def play_alone(spaces, s, deck, seat, nets, top, budget, limit):
    """
    Spielt eine Runde mit einem einzigen Probespieler. Der Stand der Partie in s bleibt, wie er ist.

    :param nets: Netz auf den anderen Plätzen und Netz des Probespielers. In seinen Probespielen sitzt seins überall, denn er weiß nicht, wer mitspielt.
    :param top: Siehe think(), ebenso budget und limit.
    """
    x, best_x = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    deal(s, deck, seat, nets, x, best_x)
    while s[e.PHASE] != e.OVER:
        if throw_bomb(spaces[0], s, seat, nets, x, best_x):
            continue
        turn = s[e.TURN]
        if s[e.PHASE] == e.PLAY and turn == seat:
            cards, kind, length, rank, announce = think(spaces[0], spaces[1], s, seat, (nets[1], nets[1]), top, budget, limit)
            if announce:
                s[e.ANNOUNCED + seat] = 1
            e.play_cards(s, seat, cards, kind, length, rank)
        else:
            play_net(spaces[0], s, turn, nets[1 if turn == seat else 0], x, best_x)


@njit(cache=True, nogil=True)
def play_games(first, pairs, nets, kind, row, other, top, budget, limit):
    """
    Spielt ganze Partien bis 1000 Punkte, je zwei mit denselben Karten, der geprüfte Spieler einmal in jedem Team.

    :param first: Nummer des ersten Paars. Die Karten hängen nur von der Nummer ab, alle geprüften Spieler bekommen also dieselben.
    :param nets: Netz auf den anderen Plätzen und Netz des geprüften Spielers.
    :param kind: AGENT, TRIALS, CHEATER oder ORACLE.
    :param row: Bei AGENT: Wer für ihn was entscheidet (full_agent(), sein Netz ist Nummer 1); other = dasselbe für die anderen Plätze.
    :return: Je Paar gewonnene Partien (0 bis 2), Summe der Punktdifferenzen aus Sicht seines Teams und Zahl der Runden.
    """
    spaces, s = (e.new_workspace(), e.new_workspace(), e.new_workspace()), np.zeros(e.SIZE, np.int64)
    xs, players, nobody = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), np.zeros(4, np.bool_)
    result, decks = np.zeros((pairs, 3), np.int64), np.empty((100, 56), np.int64)
    for i in range(pairs):
        np.random.seed(first + i)
        for k in range(len(decks)):
            decks[k] = np.random.permutation(56)
        for seat in range(2):
            s[:] = 0
            seats, number = np.empty((4, 7), np.int64), 0
            for p in range(4):
                seats[p] = row if p == seat else other
            while not is_game_over(s):
                deck = decks[number % len(decks)]
                if kind == AGENT:
                    play_round(spaces[0], s, deck, seats, nets, 0.0, nobody, xs, players, 0)
                elif kind == TRIALS:
                    play_alone(spaces, s, deck, seat, nets, top, budget, limit)
                else:
                    play_oracle(spaces, s, deck, seat, nets, 1 if kind == ORACLE else 0)
                add_score(s)
                result[i, 1] += s[e.SCORE + seat] - s[e.SCORE + 1 - seat]
                number += 1
            result[i, 0] += s[e.TOTAL + seat] > s[e.TOTAL + 1 - seat]
            result[i, 2] += number
    return result
