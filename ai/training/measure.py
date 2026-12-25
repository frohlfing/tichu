"""
Misst das Netz eines Laufs genau: Punkte je Runde und gewonnene Partien, gegen den heuristik-agent oder gegen einen anderen Lauf.

Aufruf: python ai/training/measure.py <Lauf> [--against <Lauf>] [--deals 9000] [--games 600] [--workers 3]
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
from lib import engine as e
from lib.features import FEATURES
from lib.net import engine_weights
from lib.play import HEURISTIC, duel, play_round


@njit(cache=True, nogil=True)
def win_games(games, seed, nets, a, b, whole):
    """Spielt ganze Partien bis 1000 Punkte und zählt, wie viele a gewinnt."""
    np.random.seed(seed)
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    xs, players, nobody = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), np.zeros(4, np.bool_)
    won = 0
    for i in range(games):
        seats = np.array([a if p % 2 == i % 2 else b for p in range(4)])
        all_by_net = np.array([seats[p] >= 0 and whole[max(0, seats[p])] for p in range(4)])
        first = second = 0
        while max(first, second) < 1000 or first == second:
            play_round(work, s, np.random.permutation(56), seats, nets, all_by_net, 0.0, nobody, xs, players, 0)
            first += s[e.SCORE]
            second += s[e.SCORE + 1]
        won += (first > second) == (i % 2 == 0)
    return won


def load(name: str) -> tuple:
    """Gemittelte Gewichte des letzten Stands und ob das Netz alles entscheidet."""
    path = Path(config.DATA_PATH, "training", name)
    state = torch.load(path / "state.pt", weights_only=True)
    settings = json.loads((path / "config.json").read_text(encoding="utf-8"))
    return engine_weights(state["average"]), settings.get("whole", False)


def main() -> None:
    """
    Misst und gibt das Ergebnis aus.
    """
    parser = argparse.ArgumentParser(description="Netz genau messen")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--against", help="anderer Lauf statt des heuristik-agent")
    parser.add_argument("--deals", type=int, default=9000, help="Kartenverteilungen, jede wird zweimal gespielt")
    parser.add_argument("--games", type=int, default=600, help="ganze Partien")
    parser.add_argument("--workers", type=int, default=3, help="Threads")
    args = parser.parse_args()
    net, whole = load(args.name)
    other, other_whole = load(args.against) if args.against else (net, whole)
    rest = (net, other), 0, 1 if args.against else HEURISTIC, np.array([whole, other_whole])
    with ThreadPoolExecutor(args.workers) as pool:
        def share(function, number):
            jobs = [pool.submit(function, number // args.workers, random.getrandbits(31), *rest)
                    for _ in range(args.workers)]
            return [job.result() for job in jobs]
        points = np.concatenate([result[0] for result in share(duel, args.deals)])
        won = sum(share(win_games, args.games)) / (args.games // args.workers * args.workers)
    print(f"{args.name} gegen {args.against or 'heuristik-agent'}: {points.mean():+.1f} ± {points.std() / len(points) ** 0.5:.1f} Punkte "
          f"je Runde, {100 * won:.1f} ± {100 * (won * (1 - won) / args.games) ** 0.5:.1f} % der Partien gewonnen")


if __name__ == "__main__":
    main()
