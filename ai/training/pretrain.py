"""
Vortraining mit Partien der Brettspielwelt (siehe docs/NNet.md). Das Netz lernt zweierlei zugleich:
das Rundenergebnis vorherzusagen und den Zug des Menschen höher zu bewerten als die anderen Möglichkeiten.

Danach geht es mit Selbstspiel weiter: python ai/training/train.py <neuer Name> --set start=<Name>

Aufruf: python ai/training/pretrain.py <Name> [--minutes 60] [--set sizes=[256,128,64] ...] [--choice]
        --choice: nur die Wahl der Menschen lernen. Das Netz spielt nicht mit, es schätzt, wie einig sie sich sind.
"""

import argparse
import os
import time

import torch

from lib.human import SHARE, HumanGames, batches, imitation, table
from train import Training, read_changes, run

BATCH = 768
"""Entscheidungen je Lernschritt."""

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
        self.humans = HumanGames(self.pool)

    def step(self) -> dict | None:
        """
        Ein Durchlauf: Runden nachspielen, lernen, ab und zu messen.

        :return: Messwerte, None wenn alle Partien durch sind.
        """
        start = time.time()
        total = self.humans.total
        if self.rounds + self.workers * SHARE > total:
            return None
        data = self.humans.load(range(self.rounds, self.rounds + self.workers * SHARE, SHARE))
        self.iteration += 1
        self.rounds += self.workers * SHARE
        # Zum Ende hin kleinere Schritte
        for group in self.optimizer.param_groups:
            group["lr"] = self.config["rate"] * (1 - 0.9 * self.rounds / total)
        for xs, grid, ys in batches(data, BATCH, True):
            values = table(self.net, xs, grid)
            if self.config["choice"]:
                self.update(imitation(values))
            else:
                self.update(torch.nn.functional.mse_loss(values[:, 0], ys.to(values.device)) + IMITATION * imitation(values))
        entry = {"iteration": self.iteration, "rounds": self.rounds}
        measure = self.iteration % 50 == 0
        if measure:
            entry |= self.humans.check(self.average)
            if not self.config["choice"]:
                entry["match"] = self.measure()
        self.seconds += time.time() - start
        self.save(measure)
        return entry | {"seconds": round(self.seconds, 1), "time": round(time.time()),
                        "speed": round(self.workers * SHARE / (time.time() - start))}


def main() -> None:
    """
    Trainiert einmal über alle Partien.
    """
    parser = argparse.ArgumentParser(description="Vortraining mit Partien der Brettspielwelt")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--minutes", type=float, default=1e9, help="Zeitlimit für diesen Aufruf")
    parser.add_argument("--rounds", type=int, default=10 ** 12, help="aufhören, sobald so viele Runden gelernt sind")
    parser.add_argument("--set", nargs="*", default=[], metavar="NAME=WERT", help="Einstellungen ändern, siehe DEFAULTS in train.py")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    parser.add_argument("--choice", action="store_true", help="nur die Wahl der Menschen lernen, nicht das Ergebnis")
    args = parser.parse_args()
    changes = {"goal": "points", "choice": args.choice, "note": "Vortraining mit Partien der Brettspielwelt"} | read_changes(parser, args.set)
    run(args.name, args.minutes, lambda: Pretraining(args.name, changes, args.workers),
        lambda training: training.step() if training.rounds < args.rounds else None)


if __name__ == "__main__":
    main()
