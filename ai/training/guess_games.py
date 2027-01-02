"""
Turnier für den Kartenschätzer: Zwei Probespieler, die die verdeckten Karten nach seinen Noten verteilen, gegen zwei, die sie zufällig verteilen.
Sonst sind alle vier gleich. Jede Partie wird zweimal mit denselben Karten und vertauschten Teams gespielt. Läuft als Job auf den Nodes und
lässt sich fortsetzen.

Aufruf: python ai/training/guess_games.py <Name> --guesser guesser-824k-v1 [--rounds 2000] [--net nnet-316k-v7-avg] [--budget 30]
"""

import argparse
import json
import os
import random
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

import numpy as np
import torch
from numba import njit

import config
from lib import engine as e
from lib.features import FEATURES
from lib.guess import GuessNet, guess, guess_weights, redeal_by
from lib.montecarlo import add_score, deal, find_moves, is_game_over, play_out, redeal, step, throw_bomb
from lib.net import own_nets
from measure import load, mean_error
from train import run

SHOW = 60
"""Sekunden zwischen zwei Einträgen in metrics.jsonl."""


@njit(cache=True)
def weigh_by(work, s, player, moves, nets, budget, limit, notes):
    """
    Wählt wie weigh() in lib/montecarlo.py, verteilt die Karten aber nach den Noten des Schätzers.

    :param notes: Noten aus guess(), leer = zufällig verteilen.
    :return: Nummer des Zuges.
    """
    results, counts, alive, team = np.zeros((len(moves), budget)), np.zeros(len(moves), np.int64), np.arange(len(moves)), player % 2
    done, rest, stages = 0, budget, int(np.ceil(np.log2(len(moves))))
    while stages and rest >= len(alive):
        stop = done + max(1, rest // (stages * len(alive)))
        for d in range(done, stop):
            world = redeal_by(s, player, notes) if len(notes) else redeal(s, player)
            for j in alive:
                t = play_out(work, world, player, moves[j], nets)
                results[j, d] = t[e.SCORE + team] - t[e.SCORE + 1 - team]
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
    return best


@njit(cache=True, nogil=True)
def play_pair(seed, nets, weights, top, budget, limit):
    """
    Spielt zwei ganze Partien mit denselben Karten und vertauschten Teams.

    :param weights: Gewichte des Schätzers, siehe guess_weights().
    :return: Siege mit Schätzer (0, 1 oder 2) und sein mittlerer Vorsprung je Runde.
    """
    np.random.seed(seed)
    work, other, s = e.new_workspace(), e.new_workspace(), np.zeros(e.SIZE, np.int64)
    x, best_x, none = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8), np.empty((0, 3), np.float32)
    decks = np.empty((60, 56), np.int64)
    for k in range(60):
        decks[k] = np.random.permutation(56)
    won, points, total = 0, 0, 0
    for side in range(2):
        s[:] = 0
        number = 0
        while not is_game_over(s):
            deal(s, decks[number] if number < 60 else np.random.permutation(56), nets[0], x)
            number += 1
            while s[e.PHASE] != e.OVER:
                if s[e.PHASE] != e.PLAY:
                    step(work, s, nets[0], x, best_x)
                    continue
                if throw_bomb(work, s, nets[0], x, best_x):
                    continue
                player = s[e.TURN]
                moves, _ = find_moves(work, s, player, nets[0], top)
                best = 0
                if len(moves) > 1:
                    best = weigh_by(other, s, player, moves, nets, budget, limit, guess(s, player, weights, x) if player % 2 == side else none)
                move = moves[best]
                if move[4]:
                    s[e.ANNOUNCED + player] = 1
                e.play_cards(s, player, move[0], move[1], move[2], move[3])
            add_score(s)
        won += s[e.TOTAL + side] > s[e.TOTAL + 1 - side]
        points += s[e.TOTAL + side] - s[e.TOTAL + 1 - side]
        total += number
    return won, points / total


class GuessGames:
    """Ein Turnier; results = je Paar von Partien Siege und Vorsprung je Runde."""

    def __init__(self, args: argparse.Namespace):
        """Legt das Turnier an oder lädt es."""
        self.path, self.args = Path(config.DATA_PATH, "training", args.name), args
        folder = Path(config.DATA_PATH, "training", args.guesser)
        about = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        net = GuessNet(about["inputs"], tuple(about["sizes"]))
        net.load_state_dict(torch.load(folder / "state.pt", weights_only=True, map_location="cpu")["net"])
        self.weights, self.nets = guess_weights(net), own_nets(load(args.net)[0])
        self.results, self.seconds = [], 0.0
        if (self.path / "state.pt").exists():
            state = torch.load(self.path / "state.pt", weights_only=True)
            self.results, self.seconds = state["results"].tolist(), state["seconds"]
        settings = {key: getattr(args, key) for key in ("guesser", "net", "budget", "top", "limit")}
        (self.path / "config.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
        play_pair(1, self.nets, self.weights, 2, 4, args.limit)  # übersetzen
        self.pool, self.jobs = ThreadPoolExecutor(args.workers), set()

    def step(self) -> dict:
        """
        Spielt etwa eine Minute weiter; angefangene Partien laufen danach einfach weiter.

        :return: Messwerte für metrics.jsonl.
        """
        start, before = time.time(), len(self.results)
        while len(self.results) < self.args.rounds // 2 and (time.time() - start < SHOW or len(self.results) == before):
            while len(self.jobs) < min(self.args.workers, self.args.rounds // 2 - len(self.results)):
                self.jobs.add(self.pool.submit(play_pair, random.getrandbits(31), self.nets, self.weights, self.args.top, self.args.budget, self.args.limit))
            done, self.jobs = wait(self.jobs, SHOW, FIRST_COMPLETED)
            self.results += [list(map(float, job.result())) for job in done]
        self.seconds += time.time() - start
        torch.save({"results": torch.tensor(self.results), "seconds": self.seconds}, self.path / "state.tmp")
        (self.path / "state.tmp").replace(self.path / "state.pt")
        won, points = np.array(self.results).T
        match = {"won": mean_error(50 * won), "points": mean_error(points)} if len(won) > 1 else {}
        return {"iteration": len(won), "rounds": 2 * len(won), "match": match, "seconds": round(self.seconds, 1), "time": round(time.time())}


def main() -> None:
    """
    Spielt das Turnier.
    """
    parser = argparse.ArgumentParser(description="Turnier für den Kartenschätzer")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--guesser", required=True, help="Lauf des Kartenschätzers")
    parser.add_argument("--rounds", type=int, default=2000, help="Partien")
    parser.add_argument("--net", default="nnet-316k-v7-avg", help="Lauf, dessen Netz spielt")
    parser.add_argument("--budget", type=int, default=30, help="Probespiele je Entscheidung")
    parser.add_argument("--top", type=int, default=6, help="so viele Züge prüfen")
    parser.add_argument("--limit", type=float, default=2.5, help="nötiger Vorteil in Standardfehlern")
    parser.add_argument("--minutes", type=float, default=1e9, help="Zeitlimit für diesen Aufruf")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    parser.add_argument("--set", nargs="*", help="gibt node.py mit, hier ohne Bedeutung")
    args = parser.parse_args()
    run(args.name, args.minutes, lambda: GuessGames(args), lambda games: games.step() if 2 * len(games.results) < args.rounds else None)


if __name__ == "__main__":
    main()
