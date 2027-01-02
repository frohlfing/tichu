"""
Zählt versäumte Tichus: Ein Spieler wird als Erster fertig, ohne dass er oder sein Partner Tichu angesagt hat. Ob das ein
Versäumnis war oder Glück, entscheidet das Blatt: Die Karten der anderen werden neu gemischt, und die KI am Tisch spielt die
Runde mit Ansage zu Ende. Klar versäumt heißt, dass es dabei in mindestens 60 % der Fälle geklappt hätte. Jeder Agent spielt
gegen sich selbst; zum Vergleich dienen gute Spieler der Brettspielwelt. Schreibt data/training/missed.json, zu sehen auf
public/dev/report/training.php.

Aufruf: python ai/training/missed.py <Name...> [--rounds 1000000] [--deals 2400] [--workers 8]
        Name: Läufe oder Agenten aus measure.py, menschen = gute Spieler der Brettspielwelt
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from numba import njit

import config
from lib import engine as e
from lib.features import FEATURES
from lib.play import finish_round, play_round
from measure import AGENTS, as_second, load, load_any, mean_error

JUDGE = "nnet-290k-v7b"
"""Die KI, die bis zum 29.12.2026 am Tisch war; sie spielt die neu gemischten Runden zu Ende. Alle Agenten werden mit derselben geprüft."""

HUMANS = "menschen"
"""Name für die guten Spieler der Brettspielwelt."""

TRIES = 16
"""So oft wird neu gemischt, um zu entscheiden, ob es klar versäumt war, und noch einmal so oft für den Verlust."""

CLEAR = 0.6
"""Ab dieser Chance gilt ein Tichu als klar versäumt."""


@njit(cache=True)
def shuffle_others(base, p, pool, fixed):
    """Kopie des Spielstands, in der die Karten der anderen neu verteilt sind; fixed = Karte, die der Spieler ihnen gab."""
    s, mixed, k = base.copy(), np.random.permutation(pool), 0
    for q in range(4):
        if q != p:
            hand = fixed[q]
            for _ in range(14 - e.count_cards(fixed[q])):
                hand |= e.bit(mixed[k])
                k += 1
            s[e.HANDS + q] = hand
        if s[e.HANDS + q] & e.MAHJONG:
            s[e.TURN] = q
    return s


@njit(cache=True)
def check_hand(work, base, p, seats, nets):
    """
    Prüft, was eine Ansage gebracht hätte.

    :param base: Spielstand nach dem Schupfen.
    :param p: Der Spieler.
    :return: Anteil der geschafften Tichus im ersten Durchgang; Punkte mit minus ohne Ansage im zweiten.
    """
    xs, players, nobody = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), np.zeros(4, np.bool_)
    fixed, others = np.zeros(4, np.int64), np.int64(0)
    for k in range(3):
        fixed[(p + 1 + k) % 4] = e.bit(base[e.GIVEN + 3 * p + k])
    for q in range(4):
        if q != p:
            others |= base[e.HANDS + q] & ~fixed[q]
    pool = np.array([c for c in range(56) if others & e.bit(c)])
    team, success, gain = p % 2, 0, 0
    for i in range(2 * TRIES):
        s = shuffle_others(base, p, pool, fixed)
        announced = s.copy()
        announced[e.ANNOUNCED + p] = 1
        finish_round(work, announced, seats, nets, 0.0, nobody, xs, players, 0)
        if i < TRIES:
            success += announced[e.ORDER] == p
            continue
        finish_round(work, s, seats, nets, 0.0, nobody, xs, players, 0)
        if s[e.ANNOUNCED + p]:  # Hier hätte die KI selbst angesagt; das zählt nicht mit
            s[e.SCORE + team] -= 100 if s[e.ORDER] == p else -100
        gain += (announced[e.SCORE + team] - announced[e.SCORE + 1 - team]) - (s[e.SCORE + team] - s[e.SCORE + 1 - team])
    return success / TRIES, gain / TRIES


@njit(cache=True)
def after_schupf(deck, grand, given):
    """Spielstand nach dem Schupfen; grand = großes Tichu je Spieler, given = [an rechts, an Partner, an links] je Spieler."""
    s = np.zeros(e.SIZE, np.int64)
    e.start_round(s, deck)
    for p in range(4):
        e.decide_grand(s, p, grand[p])
    for p in range(4):
        e.give_cards(s, p, given[3 * p], given[3 * p + 1], given[3 * p + 2])
    return s


@njit(cache=True, nogil=True)
def watch_agent(rounds, seed, seats, judge, nets):
    """
    Lässt einen Agenten gegen sich selbst spielen.

    :param seats: Agent je Platz und Art der Entscheidung, judge ebenso für die neu gemischten Runden.
    :return: [Runden, Ansagen, davon geschafft, Erster ohne Ansage]; je Erstem ohne Ansage Chance und Verlust.
    """
    np.random.seed(seed)
    work, s, nobody = e.new_workspace(), np.zeros(e.SIZE, np.int64), np.zeros(4, np.bool_)
    xs, players = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64)
    counts, cases, n = np.zeros(4), np.empty((rounds, 2)), 0
    for _ in range(rounds):
        deck = np.random.permutation(56)
        play_round(work, s, deck, seats, nets, 0.0, nobody, xs, players, 0)
        first, levels = s[e.ORDER], s[e.ANNOUNCED:e.ANNOUNCED + 4]
        counts[0] += 1
        counts[1] += np.sum(levels > 0)
        counts[2] += levels[first] > 0
        if not levels[first] and not levels[(first + 2) % 4]:
            base = after_schupf(deck, levels == 2, s[e.GIVEN:e.GIVEN + 12])
            cases[n] = check_hand(work, base, first, judge, nets)
            n += 1
    counts[3] = n
    return counts, cases[:n]


@njit(cache=True, nogil=True)
def watch_humans(seed, decks, given, announced, good, lengths, moves, judge, nets):
    """Wie watch_agent() für Runden der Brettspielwelt (Felder aus prepare.py); gezählt werden nur gute Spieler."""
    np.random.seed(seed)
    work, counts, cases, n, position = e.new_workspace(), np.zeros(4), np.empty((len(decks), 2)), 0, 0
    for r in range(len(decks)):
        end, left, first = position + lengths[r], np.full(4, 14), -1
        while position < end:
            p, size = moves[position] & 3, moves[position] >> 2
            left[p] -= size
            position += 1 + size
            if not left[p] and first < 0:
                first = p
        levels = announced[r] > -3
        for p in range(4):
            if good[r, p]:
                counts[0] += 0.25
                counts[1] += levels[p]
                counts[2] += levels[p] and first == p
        if first >= 0 and good[r, first] and not levels[first] and not levels[(first + 2) % 4]:
            base = after_schupf(decks[r], announced[r] == -2, given[r])
            cases[n] = check_hand(work, base, first, judge, nets)
            n += 1
    counts[3] = n
    return counts, cases[:n]


def summarize(parts: list) -> dict:
    """
    Fasst die Teile aller Threads zusammen.

    :return: Je 100 Runden announced, first (Erster ohne Ansage) und missed (davon klar versäumt), je [Wert, Standardfehler];
             made = geschaffte Ansagen in Prozent, loss = Punkte je klar versäumtem Tichu.
    """
    rounds, announced, made, first = sum(counts for counts, _ in parts)
    cases = np.concatenate([cases for _, cases in parts])
    clear = cases[:, 0] >= CLEAR

    def often(count):
        return [round(float(100 * count / rounds), 1), round(float(100 * count ** 0.5 / rounds), 1)]

    return {"announced": often(announced), "made": round(float(100 * made / announced), 1) if announced else None,
            "first": often(first), "missed": often(clear.sum()), "loss": mean_error(cases[clear, 1])}


def main() -> None:
    """
    Misst die Agenten nacheinander und speichert jedes Ergebnis sofort.
    """
    parser = argparse.ArgumentParser(description="Versäumte Tichus zählen")
    parser.add_argument("names", nargs="+", help="Läufe, Agenten oder " + HUMANS)
    parser.add_argument("--rounds", type=int, help="älterer Stand der Läufe: höchstens so viele gelernte Runden")
    parser.add_argument("--deals", type=int, default=2400, help="Runden je Agent")
    parser.add_argument("--workers", type=int, default=8, help="Threads")
    args = parser.parse_args()
    training, count = Path(config.DATA_PATH, "training"), args.workers
    judge_net, row = load(JUDGE)
    judge = np.stack([as_second(row)] * 4)
    with ThreadPoolExecutor(count) as pool:
        for name in args.names:
            rounds = None if name in AGENTS or name == HUMANS else args.rounds
            if name == HUMANS:
                data = np.load(training / "bsw-sample-check.npz")
                lengths, limits = data["lengths"], np.linspace(0, len(data["lengths"]), count + 1).astype(int)
                starts, moves = np.concatenate([[0], np.cumsum(lengths)]), data["moves"].astype(np.int64)
                fields = [data[key].astype(np.int64) for key in ("decks", "given", "announced")] + [data["good"], lengths]
                jobs = [pool.submit(watch_humans, a, *(field[a:b] for field in fields), moves[starts[a]:starts[b]], judge,
                                    (judge_net, judge_net)) for a, b in zip(limits, limits[1:])]
            else:
                net, row = load_any(name, rounds)
                jobs = [pool.submit(watch_agent, args.deals // count, seed, np.stack([row] * 4), judge,
                                    (net or judge_net, judge_net)) for seed in range(count)]
            result = {"name": name, "rounds": rounds} | summarize([job.result() for job in jobs])
            print(result, flush=True)
            file = training / "missed.json"
            old = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
            others = [entry for entry in old if (entry["name"], entry["rounds"]) != (name, rounds)]
            file.write_text(json.dumps([*others, result], ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
