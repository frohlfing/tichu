"""
Spielt Partien der Brettspielwelt (prepare.py) nach und liefert jede Entscheidung mit allen Möglichkeiten.
"""

import numpy as np
from numba import njit

from agents.net_agent import SCHUPF_ORDER, write_choice, write_no_bomb, write_row, write_schupf
from lib import engine as e
from lib.features import AT_DRAGON, AT_GRAND, AT_WISH, FEATURES

MOST = 12
"""Höchstens so viele Möglichkeiten je Entscheidung: die gewählte und zufällige andere."""


@njit(cache=True)
def _keep(xs, start, options, chosen):
    """Bringt die gewählte Möglichkeit nach vorn und lässt höchstens MOST übrig; gibt deren Zahl zurück."""
    if chosen:
        for k in range(FEATURES):
            xs[start, k], xs[start + chosen, k] = xs[start + chosen, k], xs[start, k]
    if options > MOST:
        for i in range(1, MOST):
            other = np.random.randint(i, options)
            for k in range(FEATURES):
                xs[start + i, k], xs[start + other, k] = xs[start + other, k], xs[start + i, k]
        return MOST
    return options


@njit(cache=True, nogil=True)
def replay(seed, decks, given, announced, wishes, dragons, good, scores, lengths, moves):
    """
    Spielt Runden nach; die Felder stammen aus prepare.py, moves beginnt mit der ersten Runde.

    :return: Merkmale aller Möglichkeiten (je Entscheidung zuerst die gewählte), Zahl der Möglichkeiten je Entscheidung,
             Rundenergebnis / 100 aus Sicht des Spielers, Zahl der verworfenen Runden.
    """
    np.random.seed(seed)
    rounds = len(scores)
    work, s, x = e.new_workspace(), np.zeros(e.SIZE, np.int64), np.empty(FEATURES, np.uint8)
    xs = np.empty((rounds * 330 + 20000, FEATURES), np.uint8)
    sizes, ys = np.empty(rounds * 80 + 1000, np.int64), np.empty(rounds * 80 + 1000, np.float32)
    row = count = position = failed = 0
    for r in range(rounds):
        first_row, first_count, end = row, count, position + lengths[r]
        if row + 9000 > len(xs):
            break
        e.start_round(s, decks[r])
        result = scores[r] / 100
        for p in range(4):
            if good[r, p]:
                yes = announced[r, p] == -2
                for k in range(2):
                    s[e.ANNOUNCED + p] = 2 * k
                    write_choice(xs[row + (k != yes)], s, p, AT_GRAND)
                s[e.ANNOUNCED + p] = 0
                sizes[count], ys[count] = 2, result if p % 2 == 0 else -result
                row, count = row + 2, count + 1
            e.decide_grand(s, p, announced[r, p] == -2)
        for p in range(4):
            if announced[r, p] == -1:
                s[e.ANNOUNCED + p] = 1
        for p in range(4):
            hand = s[e.HANDS + p]
            if good[r, p]:
                for step in SCHUPF_ORDER:
                    options = chosen = 0
                    for card in range(56):
                        if s[e.HANDS + p] & e.bit(card):
                            write_schupf(xs[row + options], s, p, step, card)
                            if card == given[r, 3 * p + step]:
                                chosen = options
                            options += 1
                    s[e.HANDS + p] &= ~e.bit(given[r, 3 * p + step])
                    s[e.GIVEN + 3 * p + step] = given[r, 3 * p + step]
                    sizes[count], ys[count] = _keep(xs, row, options, chosen), result if p % 2 == 0 else -result
                    row, count = row + sizes[count], count + 1
                s[e.HANDS + p] = hand
                s[e.GIVEN + 3 * p:e.GIVEN + 3 * p + 3] = -1
            e.give_cards(s, p, given[r, 3 * p], given[r, 3 * p + 1], given[r, 3 * p + 2])

        ok, turn_number = True, 0
        while ok and position < end:
            player, size = moves[position] & 3, moves[position] >> 2
            cards = np.int64(0)
            for k in range(size):
                cards |= e.bit(moves[position + 1 + k])
            n = e.build_combinations(work, s[e.HANDS + player])
            out, marks = work[0], work[5]
            index = -1
            if cards:
                index = -2
                for i in range(n):
                    if out[i, 0] == cards:
                        index = i
                        break
                if index == -2:
                    ok = False
                    break
            is_bomb = index >= 0 and out[index, 1] == e.BOMB
            # Bombe auf den gewonnenen Stich oder abräumen
            while s[e.PHASE] in (e.TAKE, e.DRAGON) and not (is_bomb and player != s[e.TURN]):
                if s[e.PHASE] == e.TAKE:
                    e.take_trick(s, s[e.TURN])
                else:
                    ok = _give_dragon(s, dragons[r], good[r], xs, row)
                    if not ok:
                        break
                    if good[r, s[e.OWNER]] and s[e.PHASE] != e.OVER:
                        sizes[count], ys[count] = 2, result if s[e.OWNER] % 2 == 0 else -result
                        row, count = row + 2, count + 1
            if not ok or s[e.PHASE] == e.OVER or s[e.PHASE] == e.SCHUPF:
                ok = False
                break
            for p in range(4):
                if announced[r, p] == turn_number:
                    s[e.ANNOUNCED + p] = 1
            on_turn = s[e.PHASE] == e.PLAY and player == s[e.TURN]
            if on_turn:
                options, can_pass = e.mark_playable(work, n, s)
                if (index >= 0 and not marks[index]) or (index < 0 and not can_pass):
                    ok = False
                    break
                if good[r, player] and options + can_pass > 1:
                    # Die gewählte zuerst; von vielen anderen eine zufällige Auswahl
                    write_row(xs[row], s, player, out, index)
                    others = options + can_pass - 1
                    kept, need = 1, min(others, MOST - 1)
                    for i in range(-1 if can_pass else 0, n):
                        if i != index and (i < 0 or marks[i]):
                            if np.random.randint(0, others) < need:
                                write_row(xs[row + kept], s, player, out, i)
                                kept += 1
                                need -= 1
                            others -= 1
                            if not need:
                                break
                    sizes[count], ys[count] = kept, result if player % 2 == 0 else -result
                    row, count = row + kept, count + 1
                announce = s[e.ANNOUNCED + player]
                if (good[r, player] and index >= 0 and s[e.FINISHED] == 0
                        and e.count_cards(s[e.HANDS + player]) == 14
                        and (announce == 0 or announced[r, player] == turn_number)):
                    # Derselbe Zug mit und ohne kleines Tichu
                    write_row(xs[row], s, player, out, index)
                    s[e.ANNOUNCED + player] = 1 - announce
                    write_row(xs[row + 1], s, player, out, index)
                    s[e.ANNOUNCED + player] = announce
                    sizes[count], ys[count] = 2, result if player % 2 == 0 else -result
                    row, count = row + 2, count + 1
            else:
                if not is_bomb or s[e.TYPE] == e.PASS or not e.is_playable(
                        s, out[index, 0], out[index, 1], out[index, 2], out[index, 3]):
                    ok = False
                    break
                if good[r, player]:
                    write_row(xs[row], s, player, out, index)
                    write_no_bomb(xs[row + 1], s, player)
                    sizes[count], ys[count] = 2, result if player % 2 == 0 else -result
                    row, count = row + 2, count + 1
            if index < 0:
                zero = np.int64(0)
                e.play_cards(s, player, zero, zero, zero, zero)
            else:
                e.play_cards(s, player, out[index, 0], out[index, 1], out[index, 2], out[index, 3])
            if s[e.PHASE] == e.WISH:
                wish = wishes[r]
                if wish >= 2:
                    if good[r, player]:
                        for i, rank in enumerate(range(2, 15)):
                            s[e.WISHED] = rank
                            write_choice(xs[row + i], s, player, AT_WISH)
                        s[e.WISHED] = 0
                        sizes[count], ys[count] = _keep(xs, row, 13, wish - 2), result if player % 2 == 0 else -result
                        row, count = row + sizes[count], count + 1
                    e.make_wish(s, wish)
                else:
                    e.make_wish(s, 0)  # Auf der Brettspielwelt darf man auf den Wunsch verzichten.
            position += 1 + size
            turn_number += 1
        if ok and s[e.PHASE] == e.DRAGON:
            ok = _give_dragon(s, dragons[r], good[r], xs, row)
        elif ok and s[e.PHASE] == e.TAKE:
            e.take_trick(s, s[e.TURN])
        if not ok or s[e.PHASE] != e.OVER or s[e.SCORE] - s[e.SCORE + 1] != scores[r]:
            row, count = first_row, first_count
            failed += 1
        position = end
    return xs[:row].copy(), sizes[:count].copy(), ys[:count].copy(), failed


@njit(cache=True)
def _give_dragon(s, recipient, good, xs, row):
    """Verschenkt den Stich mit dem Drachen und schreibt vorher beide Möglichkeiten nach xs, die gewählte zuerst."""
    player = s[e.TURN]
    side = (recipient - player) % 4
    if side not in (1, 3):
        return False
    if good[player]:
        chosen = side // 2
        write_choice(xs[row], s, player, AT_DRAGON + chosen)
        write_choice(xs[row + 1], s, player, AT_DRAGON + 1 - chosen)
    e.take_trick(s, recipient)
    return True
