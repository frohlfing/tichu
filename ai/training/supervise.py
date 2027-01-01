"""
Überwachtes Lernen mit einem Lehrer, der alle Karten sieht (siehe docs/NNet.md). Die Entscheidungen kommen je zur Hälfte
aus Partien der Brettspielwelt und aus dem Selbstspiel des Netzes am Tisch. Der Lehrer benotet jede Möglichkeit, das Netz
lernt nur diese Noten. Das Ergebnis der Runde und die Wahl des Menschen zählen nicht.

Aufruf: python ai/training/supervise.py <Name> --set start=nnet-316k-v3-avg teacher=teacher-402k-v2 ... [--rounds 800000] [--gap 1] [--level 1]
"""

import argparse
import os
import random
import time

import numpy as np
import torch

from lib.deviations import find_deviations
from lib.human import SHARE, HumanGames, batches, first_rows, pick, table
from lib.net import own_nets
from measure import REFERENCE, load
from train import Training, advise, read_changes, run

BATCH = 512
"""Entscheidungen je Lernschritt."""

HUMAN_ROUNDS, PLAYED_ROUNDS = 1000, 600
"""Runden je Durchlauf aus den beiden Quellen. Im Selbstspiel zählen alle vier Spieler, bei den Menschen nur die guten; so liefern beide etwa gleich viele Entscheidungen."""

TEST_ROUNDS, TEST_DECISIONS = 400, 8192
"""Runden Selbstspiel zum Prüfen; so viele Entscheidungen je Quelle werden geprüft. Aus ihnen lernt das Netz nie."""


def gaps(values: torch.Tensor, grid: torch.Tensor) -> torch.Tensor:
    """Noten einer Entscheidung ohne ihren Durchschnitt, leere Plätze 0."""
    values = torch.where(grid, values, 0.0)
    return torch.where(grid, values - values.sum(1, keepdim=True) / grid.sum(1, keepdim=True), 0.0)


class Supervised(Training):
    """Lernt die Noten des Lehrers statt des Ergebnisses der Runde."""

    def __init__(self, name: str, changes: dict, workers: int, total: int, gap: float, level: float):
        """
        Lädt die Partien und das Netz am Tisch dazu.

        :param name: Name des Laufs.
        :param changes: Einstellungen.
        :param workers: Threads.
        :param total: Runden am Ende, beide Quellen zusammen.
        :param gap: Gewicht der Unterschiede zwischen den Möglichkeiten einer Entscheidung.
        :param level: Gewicht der mittleren Note einer Entscheidung.
        """
        super().__init__(name, changes, workers)
        self.humans = HumanGames(self.pool)
        self.total, self.gap, self.level = total, gap, level
        # Immer dieselbe Reihenfolge, damit es nach einem Abbruch ohne Wiederholung weitergeht
        self.parts = np.random.default_rng(1).permutation(self.humans.total // SHARE) * SHARE
        # Zum Prüfen immer dieselben Entscheidungen: zurückgehaltene Runden der Menschen und eigens gespielte
        self.tests = [self.sample(self.humans.test[:3]), self.sample(self.play_rounds([7 + i for i in range(4)], TEST_ROUNDS // 4))]

    @staticmethod
    def sample(data: tuple) -> list:
        """Stapel aus TEST_DECISIONS festen, zufällig gewählten Entscheidungen."""
        index = np.random.default_rng(1).permutation(len(data[1]))[:TEST_DECISIONS]
        return [pick(data, first_rows(data[1]), part) for part in np.array_split(index, 16)]

    def play_rounds(self, seeds: list, rounds: int) -> tuple:
        """Alle Entscheidungen aus dem Selbstspiel des Netzes am Tisch, je Startzahl so viele Runden."""
        net, _ = load(REFERENCE)
        jobs = [self.pool.submit(find_deviations, rounds, seed, *own_nets(net, net, net), False, 1.0) for seed in seeds]
        played = [job.result() for job in jobs]
        return tuple(np.concatenate([part[i] for part in played]) for i in range(3))

    def collect(self) -> list:
        """
        Holt neue Entscheidungen.

        :return: Je Quelle (Menschen, Selbstspiel) die Merkmale, Möglichkeiten je Entscheidung und Platzhalter wie in pick().
        """
        count = HUMAN_ROUNDS // SHARE
        first = (self.iteration * count) % (len(self.parts) - count)
        people = self.humans.load(self.parts[first:first + count])[:3]
        return [people, self.play_rounds([random.getrandbits(31) for _ in range(self.workers)], PLAYED_ROUNDS // self.workers)]

    def compare(self, tests: list) -> tuple:
        """
        Vergleicht das Netz mit dem Lehrer an Entscheidungen, aus denen es nicht gelernt hat.

        :return: Wie viel Prozent der Unterschiede zwischen den Möglichkeiten es erklärt und bei wie viel Prozent der Entscheidungen es anders wählt.
        """
        wrong = total = other = count = 0
        with torch.no_grad():
            for xs, grid, _ in tests:
                grid = grid.to(self.device)
                values, notes = table(self.average, xs, grid), table(self.teacher, xs, grid)
                own, right = gaps(values, grid), gaps(notes, grid)
                wrong, total = wrong + float(((own - right) ** 2).sum()), total + float((right ** 2).sum())
                other, count = other + int((values.argmax(1) != notes.argmax(1)).sum()), count + len(values)
        return round(100 * (1 - wrong / total), 2), round(100 * other / count, 2)

    def step(self) -> dict:
        """
        Ein Durchlauf: Entscheidungen holen, einmal lernen, ab und zu messen.

        :return: Messwerte für metrics.jsonl.
        """
        start = time.time()
        data = self.collect()
        collected = time.time()
        self.iteration += 1
        self.rounds += (HUMAN_ROUNDS + PLAYED_ROUNDS)
        for group in self.optimizer.param_groups:
            group["lr"] = self.config["rate"] * max(0.05, 1 - self.rounds / self.total)
        both = tuple(np.concatenate([part[i] for part in data]) for i in range(3))
        for xs, grid, _ in batches(both, BATCH, True):
            grid = grid.to(self.device)
            values = table(self.net, xs, grid)
            with torch.no_grad():
                notes = table(self.teacher, xs, grid)
            level = torch.where(grid, values - notes, 0.0).sum(1) / grid.sum(1)
            self.update(self.gap * advise(values, notes, grid) + self.level * (level ** 2).mean())
        people, played = (self.compare(part) for part in self.tests)
        entry = {"iteration": self.iteration, "rounds": self.rounds, "decisions": [len(part[1]) for part in data], "explained": [people[0], played[0]], "advice": [people[1], played[1]]}
        measure = self.iteration % self.config["measure_every"] == 0
        if measure:
            entry["match"] = self.measure()
        self.seconds += time.time() - start
        self.save(measure)
        return entry | {"seconds": round(self.seconds, 1), "speed": round((HUMAN_ROUNDS + PLAYED_ROUNDS) / (collected - start)), "time": round(time.time())}


def main() -> None:
    """
    Lernt die Noten des Lehrers.
    """
    parser = argparse.ArgumentParser(description="Überwachtes Lernen mit einem Lehrer")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--set", nargs="*", default=[], metavar="NAME=WERT", help="Einstellungen ändern, siehe DEFAULTS in train.py")
    parser.add_argument("--rounds", type=int, default=800000, help="Runden aus beiden Quellen zusammen")
    parser.add_argument("--gap", type=float, default=1.0, help="Gewicht der Unterschiede zwischen den Möglichkeiten")
    parser.add_argument("--level", type=float, default=1.0, help="Gewicht der mittleren Note")
    parser.add_argument("--minutes", type=float, default=1e9, help="Zeitlimit für diesen Aufruf")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    args = parser.parse_args()
    changes = read_changes(parser, args.set)
    run(args.name, args.minutes, lambda: Supervised(args.name, changes, args.workers, args.rounds, args.gap, args.level),
        lambda training: training.step() if training.rounds < args.rounds else None)


if __name__ == "__main__":
    main()
