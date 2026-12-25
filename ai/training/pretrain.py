"""
Vortraining mit Partien der Brettspielwelt (Stufe 1 aus docs/KI-Plan.md). Das Netz lernt zweierlei zugleich:
das Rundenergebnis vorherzusagen und den Zug des Menschen höher zu bewerten als die anderen Möglichkeiten.

Danach geht es mit Selbstspiel weiter: python ai/training/train.py <neuer Name> --set start=<Name>

Aufruf: python ai/training/pretrain.py <Name> [--minutes 60] [--sizes 256 128 64]
"""

import argparse
import os
import random
import time

import numpy as np
import torch

import config
from lib.human import MOST, replay
from lib.play import HEURISTIC
from train import Training, run

FIELDS = ("decks", "given", "announced", "wish", "dragon", "good", "score", "lengths")
"""Felder je Runde in human.npz."""

SHARE = 250
"""Runden je Thread und Durchlauf."""

HOLD_BACK = 1500
"""So viele Runden am Ende dienen nur zum Prüfen."""

BATCH = 768
"""Entscheidungen je Lernschritt."""

SHARPNESS = 10.0
"""Um 1/SHARPNESS (x 100 Punkte) besser bewertet heißt: e-mal so wahrscheinlich gewählt."""

IMITATION = 0.1
"""Gewicht des Nachahmens gegenüber der Vorhersage des Ergebnisses."""


class Pretraining(Training):
    """Lernt aus aufgezeichneten Partien statt aus Selbstspiel."""

    def __init__(self, name: str, changes: dict, workers: int):
        """
        Lädt die Partien dazu.

        :param name: Name des Laufs.
        :param changes: Einstellungen.
        :param workers: Threads.
        """
        super().__init__(name, changes, workers)
        with np.load(f"{config.DATA_PATH}/training/human.npz") as file:
            self.data = {name: file[name] for name in (*FIELDS, "moves")}
        self.offsets = np.concatenate([[0], np.cumsum(self.data["lengths"], dtype=np.int64)])
        self.test = self.load(len(self.data["score"]) - HOLD_BACK, HOLD_BACK // SHARE)

    def load(self, first: int, parts: int) -> tuple:
        """
        Spielt Runden nach.

        :param first: Erste Runde.
        :param parts: So viele Teile zu SHARE Runden.
        :return: Merkmale, Möglichkeiten je Entscheidung, Ergebnisse.
        """
        jobs = []
        for a in range(first, first + parts * SHARE, SHARE):
            b = min(a + SHARE, len(self.data["score"]))
            jobs.append(self.pool.submit(replay, random.getrandbits(31), *(self.data[f][a:b] for f in FIELDS),
                                         self.data["moves"][self.offsets[a]:self.offsets[b]]))
        results = [job.result() for job in jobs]
        return tuple(np.concatenate([r[i] for r in results]) for i in range(3))

    @staticmethod
    def batches(data: tuple, shuffle: bool):
        """
        Zerlegt Entscheidungen in Stapel.

        :return: Je Stapel Merkmale, Platz jeder Zeile in der Tabelle [Entscheidung, Möglichkeit], Ergebnisse.
        """
        xs, sizes, ys = data
        starts = np.concatenate([[0], np.cumsum(sizes)[:-1]])
        order = np.random.permutation(len(sizes)) if shuffle else np.arange(len(sizes))
        for index in np.array_split(order, max(1, len(order) // BATCH)):
            grid = np.arange(MOST)[None, :] < sizes[index][:, None]
            rows = (starts[index][:, None] + np.arange(MOST))[grid]
            yield torch.from_numpy(xs[rows]), torch.from_numpy(grid), torch.from_numpy(ys[index])

    @staticmethod
    def table(net, xs: torch.Tensor, grid: torch.Tensor) -> torch.Tensor:
        """Werte aller Möglichkeiten je Entscheidung, die gewählte zuerst; leere Plätze -unendlich."""
        return torch.full(grid.shape, -torch.inf).masked_scatter(grid, net(xs))

    def step(self) -> dict | None:
        """
        Ein Durchlauf: Runden nachspielen, lernen, ab und zu messen.

        :return: Messwerte, None wenn alle Partien durch sind.
        """
        start = time.time()
        total = len(self.data["score"]) - HOLD_BACK
        if self.rounds + self.workers * SHARE > total:
            return None
        data = self.load(self.rounds, self.workers)
        self.iteration += 1
        self.rounds += self.workers * SHARE
        # Zum Ende hin kleinere Schritte
        for group in self.optimizer.param_groups:
            group["lr"] = self.config["rate"] * (1 - 0.9 * self.rounds / total)
        for xs, grid, ys in self.batches(data, True):
            values = self.table(self.net, xs, grid)
            imitation = torch.nn.functional.cross_entropy(values * SHARPNESS, torch.zeros(len(ys), dtype=torch.long))
            self.update(torch.nn.functional.mse_loss(values[:, 0], ys) + IMITATION * imitation)
        entry = {"iteration": self.iteration, "rounds": self.rounds}
        measure = self.iteration % 50 == 0
        if measure:
            entry |= self.check()
            entry["h1"], entry["tichus"] = self.measure(HEURISTIC)
            entry["deals"] = self.config["deals"] // self.workers * self.workers
            entry["won"] = self.win_share()
        self.seconds += time.time() - start
        self.save(measure)
        return entry | {"seconds": round(self.seconds, 1), "time": round(time.time()),
                        "speed": round(self.workers * SHARE / (time.time() - start))}

    def check(self) -> dict:
        """
        Prüft mit den zurückgehaltenen Partien.

        :return: unseen = erklärter Anteil des Ergebnisses, agree = wie oft das Netz wie der Mensch wählt (beides in %).
        """
        guesses, results, hits = [], [], []
        with torch.no_grad():
            for xs, grid, ys in self.batches(self.test, False):
                values = self.table(self.average, xs, grid)
                guesses.append(values[:, 0])
                results.append(ys)
                hits.append(values.argmax(1) == 0)
        guess, result = torch.cat(guesses), torch.cat(results)
        return {"unseen": round(100 * (1 - float(((guess - result) ** 2).mean() / result.var())), 2),
                "agree": round(100 * float(torch.cat(hits).float().mean()), 2)}


def main() -> None:
    """
    Trainiert einmal über alle Partien.
    """
    parser = argparse.ArgumentParser(description="Vortraining mit Partien der Brettspielwelt")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--minutes", type=float, default=1e9, help="Zeitlimit für diesen Aufruf")
    parser.add_argument("--sizes", type=int, nargs=3, default=[256, 128, 64], help="Knoten der drei Schichten")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    args = parser.parse_args()
    changes = {"sizes": args.sizes, "note": "Vortraining mit Partien der Brettspielwelt"}
    run(args.name, args.minutes, lambda: Pretraining(args.name, changes, args.workers), Pretraining.step)


if __name__ == "__main__":
    main()
