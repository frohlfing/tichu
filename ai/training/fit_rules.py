"""
Bestimmt die Punkte der Regeln des heuristik-v2 aus Partien guter Spieler der Brettspielwelt und schreibt sie in
agents/heuristic_v2_rules.py. Die Punkte werden so gewählt, dass die Wahl der Menschen möglichst wahrscheinlich ist (Softmax).

Geprüft wird an Prüfpartien (bsw-sample-check.npz): Fehler von heuristik-v1 und -v2 von 0 (menschlich) bis 1,
wie in rate.py.

Aufruf: python ai/training/fit_rules.py [--rounds 8000] [--workers 4] [--check]
        --check: nur prüfen
"""

import argparse
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from numba import njit

import config
from agents import heuristic_agent as v1
from agents import heuristic_v2_agent as v2
from agents import heuristic_v2_rules as rules
from agents.net_agent import net_value, write_choice, write_no_bomb, write_row, write_schupf
from lib import engine as e
from lib.features import AT_DRAGON, AT_GRAND, AT_WISH, FEATURES
from lib.human import FIELDS, SHARPNESS
from measure import load as load_net
from rate import JUDGE

KINDS = ("GRAND", "SCHUPF", "TICHU", "MOVE", "WISH", "DRAGON", "BOMB")
"""Arten von Entscheidungen wie in lib/play.py, zugleich die Namen der Tabellen."""

TITLES = ("großes Tichu", "Schupfen", "kleines Tichu", "Zug", "Wunsch", "Drache", "Bombe außer der Reihe")

GRAND, SCHUPF, TICHU, MOVE, WISH, DRAGON, BOMB = range(7)

MOST = 40
"""Höchstens so viele Möglichkeiten je Entscheidung: die gewählte und zufällige andere."""

WIDTH = max(len(table) for table in (rules.MOVE_RULES, rules.SCHUPF_RULES))
"""Platz für die Regeln der längsten Tabelle."""

PART = 250
"""Runden je Teil."""


@njit(cache=True)
def _add_binary(rows, first, sizes, count, chosen, f):
    """Schreibt eine Entscheidung zwischen f und nichts (0 Punkte); die gewählte Möglichkeit zuerst."""
    rows[first:first + 2] = 0
    rows[first + (0 if chosen else 1), :len(f)] = f
    sizes[count] = 2
    return first + 2, count + 1


@njit(cache=True)
def _judge(values, chosen, hits):
    """
    Zählt eine Entscheidung wie rate_choices() in rate.py.

    :param values: Bewertung des Menschenkenners je Möglichkeit, -unendlich = nicht möglich.
    :param chosen: Nummer der gewählten Möglichkeit.
    :param hits: [Summe der Gewichte, davon nicht üblich gewählt].
    """
    chances = np.exp((values - values.max()) * SHARPNESS)
    unity = 0.0
    for i in range(len(values)):
        if chances[i] > 0:
            unity = max(unity, chances[np.abs(values - values[i]) < 1e-5].sum())
    weight = max(0.0, 2 * unity / chances.sum() - 1)
    hits[0] += weight
    hits[1] += weight * (values.max() - values[chosen] > 1e-5)


@njit(cache=True)
def _judge_schupf(judge, s, player, cards, hits):
    """Schupfen Karte für Karte; cards = Karten, die der Agent gewählt hat."""
    hand, x = s[e.HANDS + player], np.empty(FEATURES, np.uint8)
    for step in v2.SCHUPF_ORDER:
        values = np.full(56, -np.inf)
        for card in range(56):
            if s[e.HANDS + player] & e.bit(card):
                write_schupf(x, s, player, step, card)
                values[card] = net_value(judge, x)
        _judge(values, cards[step], hits)
        s[e.HANDS + player] &= ~e.bit(cards[step])
        s[e.GIVEN + 3 * player + step] = cards[step]
    s[e.HANDS + player] = hand
    s[e.GIVEN + 3 * player:e.GIVEN + 3 * player + 3] = -1


@njit(cache=True)
def _look_bombs(work, s, thrower, cards, good, kind, rows, first, sizes, count, judge, hits):
    """Bomben außer der Reihe: thrower wirft cards (-1 = niemand), die anderen verzichten."""
    f, x = np.empty(len(v2.BOMB_POINTS)), np.empty(FEATURES, np.uint8)
    for p in range(4):
        throws = p == thrower
        if not good[p] or s[e.TYPE] == e.PASS or e.is_round_decided(s) or not e.has_bomb(s[e.HANDS + p]):
            continue
        if not throws and (thrower >= 0 or (p == s[e.TURN] and s[e.PHASE] == e.PLAY)):
            continue
        weakest = np.int64(0)
        for i in range(e.build_combinations(work, s[e.HANDS + p])):
            if work[0][i, 1] != e.BOMB:
                break
            if e.is_playable(s, work[0][i, 0], np.int64(e.BOMB), work[0][i, 2], work[0][i, 3]):
                weakest = work[0][i, 0]
        if not weakest:
            continue
        if kind == BOMB:
            v2.bomb_rules(s, p, cards if throws else weakest, f)
            first, count = _add_binary(rows, first, sizes, count, throws, f)
        if kind < 0:
            thrown = np.int64(v1.decide_bomb(work, s, p)[0]), np.int64(v2.decide_bomb(work, s, p)[0])
            n = e.build_combinations(work, s[e.HANDS + p])
            values = np.full(n + 1, -np.inf)
            write_no_bomb(x, s, p)
            values[0] = net_value(judge, x)
            chosen = np.zeros(2, np.int64)
            for i in range(n):
                if work[0][i, 1] != e.BOMB:
                    break
                if e.is_playable(s, work[0][i, 0], work[0][i, 1], work[0][i, 2], work[0][i, 3]):
                    write_row(x, s, p, work[0], i)
                    values[i + 1] = net_value(judge, x)
                    for k in range(2):
                        if thrown[k] == work[0][i, 0]:
                            chosen[k] = i + 1
            for k in range(2):
                _judge(values, chosen[k], hits[BOMB, k])
    return first, count


@njit(cache=True)
def _look_dragon(s, recipient, good, kind, rows, first, sizes, count, judge, hits):
    """Drachen-Stich verschenken."""
    player = s[e.TURN]
    if (recipient - player) % 2 == 0 or recipient < 0:
        return first, count, False
    if good[player] and not e.is_round_decided(s):
        if kind == DRAGON:
            f = np.empty(len(v2.DRAGON_POINTS))
            for k, target in enumerate((recipient, (recipient + 2) % 4)):
                v2.dragon_rules(s, player, target, f)
                rows[first + k] = 0
                rows[first + k, :len(f)] = f
            sizes[count] = 2
            first, count = first + 2, count + 1
        if kind < 0:
            x, values = np.empty(FEATURES, np.uint8), np.empty(2)
            for side in range(2):
                write_choice(x, s, player, AT_DRAGON + side)
                values[side] = net_value(judge, x)
            _judge(values, (v1.decide_dragon(s, player) - player) % 4 // 2, hits[DRAGON, 0])
            _judge(values, (v2.decide_dragon(s, player) - player) % 4 // 2, hits[DRAGON, 1])
    e.take_trick(s, recipient)
    return first, count, True


@njit(cache=True)
def _look_move(work, n, can_pass, s, player, index, kind, rows, first, sizes, count, judge, hits):
    """Zug: index = Nummer der gespielten Kombination, -1 = gepasst."""
    out, values, marks = work[0], work[4], work[5]
    if kind == MOVE:
        hand, zero, f = s[e.HANDS + player], np.int64(0), np.empty(len(v2.MOVE_POINTS))
        strong = v2.find_strong(s, player)
        v2.plan_moves(work, n, hand, strong)
        plan, k, others = v2.plan_hand(hand, strong), 1, marks[:n].sum() + can_pass - 1
        for i in range(-1 if can_pass else 0, n):
            if i >= 0 and not marks[i]:
                continue
            if i != index:
                # Von vielen anderen eine zufällige Auswahl
                take = np.random.randint(0, others) < MOST - k
                others -= 1
                if not take:
                    continue
            if i < 0:
                v2.move_rules(s, player, zero, zero, zero, zero, plan, plan, f)
            else:
                v2.move_rules(s, player, out[i, 0], out[i, 1], out[i, 2], out[i, 3], plan,
                              (np.int64(values[i, 0]), np.int64(values[i, 1])), f)
            place = first if i == index else first + k
            rows[place] = 0
            rows[place, :len(f)] = f
            k += i != index
        sizes[count] = k
        return first + k, count + 1
    x, values = np.empty(FEATURES, np.uint8), np.full(n + 1, -np.inf)
    for i in range(-1 if can_pass else 0, n):
        if i < 0 or marks[i]:
            write_row(x, s, player, out, i)
            values[i + 1] = net_value(judge, x)
    _judge(values, v1.play(work, s, player) + 1, hits[MOVE, 0])
    _judge(values, v2.play(work, s, player) + 1, hits[MOVE, 1])
    n = e.build_combinations(work, s[e.HANDS + player])
    e.mark_playable(work, n, s)
    return first, count


@njit(cache=True)
def _judge_tichu(work, s, player, cards, judge, hits):
    """Kleines Tichu: derselbe Zug (cards) mit und ohne Ansage."""
    one, two = v1.decide_tichu(work, s, player), v2.decide_tichu(s, player)
    x, values = np.empty(FEATURES, np.uint8), np.empty(2)
    for i in range(e.build_combinations(work, s[e.HANDS + player])):
        if work[0][i, 0] == cards:
            for k in range(2):
                s[e.ANNOUNCED + player] = k
                write_row(x, s, player, work[0], i)
                values[k] = net_value(judge, x)
            s[e.ANNOUNCED + player] = 0
            _judge(values, int(one), hits[0])
            _judge(values, int(two), hits[1])
            break


@njit(cache=True, nogil=True)
def walk(kind, seed, judge, decks, given, announced, wishes, dragons, good, scores, totals, lengths, moves):
    """
    Spielt Runden nach und sieht sich die Entscheidungen der Vorbilder an.

    :param kind: Art der Entscheidung, deren Regeln gesammelt werden; -1 = stattdessen beide Agenten prüfen.
    :param judge: Der Menschenkenner.
    :return: Regeln je Möglichkeit (die gewählte zuerst), Zahl der Möglichkeiten je Entscheidung, je Art der Entscheidung
             und Agent [Summe der Gewichte, davon nicht üblich gewählt].
    """
    np.random.seed(seed)
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    rows = np.empty((len(scores) * (1200 if kind == MOVE else 500 if kind == SCHUPF else 60) + 5000 if kind >= 0 else 1, WIDTH), np.float32)
    sizes, hits = np.empty(len(scores) * 100 + 100, np.int64), np.zeros((7, 2, 2))
    f, x, pair = np.empty(WIDTH), np.empty(FEATURES, np.uint8), np.empty(2)
    first = count = position = 0
    for r in range(len(scores)):
        end = position + lengths[r]
        s[e.TOTAL], s[e.TOTAL + 1] = totals[r]
        e.start_round(s, decks[r])
        for p in range(4):
            yes = announced[r, p] == -2
            if good[r, p] and not s[e.ANNOUNCED + (p + 2) % 4]:
                if kind == GRAND:
                    v2.grand_rules(s, p, f[:len(v2.GRAND_POINTS)])
                    first, count = _add_binary(rows, first, sizes, count, yes, f[:len(v2.GRAND_POINTS)])
                if kind < 0:
                    for k in range(2):
                        s[e.ANNOUNCED + p] = 2 * k
                        write_choice(x, s, p, AT_GRAND)
                        pair[k] = net_value(judge, x)
                    s[e.ANNOUNCED + p] = 0
                    _judge(pair, int(v1.decide_grand(work, s, p)), hits[GRAND, 0])
                    _judge(pair, int(v2.decide_grand(s, p)), hits[GRAND, 1])
            e.decide_grand(s, p, yes)
        for p in range(4):
            cards = given[r, 3 * p:3 * p + 3]
            if good[r, p] and kind == SCHUPF:
                hand, g = s[e.HANDS + p], f[:len(v2.SCHUPF_POINTS)]
                for step in v2.SCHUPF_ORDER:
                    plan, k = v2.plan_hand(s[e.HANDS + p], v2.START), 1
                    for card in range(56):
                        if s[e.HANDS + p] & e.bit(card):
                            v2.schupf_rules(s, p, step, card, plan, g)
                            place = first if card == cards[step] else first + k
                            rows[place] = 0
                            rows[place, :len(g)] = g
                            k += card != cards[step]
                    sizes[count] = k
                    first, count = first + k, count + 1
                    s[e.HANDS + p] &= ~e.bit(cards[step])
                    s[e.GIVEN + 3 * p + step] = cards[step]
                s[e.HANDS + p] = hand
                s[e.GIVEN + 3 * p:e.GIVEN + 3 * p + 3] = -1
            if good[r, p] and kind < 0:
                _judge_schupf(judge, s, p, np.array(v1.decide_schupf(work, s, p)), hits[SCHUPF, 0])
                _judge_schupf(judge, s, p, np.array(v2.decide_schupf(s, p)), hits[SCHUPF, 1])
            e.give_cards(s, p, np.int64(cards[0]), np.int64(cards[1]), np.int64(cards[2]))

        ok, number = True, 0
        while ok and position < end:
            player, size = np.int64(moves[position] & 3), np.int64(moves[position] >> 2)
            cards = np.int64(0)
            for k in range(size):
                cards |= e.bit(moves[position + 1 + k])
            position += 1 + size
            n, index = e.build_combinations(work, s[e.HANDS + player]), -1
            out = work[0]
            for i in range(n):
                if out[i, 0] == cards:
                    index = i
                    break
            if cards and index < 0:
                break
            row = out[index].copy() if cards else np.zeros(4, np.int64)
            out_of_turn = cards != 0 and row[1] == e.BOMB and (player != s[e.TURN] or s[e.PHASE] == e.DRAGON)
            if kind == BOMB or kind < 0:
                first, count = _look_bombs(work, s, player if out_of_turn else -1, row[0], good[r], kind, rows, first, sizes, count, judge, hits)
            while not out_of_turn and s[e.PHASE] in (e.TAKE, e.DRAGON):
                if s[e.PHASE] == e.TAKE:
                    e.take_trick(s, s[e.TURN])
                else:
                    first, count, ok = _look_dragon(s, np.int64(dragons[r]), good[r], kind, rows, first, sizes, count, judge, hits)
                    if not ok:
                        break
            if not ok or s[e.PHASE] == e.OVER:
                break
            for p in range(4):
                if announced[r, p] == number and p != player:
                    s[e.ANNOUNCED + p] = 1
            if not out_of_turn:
                if s[e.PHASE] != e.PLAY or s[e.TURN] != player:
                    break
                yes = announced[r, player] == number
                if good[r, player] and cards and v2.can_announce(s, player):
                    if kind == TICHU:
                        g = f[:len(v2.TICHU_POINTS)]
                        v2.tichu_rules(s, player, g)
                        first, count = _add_binary(rows, first, sizes, count, yes, g)
                    if kind < 0:
                        _judge_tichu(work, s, player, cards, judge, hits[TICHU])
                if yes:
                    s[e.ANNOUNCED + player] = 1
                n = e.build_combinations(work, s[e.HANDS + player])
                options, can_pass = e.mark_playable(work, n, s)
                if (index >= 0 and not work[5][index]) or (index < 0 and not can_pass):
                    break
                if good[r, player] and options + can_pass > 1 and (kind == MOVE or kind < 0):
                    first, count = _look_move(work, n, can_pass, s, player, index, kind, rows, first, sizes, count, judge, hits)
            e.play_cards(s, player, row[0], row[1], row[2], row[3])
            if s[e.PHASE] == e.WISH:
                wish = np.int64(wishes[r])
                if good[r, player] and wish >= 2:
                    if kind == WISH:
                        g, k = f[:len(v2.WISH_POINTS)], 1
                        for rank in range(2, 15):
                            v2.wish_rules(s, player, rank, g)
                            place = first if rank == wish else first + k
                            rows[place] = 0
                            rows[place, :len(g)] = g
                            k += rank != wish
                        sizes[count] = 13
                        first, count = first + 13, count + 1
                    if kind < 0:
                        values = np.empty(13)
                        for rank in range(2, 15):
                            s[e.WISHED] = rank
                            write_choice(x, s, player, AT_WISH)
                            values[rank - 2] = net_value(judge, x)
                        s[e.WISHED] = 0
                        _judge(values, v1.decide_wish(s, player) - 2, hits[WISH, 0])
                        _judge(values, v2.decide_wish(s, player) - 2, hits[WISH, 1])
                e.make_wish(s, wish)
            number += 1
        if ok and s[e.PHASE] == e.DRAGON:
            _look_dragon(s, np.int64(dragons[r]), good[r], kind, rows, first, sizes, count, judge, hits)
        position = end
    return rows[:first].copy(), sizes[:count].copy(), hits


def load(name: str, rounds: int) -> list:
    """Runden aus einer Datei in data/training/, in Teilen zu PART: die Parameter für walk() ab decks."""
    with np.load(Path(config.DATA_PATH, "training", name)) as file:
        data = {field: file[field] for field in (*FIELDS, "moves")}
    ends = np.concatenate([[0], np.cumsum(data["lengths"], dtype=np.int64)])
    return [(*(data[field][a:a + PART] for field in FIELDS), data["moves"][ends[a]:ends[min(a + PART, len(ends) - 1)]])
            for a in range(0, min(rounds, len(ends) - 1), PART)]


def fit(rows: np.ndarray, sizes: np.ndarray, count: int) -> np.ndarray:
    """
    Sucht die Punkte, mit denen die Wahl der Menschen am wahrscheinlichsten ist.

    :param rows: Regeln je Möglichkeit, je Entscheidung zuerst die gewählte.
    :param sizes: Zahl der Möglichkeiten je Entscheidung.
    :param count: Zahl der Regeln.
    """
    x = torch.from_numpy(rows[:, :count])
    grid = torch.arange(int(sizes.max()))[None, :] < torch.from_numpy(sizes)[:, None]
    points = torch.zeros(count, requires_grad=True)
    optimizer = torch.optim.LBFGS([points], max_iter=300, line_search_fn="strong_wolfe")

    def loss():
        optimizer.zero_grad()
        table = torch.full(grid.shape, -torch.inf).masked_scatter(grid, x @ points)
        # Die kleine Strafe hält Regeln, die fast nie vorkommen, nahe null.
        value = -torch.log_softmax(table, 1)[:, 0].mean() + 1e-5 * points.square().sum()
        value.backward()
        return value

    optimizer.step(loss)
    return points.detach().numpy()


def write(kind: str, points: np.ndarray) -> None:
    """Trägt die Punkte in die Tabelle ein."""
    file = Path(rules.__file__)
    text = file.read_text(encoding="utf-8")
    start = text.index(f"{kind}_RULES = {{")
    end = text.index("\n}", start)
    values = iter(points)
    table = re.sub(r'", -?[\d.]+\),', lambda _: f'", {next(values):.2f}),', text[start:end])
    file.write_text(text[:start] + table + text[end:], encoding="utf-8", newline="\n")


def clear_cache() -> None:
    """Löscht übersetzten Code von Numba; sonst rechnen die Agenten mit den alten Punkten weiter."""
    for file in Path(__file__).parent.rglob("*.nbi"):
        file.unlink()


def main() -> None:
    """
    Bestimmt die Punkte oder prüft beide Agenten.
    """
    parser = argparse.ArgumentParser(description="Punkte des heuristik-v2 bestimmen")
    parser.add_argument("--rounds", type=int, default=8000)
    parser.add_argument("--workers", type=int, default=4, help="Threads")
    parser.add_argument("--check", action="store_true", help="nur prüfen")
    parser.add_argument("--kinds", nargs="*", default=KINDS, help="nur diese Tabellen")
    args = parser.parse_args()
    torch.set_num_threads(args.workers)
    judge = load_net(JUDGE)[0]
    with ThreadPoolExecutor(args.workers) as pool:
        if args.check:
            parts = load("bsw-sample-check.npz", 10 ** 9)
            hits = sum(job.result()[2] for job in [pool.submit(walk, -1, i, judge, *part) for i, part in enumerate(parts)])
            print(f"{'Fehler (0 = menschlich)':24} {'v1':>7} {'v2':>7}")
            for title, sums in zip((*TITLES, "alle"), (*hits, hits.sum(0))):
                print(f"{title:24} {sums[0, 1] / sums[0, 0]:7.3f} {sums[1, 1] / sums[1, 0]:7.3f}")
            return
        for number, kind in enumerate(KINDS):
            if kind in args.kinds:
                # Züge gibt es viele, die anderen Entscheidungen sind selten
                parts = load("bsw-sample-v3.npz", args.rounds if kind == "MOVE" else 5 * args.rounds)
                found = [job.result() for job in [pool.submit(walk, number, i, judge, *part) for i, part in enumerate(parts)]]
                rows, sizes = (np.concatenate([part[i] for part in found]) for i in range(2))
                points = fit(rows, sizes, len(getattr(rules, f"{kind}_RULES")))
                write(kind, points)
                print(f"{TITLES[number]}: {len(sizes)} Entscheidungen", flush=True)
        clear_cache()


if __name__ == "__main__":
    main()
