"""
Die gelernten Agenten: Ein neuronales Netz bewertet die Lage nach jeder möglichen Entscheidung, die beste gewinnt.

Der Code ist für alle Netze derselbe, sie unterscheiden sich nur in den gelernten Gewichten (data/training/<Name>).
Am Tisch rechnet public/api/lib/net.php genauso, geprüft mit test_engine.py.
"""

import numpy as np
from numba import njit

from agents.random_agent import pick_play
from lib import engine as e
from lib.features import AT_BOMB, AT_DRAGON, AT_GRAND, AT_SCHUPF, AT_TURN, AT_WISH, FEATURES, SCALES, write_features


def to_weights(layers) -> tuple:
    """
    Bringt ein Netz in die Form für die Engine.

    :param layers: Je Schicht (Gewichte [Ausgänge, Eingänge], Schwellen).
    :return: Tupel aus 2D-Arrays [Eingänge + 1, Ausgänge], letzte Zeile = Schwellen; die Skalierung steckt in Schicht 1.
    """
    result = []
    for i, (weights, biases) in enumerate(layers):
        weights = np.asarray(weights, np.float32)
        if i == 0:
            weights = weights * SCALES
        result.append(np.ascontiguousarray(np.vstack([weights.T, np.asarray(biases, np.float32)[None]])))
    return tuple(result)


@njit(cache=True, fastmath=True)
def _layer(weights, values, out):
    """Eine Schicht; überspringt Eingänge mit 0 (viele Merkmale und Knoten sind 0)."""
    out[:] = weights[-1]
    for i in range(len(values)):
        v = values[i]
        if v != 0:
            row = weights[i]
            for j in range(len(out)):
                out[j] += v * row[j]


@njit(cache=True, fastmath=True)
def net_value(net, x):
    """Schätzt die Punktdifferenz am Rundenende / 100 aus Sicht des Spielers."""
    a = np.empty(net[0].shape[1], np.float32)
    b = np.empty(net[1].shape[1], np.float32)
    c = np.empty(net[2].shape[1], np.float32)
    d = np.empty(1, np.float32)
    _layer(net[0], x.astype(np.float32), a)
    _layer(net[1], np.maximum(a, 0), b)
    _layer(net[2], np.maximum(b, 0), c)
    _layer(net[3], np.maximum(c, 0), d)
    return d[0]


@njit(cache=True)
def write_row(x, s, player, out, i):
    """Merkmale der Lage nach Kombination i aus work[0], -1 = passen."""
    if i < 0:
        zero = np.int64(0)
        write_features(x, s, player, zero, zero, zero, zero)
    else:
        write_features(x, s, player, out[i, 0], out[i, 1], out[i, 2], out[i, 3])


@njit(cache=True)
def _best_play(work, n, can_pass, s, player, net, x):
    """Der Zug mit dem höchsten Wert und dieser Wert."""
    out, marks = work[0], work[5]
    best, best_value = -1, -np.inf
    for i in range(-1 if can_pass else 0, n):
        if i < 0 or marks[i]:
            write_row(x, s, player, out, i)
            value = net_value(net, x)
            if value > best_value:
                best, best_value = i, value
    return best, best_value


@njit(cache=True)
def play(work, s, player, net, epsilon, x, best_x, tichu):
    """
    Wählt den Zug mit dem höchsten Wert, mit Wahrscheinlichkeit epsilon einen zufälligen.

    :param best_x: Nimmt die Merkmale des gewählten Zugs auf.
    :param tichu: Ob das Netz vorher ein kleines Tichu ansagen darf; die Ansage steht danach im Spielstand.
    :return: Nummer der Kombination in work[0] (-1 = passen), Zahl der Möglichkeiten.
    """
    n = e.build_combinations(work, s[e.HANDS + player])
    out, marks = work[0], work[5]
    count, can_pass = e.mark_playable(work, n, s)
    options = count + can_pass
    if options == 1:
        return -1 if can_pass else np.argmax(marks[:n]), 1
    best, value = _best_play(work, n, can_pass, s, player, net, x)
    if (tichu and s[e.FINISHED] == 0 and not s[e.ANNOUNCED + player]
            and e.count_cards(s[e.HANDS + player]) == 14):
        # Lohnt sich der beste Zug mit Ansage mehr? Nur wenn dabei auch Karten gespielt werden.
        s[e.ANNOUNCED + player] = 1
        other, other_value = _best_play(work, n, can_pass, s, player, net, x)
        if other >= 0 and (other_value > value) != (np.random.random() < epsilon / 2):
            best = other
        else:
            s[e.ANNOUNCED + player] = 0
    if np.random.random() < epsilon:
        best = pick_play(marks, n, can_pass, options)
    write_row(best_x, s, player, out, best)
    return best, options


@njit(cache=True)
def write_choice(x, s, player, flag):
    """Merkmale für eine Entscheidung ohne Karten; flag sagt, für welche (AT_...)."""
    zero = np.int64(0)
    write_features(x, s, player, zero, zero, zero, zero)
    x[flag] = 1
    if flag < AT_WISH:
        # Vor dem Spiel hängt die Kartenzahl der anderen nur davon ab, wer schon entschieden hat: immer 14.
        x[187:232] = 0
        x[187 + 14] = x[202 + 14] = x[217 + 14] = 1


@njit(cache=True)
def _take_better(net, x, best_x, best_value, forced):
    """Übernimmt x nach best_x, wenn der Wert höher ist oder die Wahl feststeht; gibt den neuen besten Wert zurück."""
    value = np.inf if forced else net_value(net, x)
    if value > best_value:
        best_x[:] = x
        return value, True
    return best_value, False


@njit(cache=True)
def decide_grand(s, player, net, epsilon, x, best_x):
    """Großes Tichu mit dem Netz."""
    result, best_value = False, -np.inf
    forced = np.random.randint(0, 2) if np.random.random() < epsilon / 2 else -1
    for announce in range(2):
        s[e.ANNOUNCED + player] = 2 * announce
        write_choice(x, s, player, AT_GRAND)
        best_value, better = _take_better(net, x, best_x, best_value, forced == announce)
        if better:
            result = announce == 1
    s[e.ANNOUNCED + player] = 0
    return result


@njit(cache=True)
def write_schupf(x, s, player, step, card):
    """Merkmale, nachdem der Spieler die Karte abgegeben hat (step: 0 = an rechts, 1 = Partner, 2 = links)."""
    hand = s[e.HANDS + player]
    s[e.HANDS + player] = hand & ~e.bit(card)
    s[e.GIVEN + 3 * player + step] = card
    write_choice(x, s, player, AT_SCHUPF + step)
    s[e.HANDS + player] = hand
    s[e.GIVEN + 3 * player + step] = -1


SCHUPF_ORDER = np.array([1, 0, 2])
"""Reihenfolge beim Schupfen: zuerst die Karte für den Partner, dann rechts, dann links."""


@njit(cache=True)
def decide_schupf(s, player, net, epsilon, x, xs, players, start, record):
    """
    Schupfen mit dem Netz, Karte für Karte.

    :return: Karten [an rechts, an Partner, an links] und die nächste freie Zeile in xs.
    """
    hand = s[e.HANDS + player]
    chosen, best_x = np.zeros(3, np.int64), np.empty(FEATURES, np.uint8)
    for step in SCHUPF_ORDER:
        best_value = -np.inf
        cards = s[e.HANDS + player]
        forced = e.pick_card(cards) if np.random.random() < epsilon else -1
        for card in range(56):
            if cards & e.bit(card):
                write_schupf(x, s, player, step, card)
                best_value, better = _take_better(net, x, best_x, best_value, forced == card)
                if better:
                    chosen[step] = card
        # Vormerken, damit die nächste Karte darauf abgestimmt wird
        s[e.HANDS + player] &= ~e.bit(chosen[step])
        s[e.GIVEN + 3 * player + step] = chosen[step]
        if record:
            xs[start], players[start] = best_x, player
            start += 1
    s[e.HANDS + player] = hand
    s[e.GIVEN + 3 * player:e.GIVEN + 3 * player + 3] = -1
    return chosen, start


@njit(cache=True)
def decide_wish(s, player, net, epsilon, x, best_x):
    """Wunsch mit dem Netz."""
    result, best_value = 2, -np.inf
    forced = np.random.randint(2, 15) if np.random.random() < epsilon else -1
    for rank in range(2, 15):
        s[e.WISHED] = rank
        write_choice(x, s, player, AT_WISH)
        best_value, better = _take_better(net, x, best_x, best_value, forced == rank)
        if better:
            result = rank
    s[e.WISHED] = 0
    return result


@njit(cache=True)
def decide_dragon(s, player, net, epsilon, x, best_x):
    """Wer den Stich mit dem Drachen bekommt, mit dem Netz."""
    result, best_value = 0, -np.inf
    forced = np.random.randint(0, 2) if np.random.random() < epsilon else -1
    for side in range(2):
        write_choice(x, s, player, AT_DRAGON + side)
        best_value, better = _take_better(net, x, best_x, best_value, forced == side)
        if better:
            result = side
    return (player + 1 + 2 * result) % 4


@njit(cache=True)
def write_no_bomb(x, s, player):
    """Merkmale, wenn der Spieler außer der Reihe keine Bombe wirft."""
    write_choice(x, s, player, AT_BOMB)
    offset = (s[e.TURN] - player) % 4
    if offset:
        x[AT_TURN + offset - 1] = 1


@njit(cache=True)
def decide_bomb(work, s, player, net, epsilon, x, best_x):
    """
    Bombe außer der Reihe mit dem Netz.

    :return: Nummer der Kombination in work[0] (-1 = keine), Zahl der Möglichkeiten.
    """
    hand = s[e.HANDS + player]
    if (s[e.TYPE] == e.PASS or s[e.PHASE] not in (e.PLAY, e.TAKE, e.DRAGON) or e.is_round_decided(s)
            or not e.has_bomb(hand)):
        return -1, 0
    n = e.build_combinations(work, hand)
    out = work[0]
    write_no_bomb(x, s, player)
    # Selten zufällig: Gefragt wird nach jedem Zug, sonst flöge fast jede Bombe sofort.
    explore = np.random.random() < epsilon / 5
    best_value, _ = _take_better(net, x, best_x, -np.inf, False)
    best, options = -1, 1
    for i in range(n):
        if out[i, 1] != e.BOMB:
            break
        if e.is_playable(s, out[i, 0], out[i, 1], out[i, 2], out[i, 3]):
            options += 1
            write_row(x, s, player, out, i)
            best_value, better = _take_better(net, x, best_x, best_value, explore)
            if better:
                best = i
    return best, options
