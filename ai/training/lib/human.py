"""
Spielt Partien der Brettspielwelt (prepare.py) nach und liefert jede Entscheidung mit allen Möglichkeiten.
"""

import random
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import torch
from numba import njit

import config
from agents.net_agent import SCHUPF_ORDER, write_choice, write_no_bomb, write_row, write_schupf
from lib import engine as e
from lib.features import AT_DRAGON, AT_GRAND, AT_WISH, FEATURES
from lib.criteria import (BOMBS, DRAGONS, GRANDS, MORE_MOVES, SCHUPF_NUMBERS, SCHUPFS, TEXTS, TICHU_NUMBERS, WISHES, count_moves,
                          look_bomb, look_dragon, look_grand, look_schupf, look_tichu, look_wish, note)

FIELDS = ("decks", "given", "announced", "wish", "dragon", "good", "score", "totals", "lengths")
"""Felder je Runde in bsw-sample-v3.npz."""

SHARE = 250
"""Runden je Teil beim Nachspielen."""

HOLD_BACK = 1500
"""So viele Runden am Ende dienen nur zum Prüfen."""

SHARPNESS = 10.0
"""Um 1/SHARPNESS (x 100 Punkte) besser bewertet heißt: e-mal so wahrscheinlich gewählt."""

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


@njit(cache=True)
def _present(seen, before):
    """Bitmuster der Kriterien, die seit dem letzten Aufruf dazugekommen sind."""
    result = 0
    for k in range(len(seen)):
        if seen[k, 0] != before[k]:
            result |= 1 << k
            before[k] = seen[k, 0]
    return result


@njit(cache=True)
def _no_bomb(work, s, p, xs, row, seen):
    """
    Schreibt nach xs, dass der Spieler außer der Reihe keine Bombe wirft, dahinter seine spielbaren Bomben.

    :return: Zahl der Möglichkeiten, 0 = er hat keine passende Bombe.
    """
    if not e.has_bomb(s[e.HANDS + p]):
        return 0
    options, out = 1, work[0]
    for i in range(e.build_combinations(work, s[e.HANDS + p])):
        if out[i, 1] != e.BOMB or options == MOST:
            break
        if e.is_playable(s, out[i, 0], out[i, 1], out[i, 2], out[i, 3]):
            write_row(xs[row + options], s, p, out, i)
            options += 1
    if options == 1:
        return 0
    write_no_bomb(xs[row], s, p)
    for k in range(MORE_MOVES - BOMBS):
        note(seen, BOMBS + k, look_bomb(k, s, p, np.int64(0)))
    return options


@njit(cache=True, nogil=True)
def replay(seed, decks, given, announced, wishes, dragons, good, scores, totals, lengths, moves, seen, states):
    """
    Spielt Runden nach; die Felder stammen aus prepare.py, moves beginnt mit der ersten Runde.

    :param seen: Zählt mit, wie oft die Spieler bei den Kriterien aus lib/criteria.py etwas Unübliches tun.
    :param states: Ist es nicht leer, kommt je Entscheidung des Spielers am Zug der Spielstand hinein [Entscheidung, e.SIZE + 1], dahinter 1;
                   bei allen anderen Entscheidungen bleibt dort 0.
    :return: Merkmale aller Möglichkeiten (je Entscheidung zuerst die gewählte), Zahl der Möglichkeiten je Entscheidung,
             Rundenergebnis / 100 aus Sicht des Spielers, Bitmuster der Kriterien, Zahl der verworfenen Runden.
    """
    np.random.seed(seed)
    rounds = len(scores)
    work, other, s = e.new_workspace(), e.new_workspace(), np.zeros(e.SIZE, np.int64)
    xs, limit = np.empty((rounds * 350 + 20000, FEATURES), np.uint8), rounds * 100 + 1000
    sizes, ys, kinds = np.empty(limit, np.int64), np.empty(limit, np.float32), np.empty(limit, np.int64)
    before = seen[:, 0].copy()
    row = count = position = failed = 0
    for r in range(rounds):
        first_row, first_count, end = row, count, position + lengths[r]
        if row + 9000 > len(xs) or count + 1000 > limit:
            break
        s[e.TOTAL], s[e.TOTAL + 1] = totals[r]
        e.start_round(s, decks[r])
        result = scores[r] / 100
        for p in range(4):
            if good[r, p]:
                yes = announced[r, p] == -2
                for k in range(SCHUPFS - GRANDS):
                    note(seen, GRANDS + k, look_grand(k, s, p, yes))
                for k in range(2):
                    s[e.ANNOUNCED + p] = 2 * k
                    write_choice(xs[row + (k != yes)], s, p, AT_GRAND)
                s[e.ANNOUNCED + p] = 0
                sizes[count], ys[count], kinds[count] = 2, result if p % 2 == 0 else -result, _present(seen, before)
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
                    for k, number in enumerate(SCHUPF_NUMBERS):
                        note(seen, number, look_schupf(k, s, p, step, given[r, 3 * p + step]))
                    for card in range(56):
                        if s[e.HANDS + p] & e.bit(card):
                            write_schupf(xs[row + options], s, p, step, card)
                            if card == given[r, 3 * p + step]:
                                chosen = options
                            options += 1
                    s[e.HANDS + p] &= ~e.bit(given[r, 3 * p + step])
                    s[e.GIVEN + 3 * p + step] = given[r, 3 * p + step]
                    sizes[count], ys[count], kinds[count] = _keep(xs, row, options, chosen), result if p % 2 == 0 else -result, _present(seen, before)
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
            if s[e.TYPE] != e.PASS and not e.is_round_decided(s) and not (is_bomb and player != s[e.TURN]):
                # Wer eine Bombe hat und sie jetzt nicht außer der Reihe wirft
                for p in range(4):
                    if good[r, p] and (p != s[e.TURN] or s[e.PHASE] == e.DRAGON):
                        options = _no_bomb(other, s, p, xs, row, seen)
                        if options:
                            result_p = result if p % 2 == 0 else -result
                            sizes[count], ys[count], kinds[count] = options, result_p, _present(seen, before)
                            row, count = row + options, count + 1
            # Bombe auf den gewonnenen Stich oder abräumen
            while s[e.PHASE] in (e.TAKE, e.DRAGON) and not (is_bomb and player != s[e.TURN]):
                if s[e.PHASE] == e.TAKE:
                    e.take_trick(s, s[e.TURN])
                else:
                    ok = _give_dragon(s, dragons[r], good[r], xs, row, seen)
                    if not ok:
                        break
                    if good[r, s[e.OWNER]] and s[e.PHASE] != e.OVER:
                        sizes[count], ys[count], kinds[count] = 2, result if s[e.OWNER] % 2 == 0 else -result, _present(seen, before)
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
                    count_moves(work, n, can_pass, s, player, index, seen)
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
                    if len(states):
                        states[count, :e.SIZE], states[count, e.SIZE] = s, 1
                    sizes[count], ys[count], kinds[count] = kept, result if player % 2 == 0 else -result, _present(seen, before)
                    row, count = row + kept, count + 1
                announce = s[e.ANNOUNCED + player]
                if (good[r, player] and index >= 0 and s[e.FINISHED] == 0 and announce < 2
                        and e.count_cards(s[e.HANDS + player]) == 14):
                    for k, number in enumerate(TICHU_NUMBERS):
                        note(seen, number, look_tichu(k, s, player, announce == 1))
                if (good[r, player] and index >= 0 and s[e.FINISHED] == 0
                        and e.count_cards(s[e.HANDS + player]) == 14
                        and (announce == 0 or announced[r, player] == turn_number)):
                    # Derselbe Zug mit und ohne kleines Tichu
                    write_row(xs[row], s, player, out, index)
                    s[e.ANNOUNCED + player] = 1 - announce
                    write_row(xs[row + 1], s, player, out, index)
                    if len(states):
                        s[e.ANNOUNCED + player] = 0
                        states[count, :e.SIZE], states[count, e.SIZE] = s, 1
                    s[e.ANNOUNCED + player] = announce
                    sizes[count], ys[count], kinds[count] = 2, result if player % 2 == 0 else -result, _present(seen, before)
                    row, count = row + 2, count + 1
            else:
                if not is_bomb or s[e.TYPE] == e.PASS or not e.is_playable(
                        s, out[index, 0], out[index, 1], out[index, 2], out[index, 3]):
                    ok = False
                    break
                if good[r, player]:
                    write_row(xs[row], s, player, out, index)
                    write_no_bomb(xs[row + 1], s, player)
                    for k in range(MORE_MOVES - BOMBS):
                        note(seen, BOMBS + k, look_bomb(k, s, player, cards))
                    sizes[count], ys[count], kinds[count] = 2, result if player % 2 == 0 else -result, _present(seen, before)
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
                        note(seen, WISHES, look_wish(s, player, wish))
                        for i, rank in enumerate(range(2, 15)):
                            s[e.WISHED] = rank
                            write_choice(xs[row + i], s, player, AT_WISH)
                        s[e.WISHED] = 0
                        sizes[count], ys[count], kinds[count] = _keep(xs, row, 13, wish - 2), result if player % 2 == 0 else -result, _present(seen, before)
                        row, count = row + sizes[count], count + 1
                    e.make_wish(s, wish)
                else:
                    e.make_wish(s, 0)  # Auf der Brettspielwelt darf man auf den Wunsch verzichten.
            position += 1 + size
            turn_number += 1
        if ok and s[e.PHASE] == e.DRAGON:
            ok = _give_dragon(s, dragons[r], good[r], xs, row, seen)
        elif ok and s[e.PHASE] == e.TAKE:
            e.take_trick(s, s[e.TURN])
        if not ok or s[e.PHASE] != e.OVER or s[e.SCORE] - s[e.SCORE + 1] != scores[r]:
            if len(states):
                states[first_count:count, e.SIZE] = 0
            row, count = first_row, first_count
            failed += 1
        position = end
    return xs[:row].copy(), sizes[:count].copy(), ys[:count].copy(), kinds[:count].copy(), failed


@njit(cache=True)
def _give_dragon(s, recipient, good, xs, row, seen):
    """Verschenkt den Stich mit dem Drachen und schreibt vorher beide Möglichkeiten nach xs, die gewählte zuerst."""
    player = s[e.TURN]
    side = (recipient - player) % 4
    if side not in (1, 3):
        return False
    if good[player]:
        chosen = side // 2
        write_choice(xs[row], s, player, AT_DRAGON + chosen)
        write_choice(xs[row + 1], s, player, AT_DRAGON + 1 - chosen)
        if not e.is_round_decided(s):
            for k in range(BOMBS - DRAGONS):
                note(seen, DRAGONS + k, look_dragon(k, s, player, recipient))
    e.take_trick(s, recipient)
    return True


class HumanGames:
    """Entscheidungen guter Spieler aus bsw-sample-v3.npz als Lernbeispiele."""

    def __init__(self, pool: ThreadPoolExecutor, name: str = "bsw-sample-v3.npz"):
        """
        Lädt die Partien.

        :param pool: Threads zum Nachspielen.
        :param name: Datei in data/training/.
        """
        self.pool = pool
        with np.load(f"{config.DATA_PATH}/training/{name}") as file:
            self.data = {name: file[name] for name in (*FIELDS, "moves")}
        self.offsets = np.concatenate([[0], np.cumsum(self.data["lengths"], dtype=np.int64)])
        self.total = len(self.data["score"]) - HOLD_BACK
        self.test = self.load(range(self.total, self.total + HOLD_BACK, SHARE))

    def load(self, starts, cases: int = -1, share: float = 1.0) -> tuple:
        """
        Spielt Runden nach.

        :param starts: Erste Runde je Teil zu SHARE Runden.
        :param cases: Bitmuster der Kriterien, die alle bleiben sollen.
        :param share: Anteil der übrigen Entscheidungen, die bleiben.
        :return: Merkmale, Möglichkeiten je Entscheidung, Ergebnisse, Bitmuster der Kriterien.
        """
        parts = [job.result() for job in [self.pool.submit(self._part, a, cases, share) for a in starts]]
        return tuple(np.concatenate([part[i] for part in parts]) for i in range(4))

    def _part(self, a: int, cases: int, share: float) -> tuple:
        """Ein Teil für load()."""
        b = min(a + SHARE, len(self.data["score"]))
        xs, sizes, ys, kinds, _ = replay(random.getrandbits(31), *(self.data[name][a:b] for name in FIELDS),
                                         self.data["moves"][self.offsets[a]:self.offsets[b]],
                                         np.zeros((len(TEXTS), 2), np.int64), np.empty((0, 0), np.int64))
        if share < 1:
            keep = (kinds & cases != 0) | (np.random.default_rng().random(len(sizes)) < share)
            xs, sizes, ys, kinds = xs[np.repeat(keep, sizes)], sizes[keep], ys[keep], kinds[keep]
        return xs, sizes, ys, kinds

    def check(self, net) -> dict:
        """
        Prüft ein Netz mit den zurückgehaltenen Partien.

        :return: unseen = erklärter Anteil des Ergebnisses in %, agree = Anteil der Entscheidungen wie der Mensch in %.
        """
        guesses, results, hits = [], [], []
        with torch.no_grad():
            for xs, grid, ys in batches(self.test, 768, False):
                values = table(net, xs, grid)
                guesses.append(values[:, 0])
                results.append(ys)
                hits.append(values.argmax(1) == 0)
        guess, result = torch.cat(guesses).cpu(), torch.cat(results)
        return {"unseen": round(100 * (1 - float(((guess - result) ** 2).mean() / result.var())), 2),
                "agree": round(100 * float(torch.cat(hits).float().mean()), 2)}


def pick(data: tuple, starts: np.ndarray, index: np.ndarray) -> tuple:
    """
    Stellt einen Stapel zusammen.

    :param data: Entscheidungen aus HumanGames.load().
    :param starts: Erste Zeile je Entscheidung.
    :param index: Nummern der Entscheidungen.
    :return: Merkmale, Platz jeder Zeile in der Tabelle [Entscheidung, Möglichkeit], Ergebnisse.
    """
    xs, sizes, ys = data[:3]
    grid = np.arange(MOST)[None, :] < sizes[index][:, None]
    rows = (starts[index][:, None] + np.arange(MOST))[grid]
    return torch.from_numpy(xs[rows]), torch.from_numpy(grid), torch.from_numpy(ys[index])


def first_rows(sizes: np.ndarray) -> np.ndarray:
    """Erste Zeile je Entscheidung."""
    return np.concatenate([[0], np.cumsum(sizes)[:-1]])


def batches(data: tuple, size: int, shuffle: bool):
    """Zerlegt alle Entscheidungen in Stapel zu etwa size, siehe pick()."""
    starts, count = first_rows(data[1]), len(data[1])
    order = np.random.permutation(count) if shuffle else np.arange(count)
    for index in np.array_split(order, max(1, count // size)):
        yield pick(data, starts, index)


def mixed_batches(data: tuple, size: int, cases: list):
    """
    Liefert endlos Stapel: die Hälfte beliebige Entscheidungen, die andere aus den Kriterien, je Nennung gleich viele.

    :param cases: Nummern der Kriterien (lib/criteria.py), mehrfach genannte kommen entsprechend öfter vor; ohne sie sind alle Entscheidungen beliebig.
    """
    starts, groups = first_rows(data[1]), [np.flatnonzero(data[3] >> k & 1) for k in cases]
    groups = [group for group in groups if len(group)]
    while True:
        index = [np.random.randint(0, len(starts), size // 2 if groups else size)]
        index += [np.random.choice(group, size // 2 // len(groups)) for group in groups]
        yield pick(data, starts, np.concatenate(index))


def table(net, xs: torch.Tensor, grid: torch.Tensor) -> torch.Tensor:
    """Werte aller Möglichkeiten je Entscheidung, die gewählte zuerst; leere Plätze -unendlich."""
    values = net(xs)
    return torch.full(grid.shape, -torch.inf, device=values.device).masked_scatter(grid.to(values.device), values)


def imitation(values: torch.Tensor, weights: torch.Tensor | None = None) -> torch.Tensor:
    """
    Fehler beim Nachahmen: Die Wahl des Menschen soll höher bewertet sein als die anderen Möglichkeiten.

    :param weights: Wie viel jede Entscheidung zählt, None = alle gleich.
    """
    target = torch.zeros(len(values), dtype=torch.long, device=values.device)
    if weights is None:
        return torch.nn.functional.cross_entropy(values * SHARPNESS, target)
    return (torch.nn.functional.cross_entropy(values * SHARPNESS, target, reduction="none") * weights.to(values.device)).mean()


def unity(values: torch.Tensor) -> torch.Tensor:
    """
    Wie einig sich gute Spieler bei jeder Entscheidung sind: 1 = alle wählen dasselbe, 0 = höchstens die Hälfte.

    :param values: Tabelle aus table() mit einem Netz, das nur die Wahl der Menschen gelernt hat (pretrain.py --choice).
    """
    chances = torch.softmax(values * SHARPNESS, 1)
    # Gleichwertige Möglichkeiten, etwa zwei Karten desselben Rangs, zählen zusammen; sonst sähen sie wie Uneinigkeit aus.
    same = (values[:, :, None] - values[:, None, :]).abs() < 1e-5
    return (2 * (same * chances[:, None, :]).sum(2).max(1).values - 1).clamp(min=0)
