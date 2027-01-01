"""
Sucht im Selbstspiel Entscheidungen, bei denen gute Menschen sich einig wären, das Netz aber anders wählt. Was Menschen
täten, schätzt ein Netz, das nur ihre Wahl gelernt hat (pretrain.py --choice). train.py lernt aus diesen Entscheidungen.
"""

import numpy as np
from numba import njit

from agents.net_agent import (SCHUPF_ORDER, decide_bomb, decide_dragon, decide_grand, decide_schupf, decide_wish, play, remember, value_with,
                              write_choice, write_no_bomb, write_row, write_schupf)
from lib import engine as e
from lib.features import AT_DRAGON, AT_GRAND, AT_WISH, FEATURES
from lib.human import MOST, SHARPNESS, _keep

AGREED = 0.9
"""So viele Menschen müssen vermutlich dasselbe wählen, damit eine Abweichung zählt (Anteil der beliebtesten Wahl)."""


@njit(cache=True)
def _judge(values, count):
    """
    Was Menschen vermutlich wählen. Gleichwertige Möglichkeiten zählen zusammen, wie bei unity() in lib/human.py.

    :param values: Bewertungen aller Möglichkeiten durch das Netz, das die Menschen schätzt.
    :return: Nummer der Möglichkeit und ihre Wahrscheinlichkeit.
    """
    best = np.argmax(values[:count])
    total = same = 0.0
    for i in range(count):
        chance = np.exp(SHARPNESS * (values[i] - values[best]))
        total += chance
        if values[best] - values[i] < 1e-5:
            same += chance
    # Auch eine schlechter bewertete Möglichkeit kann zusammengezählt vorn liegen, dann ist aber keine bei 90 %.
    return best, same / total


@njit(cache=True)
def _write_option(x, s, player, out, kind, option):
    """Merkmale einer Möglichkeit: Zug = Nummer in work[0] oder -1, Wunsch = Rang, Drache = 0 rechts, 1 links."""
    if kind == e.PLAY:
        write_row(x, s, player, out, option)
    elif kind == e.WISH:
        s[e.WISHED] = option
        write_choice(x, s, player, AT_WISH)
        s[e.WISHED] = 0
    else:
        write_choice(x, s, player, AT_DRAGON + option)


@njit(cache=True)
def _write_schupf(xs, sizes, row, found, s, player, given):
    """Schreibt die drei Entscheidungen beim Schupfen mit allen Karten, die gewählte zuerst; gibt die nächste freie Zeile zurück."""
    hand = s[e.HANDS + player]
    for number, step in enumerate(SCHUPF_ORDER):
        options = chosen = 0
        for card in range(56):
            if s[e.HANDS + player] & e.bit(card):
                write_schupf(xs[row + options], s, player, step, card)
                if card == given[step]:
                    chosen = options
                options += 1
        s[e.HANDS + player] &= ~e.bit(given[step])
        s[e.GIVEN + 3 * player + step] = given[step]
        sizes[found + number] = _keep(xs, row, options, chosen)
        row += sizes[found + number]
    s[e.HANDS + player] = hand
    s[e.GIVEN + 3 * player:e.GIVEN + 3 * player + 3] = -1
    return row


@njit(cache=True, nogil=True)
def find_deviations(rounds, seed, net, judge, other, alone, share=0.0):
    """
    Spielt Runden und prüft jeden Zug, Wunsch und verschenkten Drachen des Netzes.

    :param judge: Netz, das die Wahl der Menschen schätzt.
    :param other: Wer auf den anderen Plätzen spielt, wenn alone gilt. Sonst spielt das Netz auf allen.
    :param share: Statt der Abweichungen dieser Anteil aller Entscheidungen, zufällig gewählt; judge zählt dann nicht, die Wahl des Netzes steht zuerst.
                  Bei 1 kommen auch großes und kleines Tichu, Schupfen und Bomben außer der Reihe dazu, sonst nur Züge, Wünsche und Drachen.
    :return: Merkmale, Möglichkeiten je Abweichung (die der Menschen zuerst, dann die des Netzes, dann zufällige andere),
             Gewicht je Abweichung (90 % einig = 0,8, 100 % = 1), Zahl der Entscheidungen mit Einigkeit.
    """
    np.random.seed(seed)
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    x, best_x = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    rows, players = np.empty((12, FEATURES), np.uint8), np.empty(12, np.int64)
    limit = rounds * max(4, int(70 * share)) + 100
    xs, sizes, weights = np.empty((limit * MOST + 20, FEATURES), np.uint8), np.empty(limit, np.int64), np.ones(limit, np.float32)
    everything = share == 1 and not alone
    options, values = np.empty(e.MAX_COMBINATIONS + 1, np.int64), np.empty(e.MAX_COMBINATIONS + 1, np.float32)
    given = np.empty((4, 3), np.int64)
    row = found = agreed = 0
    for number in range(rounds):
        side = number % 4
        s[e.TOTAL] = 5 * np.random.randint(-40, 200)
        s[e.TOTAL + 1] = 100 * np.random.randint(-2, 10) + -s[e.TOTAL] % 100
        e.start_round(s, np.random.permutation(56))
        for p in range(4):
            yes = decide_grand(s, p, other if alone and p != side else net, 0.0, x, best_x)
            if everything and not s[e.ANNOUNCED + (p + 2) % 4] and found < limit:
                for k in range(2):
                    s[e.ANNOUNCED + p] = 2 * k
                    write_choice(xs[row + (k != yes)], s, p, AT_GRAND)
                s[e.ANNOUNCED + p] = 0
                sizes[found] = 2
                row, found = row + 2, found + 1
            e.decide_grand(s, p, yes)
        for p in range(4):
            given[p] = decide_schupf(s, p, other if alone and p != side else net, 0.0, x, rows, players, 0, False)[0]
            if everything and found + 3 <= limit:
                row, found = _write_schupf(xs, sizes, row, found, s, p, given[p]), found + 3
        for p in range(4):
            e.give_cards(s, p, given[p, 0], given[p, 1], given[p, 2])
        while s[e.PHASE] != e.OVER:
            turn, phase = s[e.TURN], s[e.PHASE]
            thrown = False
            for i in range(1, 5 if phase == e.DRAGON else 4):
                p = (turn + i) % 4
                index, bombs = decide_bomb(work, s, p, other if alone and p != side else net, 0.0, x, best_x)
                if everything and bombs > 1 and found < limit:
                    kept = 1
                    if index >= 0:
                        write_row(xs[row], s, p, work[0], index)
                        write_no_bomb(xs[row + 1], s, p)
                        kept = 2
                    else:
                        write_no_bomb(xs[row], s, p)
                    for k in range(e.build_combinations(work, s[e.HANDS + p])):
                        if work[0][k, 1] != e.BOMB or kept == MOST:
                            break
                        if k != index and e.is_playable(s, work[0][k, 0], work[0][k, 1], work[0][k, 2], work[0][k, 3]):
                            write_row(xs[row + kept], s, p, work[0], k)
                            kept += 1
                    sizes[found] = kept
                    row, found = row + kept, found + 1
                if index >= 0:
                    e.play_cards(s, p, work[0][index, 0], work[0][index, 1], work[0][index, 2], work[0][index, 3])
                    thrown = True
                    break
            if thrown:
                continue
            choice, count = 0, 0
            player = other if alone and turn != side else net
            if phase == e.PLAY:
                may_announce = (s[e.FINISHED] == 0 and not s[e.ANNOUNCED + turn] and not s[e.ANNOUNCED + (turn + 2) % 4]
                                and e.count_cards(s[e.HANDS + turn]) == 14)
                choice, playable = play(work, s, turn, player, 0.0, x, best_x, True)
                if everything and may_announce and choice >= 0 and playable > 1 and found < limit:
                    # Derselbe Zug mit und ohne kleines Tichu
                    announced = s[e.ANNOUNCED + turn]
                    write_row(xs[row], s, turn, work[0], choice)
                    s[e.ANNOUNCED + turn] = 1 - announced
                    write_row(xs[row + 1], s, turn, work[0], choice)
                    s[e.ANNOUNCED + turn] = announced
                    sizes[found] = 2
                    row, found = row + 2, found + 1
                if playable > 1:
                    n = e.build_combinations(work, s[e.HANDS + turn])
                    _, can_pass = e.mark_playable(work, n, s)
                    for i in range(-1 if can_pass else 0, n):
                        if i < 0 or work[5][i]:
                            options[count] = i
                            count += 1
            elif phase == e.WISH:
                choice, count = decide_wish(s, turn, player, 0.0, x, best_x), 13
                options[:13] = np.arange(2, 15)
            elif phase == e.DRAGON and not e.is_round_decided(s):
                choice, count = (decide_dragon(s, turn, player, 0.0, x, best_x) - turn) % 4 // 2, 2
                options[0], options[1] = 0, 1
            if share > 0:
                if count > 1 and found < limit and np.random.random() < share and (not alone or turn == side):
                    _write_option(xs[row], s, turn, work[0], phase, choice)
                    kept, others, need = 1, count - 1, min(count, MOST) - 1
                    for i in range(count):
                        if options[i] != choice:
                            if np.random.randint(0, others) < need:
                                _write_option(xs[row + kept], s, turn, work[0], phase, options[i])
                                kept, need = kept + 1, need - 1
                            others -= 1
                    sizes[found], weights[found] = kept, 1
                    row, found = row + kept, found + 1
            elif count and found < limit and (not alone or turn == side):
                own = 0
                for i in range(count):
                    _write_option(x, s, turn, work[0], phase, options[i])
                    if i == 0:
                        memory = remember(judge, x)
                    values[i] = value_with(judge, x, memory)
                    if options[i] == choice:
                        own = i
                best, chance = _judge(values, count)
                if chance >= AGREED:
                    agreed += 1
                    if values[best] - values[own] >= 1e-5:
                        _write_option(xs[row], s, turn, work[0], phase, options[best])
                        _write_option(xs[row + 1], s, turn, work[0], phase, options[own])
                        kept, others, need = 2, count - 2, min(count, MOST) - 2
                        for i in range(count):
                            if i != best and i != own:
                                if np.random.randint(0, others) < need:
                                    _write_option(xs[row + kept], s, turn, work[0], phase, options[i])
                                    kept, need = kept + 1, need - 1
                                others -= 1
                        sizes[found], weights[found] = kept, 2 * chance - 1
                        row, found = row + kept, found + 1
            if phase == e.PLAY:
                if choice < 0:
                    zero = np.int64(0)
                    e.play_cards(s, turn, zero, zero, zero, zero)
                else:
                    e.play_cards(s, turn, work[0][choice, 0], work[0][choice, 1], work[0][choice, 2], work[0][choice, 3])
            elif phase == e.WISH:
                e.make_wish(s, choice)
            elif phase == e.DRAGON:
                e.take_trick(s, (turn + 1 + 2 * choice) % 4)
            else:
                e.take_trick(s, turn)
    return xs[:row].copy(), sizes[:found].copy(), weights[:found].copy(), agreed
