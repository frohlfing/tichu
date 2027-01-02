"""
Trainiert den Kartenschätzer (lib/guess.py). Ein fertiges Netz spielt gegen sich selbst, der Schätzer sieht die Merkmale des Spielers am Zug
und lernt, bei wem die verdeckten Karten liegen: Die echte Verteilung soll bessere Noten bekommen als dieselbe mit zwei vertauschten Karten.

Mit --humans kommt die Hälfte der Situationen aus Partien der Brettspielwelt, denn Menschen spielen anders als das Netz.

Aufruf: python ai/training/guess.py <Name> [--humans] [--rounds 300000] [--inputs 1267] [--sizes 512 256] [--player nnet-316k-v7-avg]
"""

import argparse
import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch

import config
from lib import engine as e
from lib.criteria import TEXTS
from lib.guess import GuessNet, collect_views, compare_pairs, view_states
from lib.human import FIELDS, HOLD_BACK, replay
from lib.human import SHARE as PART
from lib.net import own_nets
from measure import load
from train import run

ROUNDS, SHARE = 2000, 0.25
"""Runden je Durchlauf; Anteil der Züge, aus denen gelernt wird."""

BATCH, RATE, WINDOW = 512, 1e-3, 16
"""Situationen je Lernschritt, Lernrate am Anfang, aus so vielen letzten Durchläufen wird gemischt."""

TEST_ROUNDS, TEST_EVERY = 1200, 10
"""Runden zum Prüfen, immer dieselben; geprüft wird nach so vielen Durchläufen."""

HUMAN_PARTS, HUMAN_SHARE = 8, 0.7
"""Teile zu PART Runden der Menschen je Durchlauf; Anteil ihrer Situationen, aus denen gelernt wird."""


class Guessing:
    """Ein Trainingslauf."""

    def __init__(self, args: argparse.Namespace):
        """Legt den Lauf an oder lädt ihn."""
        self.path, self.total, self.workers = Path(config.DATA_PATH, "training", args.name), args.rounds, args.workers
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        torch.set_num_threads(min(2, args.workers))
        self.net = GuessNet(args.inputs, tuple(args.sizes)).to(self.device)
        self.optimizer = torch.optim.Adam(self.net.parameters(), RATE)
        self.iteration, self.rounds, self.seconds, self.window, self.human_window = 0, 0, 0.0, [], []
        if (self.path / "state.pt").exists():
            state = torch.load(self.path / "state.pt", weights_only=True)
            self.net.load_state_dict(state["net"])
            self.iteration, self.rounds, self.seconds = state["progress"]
        settings = {"inputs": args.inputs, "sizes": args.sizes, "player": args.player, "humans": args.humans, "parameters": sum(p.numel() for p in self.net.parameters())}
        (self.path / "config.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
        self.nets, self.pool, self.ahead = own_nets(load(args.player)[0]), ThreadPoolExecutor(args.workers), ThreadPoolExecutor(1)
        self.test, self.human_test = self.play(TEST_ROUNDS // 6, range(6)), None
        if args.humans:
            with np.load(f"{config.DATA_PATH}/training/bsw-sample-v3.npz") as file:
                self.data = {name: file[name] for name in (*FIELDS, "moves")}
            self.offsets = np.concatenate([[0], np.cumsum(self.data["lengths"], dtype=np.int64)])
            # Die letzten Runden dienen nur zum Prüfen
            self.total_human = len(self.data["score"]) - HOLD_BACK
            self.human_test = self.watch_humans(range(self.total_human, self.total_human + min(HOLD_BACK, 2000), PART))
        self.next = self.ahead.submit(self.play_new)

    def play(self, rounds: int, seeds) -> list:
        """Situationen aus dem Selbstspiel, je Startzahl so viele Runden."""
        parts = list(self.pool.map(lambda seed: collect_views(rounds, seed, self.nets, SHARE), seeds))
        return [torch.from_numpy(np.concatenate([part[i] for part in parts])) for i in range(2)]

    def play_new(self) -> list:
        """Die Situationen des nächsten Durchlaufs."""
        new = self.play(ROUNDS // self.workers, [random.getrandbits(31) for _ in range(self.workers)])
        return new, self.watch_humans([random.randrange(self.total_human - PART) for _ in range(HUMAN_PARTS)]) if self.human_test else None

    def watch_humans(self, starts) -> list:
        """Situationen aus Partien der Brettspielwelt, je Startrunde aus PART Runden."""
        def part(a: int) -> tuple:
            """Ein Teil für einen Thread."""
            b, states = a + PART, np.zeros((PART * 100 + 1000, e.SIZE + 1), np.int64)
            sizes = replay(a, *(self.data[name][a:b] for name in FIELDS), self.data["moves"][self.offsets[a]:self.offsets[b]],
                           np.zeros((len(TEXTS), 2), np.int64), states)[1]
            states = states[:len(sizes)]
            return view_states(states[(states[:, e.SIZE] == 1) & (np.random.default_rng(a).random(len(sizes)) < HUMAN_SHARE)])

        parts = list(self.pool.map(part, starts))
        return [torch.from_numpy(np.concatenate([part[i] for part in parts])) for i in range(2)]

    def check(self, test: list) -> tuple:
        """Fehler und Trefferquote an Situationen zum Prüfen."""
        with torch.no_grad():
            parts = [compare_pairs(self.net(x.to(self.device)), owners.to(self.device), 55) for x, owners in zip(test[0].split(1000), test[1].split(1000))]
        return tuple(float(np.mean([float(part[i]) for part in parts])) for i in range(2))

    def step(self) -> dict:
        """
        Ein Durchlauf: neue Situationen holen (sie entstehen nebenher), lernen, ab und zu prüfen.

        :return: Messwerte für metrics.jsonl.
        """
        start = time.time()
        (new, humans), self.next = self.next.result(), self.ahead.submit(self.play_new)
        self.window = [*self.window, new][-WINDOW:]
        self.human_window = [*self.human_window, humans][-WINDOW:] if humans else []
        self.iteration += 1
        self.rounds += ROUNDS
        for group in self.optimizer.param_groups:
            group["lr"] = RATE * max(0.03, 1 - self.rounds / self.total)
        for i in range(len(self.window[-1][0]) // BATCH * (2 if humans else 1)):
            xs, owners = random.choice(self.human_window if i % 2 and humans else self.window)
            index = torch.randint(0, len(xs), (BATCH,))
            loss, _ = compare_pairs(self.net(xs[index].to(self.device)), owners[index].to(self.device), 6)
            self.optimizer.zero_grad()
            loss.backward()
            self.optimizer.step()
        entry = {"iteration": self.iteration, "rounds": self.rounds}
        if self.iteration % TEST_EVERY == 0 or self.rounds >= self.total:
            loss, hits = self.check(self.test)
            entry |= {"loss": round(loss, 4), "hits": round(100 * hits, 2)}
            if self.human_test:
                loss, hits = self.check(self.human_test)
                entry |= {"human_loss": round(loss, 4), "human_hits": round(100 * hits, 2)}
            self.save()
        self.seconds += time.time() - start
        return entry | {"seconds": round(self.seconds, 1), "speed": round(ROUNDS / (time.time() - start)), "time": round(time.time())}

    def save(self) -> None:
        """Speichert den Stand, erst daneben. Ohne den Stand des Optimierers, sonst wäre die Datei zu groß zum Hochladen."""
        torch.save({"net": {key: value.cpu() for key, value in self.net.state_dict().items()}, "progress": [self.iteration, self.rounds, self.seconds]},
                   self.path / "state.tmp")
        (self.path / "state.tmp").replace(self.path / "state.pt")


def main() -> None:
    """
    Trainiert den Kartenschätzer.
    """
    parser = argparse.ArgumentParser(description="Kartenschätzer trainieren")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--rounds", type=int, default=300000, help="Runden am Ende")
    parser.add_argument("--inputs", type=int, default=1267, help="Merkmale, die er sieht: 472 wie das Netz am Tisch, 1267 mit Notizzettel und Zugliste")
    parser.add_argument("--sizes", type=int, nargs=2, default=[512, 256], help="Größe der inneren Schichten")
    parser.add_argument("--player", default="nnet-316k-v7-avg", help="Lauf, dessen Netz spielt")
    parser.add_argument("--humans", action="store_true", help="zur Hälfte aus Partien der Brettspielwelt lernen")
    parser.add_argument("--minutes", type=float, default=1e9, help="Zeitlimit für diesen Aufruf")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    parser.add_argument("--set", nargs="*", help="gibt node.py mit, hier ohne Bedeutung")
    args = parser.parse_args()
    run(args.name, args.minutes, lambda: Guessing(args), lambda training: training.step() if training.rounds < args.rounds else None)


if __name__ == "__main__":
    main()
