"""
Der Probespieler (montecarlo-…): Er verteilt die Karten, die er nicht sieht, viele Male zufällig und spielt mit jeder Verteilung die besten Züge
des Netzes bis zum Ende der Runde durch. Vielversprechende Züge prüft er öfter als andere (Sequential Halving). Dabei spielt auf allen Plätzen dasselbe Netz. Er benutzt nur, was ein Spieler am Tisch weiß.

Probespiele macht er nur für seine Züge samt kleinem Tichu. Alles andere (großes Tichu, Schupfen, Wunsch, Drache, Bomben außer der
Reihe) entscheidet das Netz.
"""

import numpy as np
from numba import njit

from agents import heuristic_agent, net_agent
from lib import engine as e
from lib.features import AT_DRAGON, AT_WISH, FEATURES
from lib.play import add_score, finish_round, is_game_over, play_round, win_chance

DEAL_TRIES = 100
"""So oft wird höchstens neu gemischt, bis die Verteilung zu den nicht erfüllten Wünschen passt."""


@njit(cache=True)
def redeal(s, me):
    """
    Verteilt die fremden Karten neu, passend zu dem, was der Spieler weiß: Kartenzahl der anderen, seine eigenen Schupfkarten und
    wer einen gewünschten Rang nicht hatte.

    :param me: Der Spieler, der nachdenkt.
    :return: Neuer Spielstand.
    """
    t = s.copy()
    played = s[e.PLAYED_BY] | s[e.PLAYED_BY + 1] | s[e.PLAYED_BY + 2] | s[e.PLAYED_BY + 3]
    unseen = e.ALL_CARDS & ~played & ~s[e.HANDS + me]
    fixed, need = np.zeros(4, np.int64), np.zeros(4, np.int64)
    for i in range(3):
        p, card = (me + 1 + i) % 4, s[e.GIVEN + 3 * me + i]
        need[p] = e.count_cards(s[e.HANDS + p])
        if unseen & e.bit(card):
            # Die eigene Schupfkarte ist noch nicht gespielt, also hat er sie noch
            fixed[p] = e.bit(card)
            unseen &= ~e.bit(card)
            need[p] -= 1
    cards, n = np.empty(56, np.int64), 0
    for c in range(56):
        if unseen & e.bit(c):
            cards[n] = c
            n += 1
    for _ in range(DEAL_TRIES):
        order, at, good = np.random.permutation(n), 0, True
        for i in range(1, 4):
            p = (me + i) % 4
            hand = fixed[p]
            for _ in range(need[p]):
                hand |= e.bit(cards[order[at]])
                at += 1
            t[e.HANDS + p] = hand
            without = s[e.WITHOUT + p]
            if without and hand & e.RANK_MASKS[without]:
                good = False
        if good:
            break
    # Was die anderen untereinander geschupft haben, weiß er nicht. Die Netze fragen danach, also wird es geraten: dem Partner eher hoch, Gegnern eher niedrig.
    used = np.int64(0)
    for i in range(3):
        used |= e.bit(s[e.GIVEN + 3 * me + i])
    for i in range(1, 4):
        giver = (me + i) % 4
        for step in range(3):
            taker = (giver + 1 + step) % 4
            if taker == me:
                continue
            pool, m = (t[e.HANDS + taker] | s[e.PLAYED_BY + taker]) & ~used, 0
            for c in range(56):
                if pool & e.bit(c):
                    cards[m] = c
                    m += 1
            best = cards[np.random.randint(0, m)]
            for _ in range(2):
                c = cards[np.random.randint(0, m)]
                if (e.CARD_RANKS[c] > e.CARD_RANKS[best]) == (step == 1):
                    best = c
            t[e.GIVEN + 3 * giver + step] = best
            used |= e.bit(best)
    return t


@njit(cache=True)
def find_moves(work, s, player, net, top):
    """
    Die besten Züge nach den Noten des Netzes, jeder ohne und, falls erlaubt, mit kleinem Tichu.

    :param top: So viele höchstens.
    :return: Je Zug [Karten, Typ, Länge, Rang, Ansage], bester zuerst (passen = lauter Nullen), und die Noten.
    """
    x, n = np.empty(FEATURES, np.uint8), e.build_combinations(work, s[e.HANDS + player])
    _, can_pass = e.mark_playable(work, n, s)
    out, marks, before = work[0], work[5], s[e.ANNOUNCED + player]
    may = s[e.FINISHED] == 0 and not before and not s[e.ANNOUNCED + (player + 2) % 4] and e.count_cards(s[e.HANDS + player]) == 14
    moves, values, m, memory = np.zeros((2 * n + 1, 5), np.int64), np.empty(2 * n + 1), 0, None
    for announce in range(2 if may else 1):
        if announce:
            s[e.ANNOUNCED + player] = 1
        for i in range(-1 if can_pass and not announce else 0, n):
            if i < 0 or marks[i]:
                net_agent.write_row(x, s, player, out, i)
                if memory is None:
                    memory = net_agent.remember(net, x)
                values[m] = net_agent.value_with(net, x, memory)
                if i >= 0:
                    for k in range(4):
                        moves[m, k] = out[i, k]
                moves[m, 4] = announce
                m += 1
    s[e.ANNOUNCED + player] = before
    order = np.argsort(-values[:m])[:top]
    return moves[order], values[order]


@njit(cache=True)
def play_out(work, world, player, move, nets):
    """Ein Probespiel: Der Spieler macht einen Zug aus find_moves(), dann spielt Netz 0 auf allen Plätzen. Rückgabe: Spielstand am Ende der Runde."""
    t = world.copy()
    if move[4]:
        t[e.ANNOUNCED + player] = 1
    e.play_cards(t, player, move[0], move[1], move[2], move[3])
    finish_round(work, t, np.zeros((4, 7), np.int64), nets, 0.0, np.zeros(4, np.bool_), np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), 0)
    return t


@njit(cache=True)
def try_moves(work, s, player, moves, alive, nets, start, stop, results, real=False):
    """
    Spielt Züge mit denselben zufälligen Verteilungen zu Ende.

    :param moves: Züge aus find_moves().
    :param alive: Nummern der Züge, die geprüft werden.
    :param nets: Netz 0 spielt auf allen Plätzen.
    :param start: Nummer des ersten Probespiels, stop = Nummer nach dem letzten.
    :param results: Nimmt je Zug und Probespiel die Punktdifferenz der Runde aus Sicht des Spielers auf.
    :param real: Mit den echten Karten statt mit zufälligen, nur um hinterher zu prüfen, ob die Wahl gut war.
    """
    team = player % 2
    for d in range(start, stop):
        world = s if real else redeal(s, player)
        for j in alive:
            t = play_out(work, world, player, moves[j], nets)
            results[j, d] = t[e.SCORE + team] - t[e.SCORE + 1 - team]


@njit(cache=True)
def think(work, other, s, player, nets, top, budget, limit):
    """
    Wählt einen Zug: Alle Kandidaten kurz prüfen, die schlechtere Hälfte streichen, den Rest länger prüfen und so weiter. Die Wahl des
    Netzes bleibt immer dabei, und davon weicht er nur ab, wenn der Vorteil kein Zufall sein dürfte.

    :param other: Zweiter Arbeitsspeicher.
    :param top: So viele Züge prüft er höchstens.
    :param budget: Probespiele für alle Züge zusammen.
    :param limit: So viele Standardfehler muss der Vorteil gegenüber der Wahl des Netzes betragen.
    :return: [Karten, Typ, Länge, Rang, Ansage].
    """
    return weigh(other, s, player, find_moves(work, s, player, nets[0], top)[0], nets, budget, limit)


@njit(cache=True)
def weigh(other, s, player, moves, nets, budget, limit):
    """Wählt unter den Zügen aus find_moves(), siehe think()."""
    if len(moves) == 1:
        return moves[0]
    results, counts, alive = np.zeros((len(moves), budget)), np.zeros(len(moves), np.int64), np.arange(len(moves))
    done, rest, stages = 0, budget, int(np.ceil(np.log2(len(moves))))
    while stages and rest >= len(alive):
        stop = done + max(1, rest // (stages * len(alive)))
        try_moves(other, s, player, moves, alive, nets, done, stop, results)
        rest -= (stop - done) * len(alive)
        done, stages = stop, stages - 1
        counts[alive] = done
        if len(alive) > 2:
            means = np.array([results[j, :done].mean() for j in alive])
            means[0] = np.inf  # die Wahl des Netzes steht vorn und bleibt
            alive = alive[np.sort(np.argsort(-means)[:(len(alive) + 1) // 2])]
    best, gain = 0, 0.0
    for j in range(1, len(moves)):
        n = counts[j]
        if n >= 3:
            change = results[j, :n] - results[0, :n]
            mean = change.mean()
            if mean > gain and mean > limit * change.std() / (n - 1) ** 0.5:
                best, gain = j, mean
    return moves[best]


@njit(cache=True, nogil=True)
def choose(states, xs, sizes, seed, nets, top, budget, limit):
    """
    Wählt in Spielsituationen aus echten Partien (replay() in lib/human.py) unter den dort notierten Möglichkeiten.

    :param states: Spielstände.
    :param xs: Merkmale aller Möglichkeiten, hintereinander.
    :param sizes: Zahl der Möglichkeiten je Spielstand.
    :return: Je Spielstand die Nummer der Wahl des Netzes und die des Probespielers.
    """
    np.random.seed(seed)
    work, other, x = e.new_workspace(), e.new_workspace(), np.empty(FEATURES, np.uint8)
    result, row = np.zeros((len(states), 2), np.int64), 0
    for i in range(len(states)):
        s = states[i, :e.SIZE].copy()
        player, before = s[e.TURN], s[e.ANNOUNCED + s[e.TURN]]
        moves, _ = find_moves(work, s, player, nets[0], 10000)
        kept, numbers, taken = np.empty(sizes[i], np.int64), np.empty(sizes[i], np.int64), np.zeros(sizes[i], np.bool_)
        n = 0
        for m in range(len(moves)):
            s[e.ANNOUNCED + player] = 1 if moves[m, 4] else before
            net_agent.write_row(x, s, player, moves, m if moves[m, 0] else -1)
            for k in range(sizes[i]):
                if not taken[k] and np.array_equal(x, xs[row + k]):
                    kept[n], numbers[n], taken[k] = m, k, True
                    n += 1
                    break
        s[e.ANNOUNCED + player] = before
        row += sizes[i]
        if n < sizes[i]:
            result[i] = -1  # Eine Möglichkeit kennt er nicht: Nach dem Partner sagt er nie an
            continue
        best = moves[kept[:min(n, top)]]
        move = weigh(other, s, player, best, nets, budget, limit)
        result[i] = numbers[0]
        for m in range(len(best)):
            if np.array_equal(best[m], move):
                result[i, 1] = numbers[m]
    return result


@njit(cache=True)
def play_trials(work, other, s, deck, side, nets, top, budget, limit):
    """
    Spielt eine Runde: Auf den Plätzen side und side + 2 sitzt der Probespieler, sonst Netz 0. Der Stand der Partie in s bleibt, wie er ist.

    :param top: So viele Züge prüft er.
    :param budget: Probespiele je Entscheidung.
    :param limit: Siehe think().
    """
    x, best_x = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    deal(s, deck, nets[0], x)
    while s[e.PHASE] != e.OVER:
        if s[e.PHASE] == e.PLAY and s[e.TURN] % 2 == side and not throw_bomb(work, s, nets[0], x, best_x):
            player = s[e.TURN]
            cards, kind, length, rank, announce = think(work, other, s, player, nets, top, budget, limit)
            if announce:
                s[e.ANNOUNCED + player] = 1
            e.play_cards(s, player, cards, kind, length, rank)
        elif s[e.PHASE] != e.PLAY or s[e.TURN] % 2 != side:
            step(work, s, nets[0], x, best_x)


@njit(cache=True)
def deal(s, deck, net, x):
    """Austeilen, große Tichus und Schupfen mit dem Netz."""
    best_x, xs, players = np.empty(FEATURES, np.uint8), np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64)
    e.start_round(s, deck)
    for p in range(4):
        e.decide_grand(s, p, net_agent.decide_grand(s, p, net, 0.0, x, best_x))
    for p in range(4):
        cards, _ = net_agent.decide_schupf(s, p, net, 0.0, x, xs, players, 0, False)
        e.give_cards(s, p, cards[0], cards[1], cards[2])


@njit(cache=True)
def throw_bomb(work, s, net, x, best_x):
    """Fragt die Spieler außer der Reihe nach einer Bombe wie finish_round(); True, wenn eine geworfen wurde."""
    for i in range(1, 5 if s[e.PHASE] == e.DRAGON else 4):
        p = (s[e.TURN] + i) % 4
        index, _ = net_agent.decide_bomb(work, s, p, net, 0.0, x, best_x)
        if index >= 0:
            e.play_cards(s, p, work[0][index, 0], np.int64(e.BOMB), work[0][index, 2], work[0][index, 3])
            return True
    return False


@njit(cache=True)
def step(work, s, net, x, best_x):
    """Ein Schritt der Runde, das Netz entscheidet auf allen Plätzen; wie finish_round()."""
    if throw_bomb(work, s, net, x, best_x):
        return
    turn, phase = s[e.TURN], s[e.PHASE]
    if phase == e.PLAY:
        index, _ = net_agent.play(work, s, turn, net, 0.0, x, best_x, True)
        if index < 0:
            zero = np.int64(0)
            e.play_cards(s, turn, zero, zero, zero, zero)
        else:
            e.play_cards(s, turn, work[0][index, 0], work[0][index, 1], work[0][index, 2], work[0][index, 3])
    elif phase == e.WISH:
        e.make_wish(s, net_agent.decide_wish(s, turn, net, 0.0, x, best_x))
    elif phase == e.DRAGON:
        decided = e.is_round_decided(s)
        e.take_trick(s, heuristic_agent.decide_dragon(s, turn) if decided else net_agent.decide_dragon(s, turn, net, 0.0, x, best_x))
    else:
        e.take_trick(s, turn)


@njit(cache=True, nogil=True)
def collect(rounds, seed, nets, share, top, count):
    """
    Sammelt Entscheidungen aus dem Selbstspiel des Netzes und spielt ihre besten Züge durch.

    :param share: Anteil der Züge, die geprüft werden.
    :return: Punktdifferenzen [Entscheidungen, top, count] (NaN = so viele Züge gab es nicht), Noten des Netzes [Entscheidungen, top],
             [Karten auf der eigenen Hand, Zug mit Ansage dabei], die Zahl aller Züge mit Auswahl und die Punktdifferenzen mit den
             echten Karten [Entscheidungen, top].
    """
    np.random.seed(seed)
    work, other, s = e.new_workspace(), e.new_workspace(), np.zeros(e.SIZE, np.int64)
    x, best_x = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    size, n, total = int(rounds * 80 * share) + 20, 0, 0
    results, values = np.full((size, top, count), np.nan, np.float32), np.full((size, top), np.nan)
    kinds, truth = np.zeros((size, 2), np.int64), np.full((size, top), np.nan)
    for _ in range(rounds):
        deal(s, np.random.permutation(56), nets[0], x)
        while s[e.PHASE] != e.OVER:
            if s[e.PHASE] == e.PLAY:
                moves, notes = find_moves(work, s, s[e.TURN], nets[0], top)
                if len(moves) > 1:
                    total += 1
                    if n < size and np.random.random() < share:
                        table, everyone = np.empty((len(moves), count)), np.arange(len(moves))
                        try_moves(other, s, s[e.TURN], moves, everyone, nets, 0, count, table)
                        fact = np.empty((len(moves), 1))
                        try_moves(other, s, s[e.TURN], moves, everyone, nets, 0, 1, fact, True)
                        truth[n, :len(moves)] = fact[:, 0]
                        results[n, :len(moves)], values[n, :len(moves)] = table, notes
                        kinds[n, 0], kinds[n, 1] = e.count_cards(s[e.HANDS + s[e.TURN]]), moves[:, 4].max()
                        n += 1
            step(work, s, nets[0], x, best_x)
    return results[:n], values[:n], kinds[:n], total, truth[:n]


@njit(cache=True)
def rate_choice(work, s, player, nets, xs, notes, row, chances, stretch):
    """Benotet alle Wünsche oder beide Empfänger des Drachens mit je einem Probespiel mit den echten Karten. Rückgabe: Zahl der Möglichkeiten."""
    team, wish = player % 2, s[e.PHASE] == e.WISH
    own, their = s[e.TOTAL + team], s[e.TOTAL + 1 - team]
    count = 13 if wish else 2
    for j in range(count):
        t = s.copy()
        if wish:
            e.make_wish(t, 2 + j)
            s[e.WISHED] = 2 + j
        else:
            e.take_trick(t, (player + 1 + 2 * j) % 4)
        net_agent.write_choice(xs[row + j], s, player, AT_WISH if wish else AT_DRAGON + j)
        finish_round(work, t, np.zeros((4, 7), np.int64), nets, 0.0, np.zeros(4, np.bool_), np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), 0)
        chance = win_chance(chances, own + t[e.SCORE + team], their + t[e.SCORE + 1 - team])
        notes[row + j] = (chance - win_chance(chances, own, their)) / win_chance(stretch, own, their)
    if wish:
        s[e.WISHED] = 0
    return count


@njit(cache=True, nogil=True)
def rate_moves(rounds, seed, nets, share, top, worlds, chances, stretch, wishes=False):
    """
    Spielt Runden mit dem Netz auf allen Plätzen und benotet Züge mit Probespielen. practice.py lernt daraus.

    :param share: Anteil der Züge mit Auswahl, die benotet werden.
    :param top: So viele Züge je Entscheidung, die besten nach den Noten des Netzes.
    :param worlds: So viele zufällige Verteilungen je Entscheidung; 0 = ein Probespiel mit den echten Karten.
    :param chances: Tabellen für win_chance() wie bei play_many(), ebenso stretch.
    :param wishes: Auch jeden Wunsch und jeden verschenkten Drachen benoten, immer mit den echten Karten.
    :return: Merkmale, Möglichkeiten je Entscheidung (bei Zügen die Wahl des Netzes zuerst), Note je Zeile in der Einheit des Netzes.
    """
    np.random.seed(seed)
    work, other, s = e.new_workspace(), e.new_workspace(), np.zeros(e.SIZE, np.int64)
    x, best_x = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    limit = int(rounds * 60 * share) + 50
    extra = 4 * rounds + 50 if wishes else 0  # höchstens ein Wunsch und wenige Drachen je Runde
    space = limit * top + extra * 13
    xs, sizes, notes = np.empty((space, FEATURES), np.uint8), np.empty(limit + extra, np.int64), np.empty(space, np.float32)
    row = found = 0
    for _ in range(rounds):
        s[e.TOTAL] = 5 * np.random.randint(-40, 200)
        s[e.TOTAL + 1] = 100 * np.random.randint(-2, 10) + -s[e.TOTAL] % 100
        deal(s, np.random.permutation(56), nets[0], x)
        while s[e.PHASE] != e.OVER:
            if s[e.PHASE] == e.PLAY and found < limit and np.random.random() < share:
                player = s[e.TURN]
                moves, _ = find_moves(work, s, player, nets[0], top)
                if len(moves) > 1:
                    team, before = player % 2, s[e.ANNOUNCED + player]
                    own, their = s[e.TOTAL + team], s[e.TOTAL + 1 - team]
                    notes[row:row + len(moves)] = 0
                    for _ in range(max(1, worlds)):
                        world = redeal(s, player) if worlds else s
                        for j in range(len(moves)):
                            t = play_out(other, world, player, moves[j], nets)
                            notes[row + j] += win_chance(chances, own + t[e.SCORE + team], their + t[e.SCORE + 1 - team])
                    for j in range(len(moves)):
                        s[e.ANNOUNCED + player] = max(moves[j, 4], before)
                        net_agent.write_row(xs[row + j], s, player, moves, j)
                        notes[row + j] = (notes[row + j] / max(1, worlds) - win_chance(chances, own, their)) / win_chance(stretch, own, their)
                    s[e.ANNOUNCED + player] = before
                    sizes[found] = len(moves)
                    row, found = row + len(moves), found + 1
            elif wishes and found < limit + extra and (s[e.PHASE] == e.WISH or s[e.PHASE] == e.DRAGON and not e.is_round_decided(s)):
                sizes[found] = rate_choice(other, s, s[e.TURN], nets, xs, notes, row, chances, stretch)
                row, found = row + sizes[found], found + 1
            step(work, s, nets[0], x, best_x)
    return xs[:row].copy(), sizes[:found].copy(), notes[:row].copy()


@njit(cache=True, nogil=True)
def duel(deals, seed, nets, top, budget, limit):
    """
    Zwei Probespieler gegen zweimal das Netz, jede Kartenverteilung zweimal mit vertauschten Teams.

    :return: Punkte je Runde aus Sicht der Probespieler, je Verteilung; [Ansagen, davon geschafft] klein und groß für beide Teams.
    """
    np.random.seed(seed)
    work, other, s = e.new_workspace(), e.new_workspace(), np.zeros(e.SIZE, np.int64)
    result, tichus = np.zeros(deals), np.zeros((2, 4), np.int64)
    for i in range(deals):
        deck = np.random.permutation(56)
        for side in range(2):
            play_trials(work, other, s, deck, side, nets, top, budget, limit)
            result[i] += (s[e.SCORE + side] - s[e.SCORE + 1 - side]) / 2
            for p in range(4):
                level = s[e.ANNOUNCED + p]
                if level:
                    team = 0 if p % 2 == side else 1
                    tichus[team, 2 * level - 2] += 1
                    tichus[team, 2 * level - 1] += s[e.ORDER] == p
    return result, tichus


@njit(cache=True, nogil=True)
def win_games(games, seed, nets, top, budget, limit):
    """
    Zwei Probespieler gegen zweimal das Netz, ganze Partien bis 1000 Punkte: je zwei mit denselben Karten und vertauschten Teams.

    :return: Je Paar der Anteil der Partien, die die Probespieler gewinnen (0, 0,5 oder 1).
    """
    np.random.seed(seed)
    work, other, s = e.new_workspace(), e.new_workspace(), np.zeros(e.SIZE, np.int64)
    won = np.zeros(games // 2)
    for i in range(len(won)):
        decks = np.empty((60, 56), np.int64)
        for k in range(len(decks)):
            decks[k] = np.random.permutation(56)
        for side in range(2):
            s[:] = 0
            number = 0
            while not is_game_over(s):
                deck = decks[number] if number < len(decks) else np.random.permutation(56)
                play_trials(work, other, s, deck, side, nets, top, budget, limit)
                add_score(s)
                number += 1
            won[i] += (s[e.TOTAL + side] > s[e.TOTAL + 1 - side]) / 2
    return won


@njit(cache=True)
def check_step(rounds, seed, nets):
    """Prüft step() gegen play_round(): Zahl der Runden, die anders ausgehen (muss 0 sein)."""
    np.random.seed(seed)
    work, s, t = e.new_workspace(), np.zeros(e.SIZE, np.int64), np.zeros(e.SIZE, np.int64)
    x, best_x = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    xs, players, wrong = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), 0
    for _ in range(rounds):
        deck = np.random.permutation(56)
        play_round(work, s, deck, np.zeros((4, 7), np.int64), nets, 0.0, np.zeros(4, np.bool_), xs, players, 0)
        deal(t, deck, nets[0], x)
        while t[e.PHASE] != e.OVER:
            step(work, t, nets[0], x, best_x)
        wrong += not np.array_equal(s, t)
    return wrong


@njit(cache=True)
def check_deals(rounds, seed, nets):
    """
    Prüft redeal(): Stimmen Karten, Kartenzahlen und die eigenen Schupfkarten, und ist die Verteilung unabhängig von den echten Händen?

    :return: Geprüfte Verteilungen, falsche, solche mit anderen Karten als in Wahrheit, und wie oft dieselbe Verteilung herauskam,
             nachdem die echten Hände vorher vertauscht worden waren (muss gleich der Zahl der Prüfungen sein).
    """
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    x, best_x, counts = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8), np.zeros(4, np.int64)
    for r in range(rounds):
        np.random.seed(seed + r)
        deal(s, np.random.permutation(56), nets[0], x)
        while s[e.PHASE] != e.OVER:
            if s[e.PHASE] == e.PLAY:
                me, played = s[e.TURN], s[e.PLAYED_BY] | s[e.PLAYED_BY + 1] | s[e.PLAYED_BY + 2] | s[e.PLAYED_BY + 3]
                first = redeal(s, me)
                hands, good = np.int64(0), first[e.HANDS + me] == s[e.HANDS + me]
                for p in range(4):
                    good &= hands & first[e.HANDS + p] == 0 and e.count_cards(first[e.HANDS + p]) == e.count_cards(s[e.HANDS + p])
                    hands |= first[e.HANDS + p]
                for i in range(3):
                    card = e.bit(s[e.GIVEN + 3 * me + i])
                    good &= bool(card & played) or bool(card & first[e.HANDS + (me + 1 + i) % 4])
                good &= hands == e.ALL_CARDS & ~played
                counts[0] += 1
                counts[1] += not good
                counts[2] += not np.array_equal(first[e.HANDS:e.HANDS + 4], s[e.HANDS:e.HANDS + 4])
                np.random.seed(1)
                a = redeal(s, me)
                np.random.seed(1)
                counts[3] += np.array_equal(a, redeal(first, me))
            step(work, s, nets[0], x, best_x)
    return counts
