"""
Misst das Spielverhalten: prüft an Kriterien (lib/criteria.py), wo ein Netz anders spielt, als es Menschen meist
tun, und ob das schadet: Jede Runde mit einer unüblichen Wahl wird ab dieser Stelle noch einmal gespielt, mit derselben
Kartenverteilung, aber mit der besten üblichen Wahl. Schreibt data/training/<Name>/criteria.json, zu sehen auf
public/dev/report/training.php.

Aufruf: python ai/training/criteria.py <Name> [--rounds 60000] [--workers 8]
"""

import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from numba import njit

import config
from agents import heuristic_agent, net_agent
from agents.net_agent import SCHUPF_ORDER, net_value, write_choice, write_no_bomb, write_row, write_schupf
from lib import engine as e
from lib.features import AT_DRAGON, AT_GRAND, AT_WISH, FEATURES
from lib.human import FIELDS, SHARE, HumanGames, replay
from lib.montecarlo import think
from lib.net import own_nets
from lib.play import BOMB, MOVE, finish_round, make_seats, win_chance
from lib.criteria import (BOMBS, DRAGONS, GRANDS, MORE_MOVES, MOVE_NUMBERS, SCHUPF_NUMBERS, SCHUPFS, TEXTS, TICHU_NUMBERS, USUAL,
                          WATCHED, WISHES, count_moves, look_bomb, look_dragon, look_grand, look_move, look_schupf, look_tichu, look_wish, note)
from measure import as_second, load
from rate import JUDGE, load_net, rate_choices

HUMAN_ROUNDS = 40000
"""So viele Runden der Brettspielwelt dienen zum Vergleich."""

BOMB_SHARE = 0.1
"""Beim Lernen: Anteil der nicht geworfenen Bomben außer der Reihe, bei denen das Werfen nachgespielt wird."""


@njit(cache=True)
def _schupf(s, player, net, x, chosen, start, k):
    """
    Schupft neu ab Schritt start, bei diesem Schritt nur mit Karten, die nach Kriterium k üblich sind.

    :param chosen: Karten [rechts, Partner, links]; die Schritte vor start bleiben.
    :return: Karten und ob es eine übliche gab.
    """
    result, hand, found = chosen.copy(), s[e.HANDS + player], True
    for number, step in enumerate(SCHUPF_ORDER):
        if number >= start:
            cards, best = s[e.HANDS + player], -np.inf
            for card in range(56):
                if cards & e.bit(card) and (number > start or look_schupf(k, s, player, step, card) == USUAL):
                    write_schupf(x, s, player, step, card)
                    value = net_value(net, x)
                    if value > best:
                        best, result[step] = value, card
            found = found and best > -np.inf
        s[e.HANDS + player] &= ~e.bit(result[step])
        s[e.GIVEN + 3 * player + step] = result[step]
    s[e.HANDS + player] = hand
    s[e.GIVEN + 3 * player:e.GIVEN + 3 * player + 3] = -1
    return result, found


@njit(cache=True)
def _give_all(s, given):
    for p in range(4):
        e.give_cards(s, p, given[p, 0], given[p, 1], given[p, 2])


@njit(cache=True)
def _rule_bomb(work, s, player):
    """Wie net_agent.decide_bomb(), aber mit dem heuristik-v1."""
    bomb, _, _ = heuristic_agent.decide_bomb(work, s, player)
    options, index = 1, -1
    if s[e.TYPE] == e.PASS or not e.has_bomb(s[e.HANDS + player]):
        return index, 0
    for i in range(e.build_combinations(work, s[e.HANDS + player])):
        cards, kind, length, rank = work[0][i]
        if kind != e.BOMB:
            break
        options += e.is_playable(s, cards, kind, length, rank)
        if cards == bomb:
            index = i
    return index, options


@njit(cache=True)
def _act(work, s, net, x, best_x, tichu):
    """Der Spieler am Zug entscheidet mit dem Netz, ohne dass jemand vorher eine Bombe wirft."""
    turn, phase = s[e.TURN], s[e.PHASE]
    if phase == e.PLAY:
        index, _ = net_agent.play(work, s, turn, net, 0.0, x, best_x, tichu)
        _apply(work, s, turn, index)
    elif phase == e.WISH:
        e.make_wish(s, net_agent.decide_wish(s, turn, net, 0.0, x, best_x))
    elif phase == e.DRAGON and not e.is_round_decided(s):
        e.take_trick(s, net_agent.decide_dragon(s, turn, net, 0.0, x, best_x))
    else:
        e.take_trick(s, (turn + 1) % 4 if phase == e.DRAGON else turn)


@njit(cache=True)
def _apply(work, s, player, index):
    """Spielt Kombination index aus work[0], -1 = passen."""
    if index < 0:
        zero = np.int64(0)
        e.play_cards(s, player, zero, zero, zero, zero)
    else:
        cards, kind, length, rank = work[0][index]
        e.play_cards(s, player, cards, kind, length, rank)


@njit(cache=True)
def _best_bomb(work, s, player, net, x):
    """Nummer der spielbaren Bombe mit dem höchsten Wert und legt alle Kombinationen in work[0] ab."""
    n = e.build_combinations(work, s[e.HANDS + player])
    out, best, best_value, i = work[0], -1, -np.inf, 0
    while i < n and out[i, 1] == e.BOMB:
        if e.is_playable(s, out[i, 0], out[i, 1], out[i, 2], out[i, 3]):
            write_row(x, s, player, out, i)
            value = net_value(net, x)
            if value > best_value:
                best, best_value = i, value
        i += 1
    return best


@njit(cache=True)
def _usual_move(work, n, can_pass, s, player, net, x, k):
    """Der beste Zug, der nach Kriterium k üblich ist."""
    out, marks = work[0], work[5]
    best, best_value, zero = -1, -np.inf, np.int64(0)
    for i in range(-1 if can_pass else 0, n):
        if i >= 0 and not marks[i]:
            continue
        state = (look_move(k, s, player, zero, zero, zero) if i < 0 else
                 look_move(k, s, player, out[i, 0], out[i, 1], out[i, 3]))
        if state == USUAL:
            write_row(x, s, player, out, i)
            value = net_value(net, x)
            if value > best_value:
                best, best_value = i, value
    return best


@njit(cache=True)
def _compare(work, s, nets, seats, x, players, nobody, book, m, k, player):
    """
    Spielt die Runde mit der anderen Wahl zu Ende und trägt den Vergleich als Nummer m in book ein.

    :param k: Kriterium, -1 = Bombe außer der Reihe ohne Kriterium.
    :return: Nächste freie Nummer.
    """
    finish_round(work, s, seats, nets, 0.0, nobody, x, players, 0)
    book[0][m], book[1][m] = k, player % 2
    book[2][m, 0], book[2][m, 1] = s[e.SCORE], s[e.SCORE + 1]
    return m + 1


@njit(cache=True, nogil=True)
def watch(rounds, seed, nets, seats, chances, stretch, top=6, budget=0, margin=2.5):
    """
    Spielt Runden und beobachtet jede Entscheidung von Netz 0.

    :param seats: Wer wo spielt, siehe play_round(); beobachtet werden nur die Plätze von Netz 0.
    :param chances: Tabelle für win_chance(). Ist sie nicht leer, entstehen Lernbeispiele: Die Runden beginnen dann bei
                    verschiedenen Ständen, und auch Bomben außer der Reihe werden ohne Kriterium verglichen.
    :param stretch: Je Stand, durch wie viel die Änderung der Gewinnchance geteilt wird (win_chances.py).
    :param budget: Mehr als 0: Netz 0 prüft seine Züge mit so vielen Probespielen, top und margin (dort limit) siehe think(). Die Unterschiede in Punkten
                   gelten dann nicht, denn nach der anderen Wahl spielt das Netz allein weiter.
    :return: Je Kriterium [traf zu, davon unüblich gewählt]; dazu [Zahl, Summe, Quadratsumme] des Unterschieds in Punkten:
             Wahl des Netzes minus beste übliche Wahl, aus Sicht seines Teams. Dann die Lernbeispiele: Merkmale der Wahl,
             Merkmale der anderen Wahl, Unterschied im Lernziel und Kriterium.
    """
    np.random.seed(seed)
    work, other, third, s = e.new_workspace(), e.new_workspace(), e.new_workspace(), np.zeros(e.SIZE, np.int64)
    x, best_x, players = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8), np.empty(12, np.int64)
    rows, nobody = np.empty((12, FEATURES), np.uint8), np.zeros(4, np.bool_)
    seen, sums = np.zeros((len(TEXTS), 2), np.int64), np.zeros((len(TEXTS), 3))
    teach, count = len(chances) > 0, 0
    # Offene Vergleiche der Runde: Kriterium, Team, Punkte beider Teams mit der anderen Wahl, Merkmale beider Wahlen
    book = (np.empty(2000, np.int64), np.empty(2000, np.int64), np.empty((2000, 2), np.int64),
            np.empty((2000, FEATURES), np.uint8), np.empty((2000, FEATURES), np.uint8))
    chosen_x, other_x = book[3], book[4]
    limit = rounds * 30 + 2000 if teach else 0
    lessons = np.empty((limit, FEATURES), np.uint8), np.empty((limit, FEATURES), np.uint8)
    gains, kinds = np.empty(limit, np.float32), np.empty(limit, np.int64)
    given, own = np.empty((4, 3), np.int64), seats[:, MOVE] == 0
    for _ in range(rounds):
        m = 0  # offene Vergleiche dieser Runde
        if teach:
            s[e.TOTAL] = 5 * np.random.randint(-40, 200)
            s[e.TOTAL + 1] = 100 * np.random.randint(-2, 10) + -s[e.TOTAL] % 100
        e.start_round(s, np.random.permutation(56))
        for p in range(4):
            net = nets[seats[p, MOVE]]
            announce = net_agent.decide_grand(s, p, net, 0.0, x, best_x)
            for k in range(SCHUPFS - GRANDS):
                if own[p] and note(seen, GRANDS + k, look_grand(k, s, p, announce)):
                    chosen_x[m] = best_x
                    t = s.copy()
                    t[e.ANNOUNCED + p] = 0 if announce else 2
                    write_choice(other_x[m], t, p, AT_GRAND)
                    t[e.ANNOUNCED + p] = 0
                    e.decide_grand(t, p, not announce)
                    for q in range(p + 1, 4):
                        e.decide_grand(t, q, net_agent.decide_grand(t, q, nets[seats[q, MOVE]], 0.0, x, rows[0]))
                    for q in range(4):
                        given[q] = net_agent.decide_schupf(t, q, nets[seats[q, MOVE]], 0.0, x, rows, players, 0, False)[0]
                    _give_all(t, given)
                    m = _compare(other, t, nets, seats, rows, players, nobody, book, m, GRANDS + k, p)
            e.decide_grand(s, p, announce)
        for p in range(4):
            given[p] = net_agent.decide_schupf(s, p, nets[seats[p, MOVE]], 0.0, x, rows, players, 0, False)[0]
        for p in range(4):
            if not own[p]:
                continue
            net, hand = nets[seats[p, MOVE]], s[e.HANDS + p]
            for place, step in enumerate(SCHUPF_ORDER):
                for k, number in enumerate(SCHUPF_NUMBERS):
                    if note(seen, number, look_schupf(k, s, p, step, given[p, step])):
                        t = s.copy()
                        t[e.HANDS + p] = hand
                        t[e.GIVEN + 3 * p:e.GIVEN + 3 * p + 3] = -1
                        trial = given.copy()
                        trial[p], found = _schupf(t, p, net, x, given[p], place, k)
                        if found:
                            write_schupf(chosen_x[m], s, p, step, given[p, step])
                            write_schupf(other_x[m], s, p, step, trial[p, step])
                            s[e.GIVEN + 3 * p + step] = -1
                            _give_all(t, trial)
                            m = _compare(other, t, nets, seats, rows, players, nobody, book, m, number, p)
                s[e.HANDS + p] &= ~e.bit(given[p, step])
                s[e.GIVEN + 3 * p + step] = given[p, step]
            s[e.HANDS + p] = hand
            s[e.GIVEN + 3 * p:e.GIVEN + 3 * p + 3] = -1
        _give_all(s, given)

        while s[e.PHASE] != e.OVER and m < 1900:
            turn, phase = s[e.TURN], s[e.PHASE]
            thrown = False
            for i in range(1, 5 if phase == e.DRAGON else 4):
                p = (turn + i) % 4
                net = nets[seats[p, MOVE]]
                if seats[p, BOMB] >= 0:
                    index, options = net_agent.decide_bomb(work, s, p, net, 0.0, x, best_x)
                else:
                    index, options = _rule_bomb(work, s, p)
                if options > 1 and own[p]:
                    cards, found = work[0][index, 0] if index >= 0 else np.int64(0), False
                    for k in range(MORE_MOVES - BOMBS):
                        if note(seen, BOMBS + k, look_bomb(k, s, p, cards)):
                            write_row(chosen_x[m], s, p, work[0], index)
                            write_no_bomb(other_x[m], s, p)
                            t = s.copy()
                            _act(other, t, nets[seats[turn, MOVE]], x, best_x, True)
                            m = _compare(other, t, nets, seats, rows, players, nobody, book, m, BOMBS + k, p)
                            found = True
                    if teach and not found and (index >= 0 or np.random.random() < BOMB_SHARE):
                        t = s.copy()
                        if index >= 0:
                            write_row(chosen_x[m], s, p, work[0], index)
                            write_no_bomb(other_x[m], s, p)
                            _act(other, t, nets[seats[turn, MOVE]], x, best_x, True)
                        else:
                            bomb = _best_bomb(work, s, p, net, x)
                            write_no_bomb(chosen_x[m], s, p)
                            write_row(other_x[m], s, p, work[0], bomb)
                            _apply(work, t, p, bomb)
                        m = _compare(other, t, nets, seats, rows, players, nobody, book, m, -1, p)
                if index >= 0:
                    _apply(work, s, p, index)
                    thrown = True
                    break
            if thrown:
                continue
            net = nets[seats[turn, MOVE]]
            if phase == e.PLAY:
                announced = s[e.ANNOUNCED + turn]
                index, options = net_agent.play(work, s, turn, net, 0.0, x, best_x, True)
                options *= own[turn]
                if budget and options > 1:
                    s[e.ANNOUNCED + turn] = announced
                    move, index = think(other, third, s, turn, nets, top, budget, margin), 0
                    s[e.ANNOUNCED + turn] = max(announced, move[4])
                    while move[0] and work[0][index, 0] != move[0]:
                        index += 1
                    index = index if move[0] else -1
                if options > 1 and index >= 0 and s[e.FINISHED] == 0 and announced < 2 and e.count_cards(s[e.HANDS + turn]) == 14:
                    announce = s[e.ANNOUNCED + turn] == 1
                    for k, number in enumerate(TICHU_NUMBERS):
                        if note(seen, number, look_tichu(k, s, turn, announce)):
                            write_row(chosen_x[m], s, turn, work[0], index)
                            t = s.copy()
                            t[e.ANNOUNCED + turn] = 1 - announce
                            _act(other, t, net, x, other_x[m], False)
                            m = _compare(other, t, nets, seats, rows, players, nobody, book, m, number, turn)
                if options > 1:
                    n = e.build_combinations(work, s[e.HANDS + turn])
                    _, can_pass = e.mark_playable(work, n, s)
                    odd = count_moves(work, n, can_pass, s, turn, index, seen)
                    for k, number in enumerate(MOVE_NUMBERS):
                        if odd >> k & 1:
                            usual = _usual_move(work, n, can_pass, s, turn, net, x, k)
                            write_row(chosen_x[m], s, turn, work[0], index)
                            write_row(other_x[m], s, turn, work[0], usual)
                            t = s.copy()
                            _apply(work, t, turn, usual)
                            m = _compare(other, t, nets, seats, rows, players, nobody, book, m, number, turn)
                _apply(work, s, turn, index)
            elif phase == e.WISH:
                rank = net_agent.decide_wish(s, turn, net, 0.0, x, best_x)
                if own[turn] and note(seen, WISHES, look_wish(s, turn, rank)):
                    chosen_x[m] = best_x
                    best, best_value, t = 0, -np.inf, s.copy()
                    for r in range(2, 15):
                        if look_wish(s, turn, r) == USUAL:
                            t[e.WISHED] = r
                            write_choice(x, t, turn, AT_WISH)
                            value = net_value(net, x)
                            if value > best_value:
                                best, best_value = r, value
                                other_x[m] = x
                    e.make_wish(t, best)
                    m = _compare(other, t, nets, seats, rows, players, nobody, book, m, WISHES, turn)
                e.make_wish(s, rank)
            elif phase == e.DRAGON and not e.is_round_decided(s):
                recipient = net_agent.decide_dragon(s, turn, net, 0.0, x, best_x)
                for k in range(BOMBS - DRAGONS):
                    if own[turn] and note(seen, DRAGONS + k, look_dragon(k, s, turn, recipient)):
                        chosen_x[m] = best_x
                        write_choice(other_x[m], s, turn, AT_DRAGON + (recipient == (turn + 1) % 4))
                        t = s.copy()
                        e.take_trick(t, (recipient + 2) % 4)
                        m = _compare(other, t, nets, seats, rows, players, nobody, book, m, DRAGONS + k, turn)
                e.take_trick(s, recipient)
            else:
                _act(work, s, net, x, best_x, True)
        if s[e.PHASE] != e.OVER:
            continue
        for i in range(m):
            k, team, points = book[0][i], book[1][i], book[2][i]
            if k >= 0:
                difference = (s[e.SCORE] - s[e.SCORE + 1] - points[0] + points[1]) * (1 if team == 0 else -1)
                sums[k, 0] += 1
                sums[k, 1] += difference
                sums[k, 2] += difference * difference
            if teach and count < limit:
                mine, opponent = s[e.TOTAL + team], s[e.TOTAL + 1 - team]
                gain = (win_chance(chances, mine + s[e.SCORE + team], opponent + s[e.SCORE + 1 - team])
                        - win_chance(chances, mine + points[team], opponent + points[1 - team]))
                lessons[0][count], lessons[1][count] = chosen_x[i], other_x[i]
                gains[count], kinds[count] = gain / win_chance(stretch, mine, opponent), k
                count += 1
    return seen, sums, lessons[0][:count].copy(), lessons[1][:count].copy(), gains[:count].copy(), kinds[:count].copy()


def count_humans(pool: ThreadPoolExecutor, rounds: int) -> np.ndarray:
    """Zählt dieselben Kriterien bei guten Spielern der Brettspielwelt."""
    with np.load(f"{config.DATA_PATH}/training/bsw-sample-v3.npz") as file:
        data, moves = {name: file[name][:rounds] for name in FIELDS}, file["moves"]
    offsets, jobs = np.concatenate([[0], np.cumsum(data["lengths"], dtype=np.int64)]), []
    for a in range(0, rounds, 250):
        jobs.append(pool.submit(_count_part, *(data[name][a:a + 250] for name in FIELDS),
                                moves[offsets[a]:offsets[min(a + 250, rounds)]]))
    return sum(job.result() for job in jobs)


def _count_part(*fields) -> np.ndarray:
    seen = np.zeros((len(TEXTS), 2), np.int64)
    replay(1, *fields, seen, np.empty((0, 0), np.int64))
    return seen


def measure_error(pool: ThreadPoolExecutor, name: str) -> list:
    """Fehler von 0 (menschlich) bis 1 und sein Standardfehler, siehe rate.py."""
    humans = HumanGames(pool, "bsw-sample-check.npz")
    return rate_choices(humans.load(range(0, len(humans.data["score"]), SHARE)), load_net(name), load_net(JUDGE))


def urgency(share: float, human: float | None) -> float:
    """
    Wie dringend das Netz ein Kriterium üben sollte: je einiger sich Menschen sind und je öfter es im Vergleich zu ihnen
    Unübliches tut, desto mehr.

    :param share: Anteil des Unüblichen beim Netz in Prozent.
    :param human: Dasselbe bei Menschen, None = unbekannt.
    """
    return 0.0 if human is None else round(abs(1 - human / 50) * max(0.0, share - human), 2)


def main() -> None:
    """
    Beobachtet, vergleicht und speichert.
    """
    parser = argparse.ArgumentParser(description="Spielverhalten messen")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--rounds", type=int, default=60000, help="Runden Selbstspiel")
    parser.add_argument("--workers", type=int, default=8, help="Threads")
    parser.add_argument("--against", help="nur einer spielt mit dem Netz, auf den anderen Plätzen sitzt dieser Lauf")
    args = parser.parse_args()
    net, row = load(args.name)
    other, second = load(args.against) if args.against else (net, None)
    seats = [make_seats(p, row, as_second(second), as_second(second)) if args.against else make_seats(0, row, row, row) for p in range(4)]
    with ThreadPoolExecutor(args.workers) as pool:
        human, error = count_humans(pool, HUMAN_ROUNDS), measure_error(pool, args.name)
        jobs = [pool.submit(watch, args.rounds // args.workers, random.getrandbits(31), own_nets(net, other), seats[i % 4],
                            np.empty((0, 0)), np.empty((0, 0)))
                for i in range(args.workers)]
        seen, sums = (sum(job.result()[i] for job in jobs) for i in range(2))
    rounds, result = args.rounds // args.workers * args.workers, []
    for k, (odd, usual) in enumerate(TEXTS):
        number, total, squares = sums[k]
        mean = total / number if number else 0.0
        spread = (max(0.0, squares / number - mean * mean) / number) ** 0.5 if number else 0.0
        entry = {"odd": odd, "usual": usual, "seen": int(seen[k, 0]), "share": round(100 * seen[k, 1] / max(1, seen[k, 0]), 2),
                 "human": round(100 * human[k, 1] / human[k, 0], 2) if human[k, 0] else None, "cases": int(number),
                 "points": [round(mean, 2), round(spread, 2)], "per100": round(100 * total / rounds, 2)}
        entry["urgency"] = 0 if k in WATCHED else urgency(entry["share"], entry["human"])
        result.append(entry)
        people = "    –" if entry["human"] is None else f"{entry['human']:5.1f}"
        print(f"{odd[:88]:88} {entry['seen']:7} {entry['share']:5.1f} % Mensch {people} %  {mean:+6.1f} ± {spread:4.1f}"
              f"  je 100 Runden {entry['per100']:+6.1f}", flush=True)
    known = [entry for k, entry in enumerate(result) if entry["human"] is not None and k not in WATCHED]
    for entry in sorted(known, key=lambda entry: -entry["urgency"])[:5]:
        print(f"Dringlichkeit {entry['urgency']:5.1f}: Nr. {result.index(entry)}, {entry['odd']}")
    print(f"Fehler: {error[0]:.3f} (0 = menschlich, 1 = nie wie üblich)")
    file = Path(config.DATA_PATH, "training", args.name, "criteria.json")
    file.write_text(json.dumps({"rounds": rounds, "error": error, "criteria": result}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
