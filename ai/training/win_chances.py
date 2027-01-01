"""
Berechnet für jeden Stand der Partie die Chance, sie zu gewinnen, wenn beide Teams gleich gut spielen:
data/training/win_chances.npz. Damit lernt das Netz auf gewonnene Partien statt auf Punkte (docs/NNet.md).

1. Ein Netz spielt viele Runden gegen sich selbst. Das ergibt, wie oft welches Rundenergebnis vorkommt.
2. Die Chance bei einem Stand ist der Mittelwert der Chancen bei allen Ständen, die nach der nächsten Runde möglich sind.
   Das wird so lange wiederholt, bis sich nichts mehr ändert.

Aufruf: python ai/training/win_chances.py <Netz> [--rounds 60000] [--workers 6]
"""

import argparse
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from numba import njit, prange

import config
from lib import engine as e
from lib.features import FEATURES
from lib.play import make_seats, play_round, win_chance
from measure import load as load_net
from measure import load as load_net

FILE = Path(config.DATA_PATH, "training", "win_chances.npz")
"""Die Tabellen: chances = Gewinnchance, stretch = Streckung; [(eigene Punkte + 1000) / 5, (Punkte der Gegner + 1000) / 5]."""


@njit(cache=True, nogil=True)
def play_scores(rounds, seed, nets, row):
    """Rundenergebnisse [Team 0, Team 1] im Selbstspiel beim Stand 0:0."""
    np.random.seed(seed)
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    xs, players, nobody = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), np.zeros(4, np.bool_)
    scores = np.empty((rounds, 2), np.int64)
    for i in range(rounds):
        play_round(work, s, np.random.permutation(56), make_seats(0, row, row, row), nets, 0.0, nobody, xs, players, 0)
        scores[i] = s[e.SCORE:e.SCORE + 2]
    return scores


@njit(cache=True, parallel=True)
def improve(chances, scores, shares):
    """Ein Durchgang: neue Chancen und ihre Streuung nach der nächsten Runde."""
    result, spread = np.empty_like(chances), np.empty_like(chances)
    for i in prange(len(chances)):
        for j in range(len(chances)):
            mean = square = 0.0
            for k in range(len(scores)):
                value = win_chance(chances, 5 * i - 1000 + scores[k, 0], 5 * j - 1000 + scores[k, 1])
                mean += shares[k] * value
                square += shares[k] * value * value
            result[i, j], spread[i, j] = mean, max(0.0, square - mean * mean) ** 0.5
    return result, spread


def load() -> tuple:
    """Die beiden Tabellen."""
    with np.load(FILE) as file:
        return file["chances"], file["stretch"]


def main() -> None:
    """
    Spielt, rechnet und speichert.
    """
    parser = argparse.ArgumentParser(description="Gewinnchance je Spielstand berechnen")
    parser.add_argument("name", help="Netz, das die Runden spielt")
    parser.add_argument("--rounds", type=int, default=60000)
    parser.add_argument("--workers", type=int, default=6, help="Threads")
    args = parser.parse_args()
    net, row = load_net(args.name)
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = [pool.submit(play_scores, args.rounds // args.workers, random.getrandbits(31), (net, net), row)
                for _ in range(args.workers)]
        scores = np.concatenate([job.result() for job in jobs])
    points = float(np.std((scores[:, 0] - scores[:, 1]) / 100))
    # Beide Teams sind gleich stark, jedes Ergebnis zählt deshalb auch andersherum.
    scores, counts = np.unique(np.concatenate([scores, scores[:, ::-1]]), axis=0, return_counts=True)
    chances, change = np.full((400, 400), 0.5), 1.0
    while change > 1e-5:
        better, spread = improve(chances, scores, counts / counts.sum())
        change, chances = float(np.abs(better - chances).max()), better
    # Streckung: Bei jedem Stand streut das Lernziel so stark wie die Punkte / 100.
    np.savez(FILE, chances=chances, stretch=np.maximum(spread / points, 1e-4))
    print("Gewinnchance des eigenen Teams (Zeile: eigene Punkte, Spalte: Punkte der Gegner)")
    steps = range(0, 1000, 150)
    print("      " + "".join(f"{b:6}" for b in steps))
    for a in steps:
        print(f"{a:6}" + "".join(f"{100 * chances[(a + 1000) // 5, (b + 1000) // 5]:6.1f}" for b in steps))


if __name__ == "__main__":
    main()
