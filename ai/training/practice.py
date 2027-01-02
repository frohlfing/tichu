"""
Lernen aus Probespielen (Generation 7.3, siehe docs/NNet.md). Das Netz spielt gegen sich selbst. Bei einem Teil seiner Entscheidungen werden die besten
Züge bis zum Ende der Runde durchgespielt, und es lernt, wie viel besser oder schlechter jeder Zug abschnitt als die anderen. Lehrer ist
entweder ein Probespiel mit den echten Karten (--worlds 0) oder der Durchschnitt mehrerer mit zufällig verteilten.

Mit --wishes übt es auch den Wunsch und das Verschenken des Drachens. Alles andere (Schupfen, großes Tichu, Bomben außer der Reihe) soll
bleiben, wie es am Anfang war.

Mit player=<Lauf> spielt und benotet ein festes Netz, und dieses hier lernt nur. So üben große Netze so schnell wie kleine.

Aufruf: python ai/training/practice.py <Name> --set start=nnet-316k-v6-avg teacher=nnet-316k-v6-avg ... [--rounds 120000] [--worlds 0]
"""

import argparse
import os
import random
import time

import numpy as np
import torch

from lib.deviations import find_deviations
from lib.features import AT_BOMB, AT_GRAND, AT_TURN, AT_WISH
from lib.human import first_rows, pick, table
from lib.montecarlo import rate_moves
from lib.net import engine_weights, own_nets
from measure import mean_error
from train import Training, advise, pack, read_changes, run, unpack

ROUNDS, SHARE = 600, 0.3
"""Runden je Durchlauf; Anteil der Züge, die benotet werden."""

TOP, MOST = 6, 13
"""So viele Züge je Entscheidung werden benotet; so viele Möglichkeiten hat eine Entscheidung höchstens (Wunsch)."""

BATCH = 512
"""Entscheidungen je Lernschritt, ebenso viele zum Festhalten."""

TEST = 8
"""So viele Durchläufe am Anfang dienen nur zum Prüfen. Aus ihnen lernt das Netz nie."""


class Practice(Training):
    """Lernt aus den Ergebnissen der Probespiele."""

    def __init__(self, name: str, changes: dict, workers: int, total: int, worlds: int, wishes: bool = False):
        """
        Legt den Lauf an; teacher ist das Netz am Anfang.

        :param name: Name des Laufs.
        :param changes: Einstellungen.
        :param workers: Threads.
        :param total: Runden am Ende.
        :param worlds: Zufällige Verteilungen je Entscheidung, 0 = die echten Karten.
        :param wishes: Auch Wunsch und Drachen üben.
        """
        super().__init__(name, changes, workers)
        self.total, self.worlds, self.wishes = total, worlds, wishes
        self.tests, self.known = [self.rate() for _ in range(TEST)], []
        self.others_choices = self.choices()

    def rate(self) -> tuple:
        """Spielt Runden und benotet Züge. Rückgabe: gepackte Merkmale, Möglichkeiten je Entscheidung, Noten, erste Zeilen."""
        nets = own_nets(engine_weights((self.player or self.average).state_dict()))
        jobs = [self.pool.submit(rate_moves, ROUNDS // self.workers, random.getrandbits(31), nets, SHARE, TOP, self.worlds, *self.chances, self.wishes) for _ in range(self.workers)]
        parts = [job.result() for job in jobs]
        xs, sizes, notes = (np.concatenate([part[i] for part in parts]) for i in range(3))
        return pack(xs, False, False), sizes, notes, first_rows(sizes)

    def choices(self) -> tuple:
        """Entscheidungen, die keine Züge sind; bei ihnen soll das Netz bleiben, wie es war."""
        net = engine_weights(self.average.state_dict())
        jobs = [self.pool.submit(find_deviations, 2000 // self.workers, random.getrandbits(31), *own_nets(net, net, net), False, 1.0) for _ in range(self.workers)]
        parts = [job.result() for job in jobs]
        data = tuple(np.concatenate([part[i] for part in parts]) for i in range(3))
        starts = first_rows(data[1])
        kinds = data[0][starts][:, AT_GRAND:AT_TURN]
        if self.wishes:
            kinds[:, AT_WISH - AT_GRAND:AT_BOMB - AT_GRAND] = 0
        return data, starts, np.flatnonzero(kinds.any(1))

    def batch(self, data: tuple, index: np.ndarray) -> tuple:
        """Merkmale, Tabelle der belegten Plätze und Noten der gewählten Entscheidungen."""
        packed, sizes, notes, starts = data
        grid = np.arange(MOST)[None, :] < sizes[index][:, None]
        rows = (starts[index][:, None] + np.arange(MOST))[grid]
        grid = torch.from_numpy(grid)
        return unpack(packed, rows), grid, torch.full(grid.shape, -torch.inf).masked_scatter(grid, torch.from_numpy(notes[rows])).to(self.device)

    def compare(self) -> dict:
        """
        Prüft an Entscheidungen, aus denen das Netz nicht gelernt hat.

        :return: closer = um wie viel Prozent es die Unterschiede besser trifft als am Anfang, better = um wie viel besser seine Wahl in den Probespielen
                 abschnitt (mit Standardfehler), changed = bei wie viel Prozent es anders wählt.
        """
        old = new = 0.0
        gains, other = [], 0
        with torch.no_grad():
            for data in self.tests:
                for index in np.array_split(np.arange(len(data[1])), max(1, len(data[1]) // 4000)):
                    xs, grid, notes = self.batch(data, index)
                    values, before = table(self.average, xs, grid), table(self.teacher, xs, grid)
                    old, new = old + float(advise(before, notes, grid)) * int(grid.sum()), new + float(advise(values, notes, grid)) * int(grid.sum())
                    other += int((values.argmax(1) != before.argmax(1)).sum())
                    gains.append((notes.gather(1, values.argmax(1, keepdim=True)) - notes.gather(1, before.argmax(1, keepdim=True)))[:, 0].cpu().numpy())
        gains = np.concatenate(gains)
        return {"closer": round(100 * (1 - new / old), 3), "better": mean_error(100 * gains), "changed": round(100 * other / len(gains), 2)}

    def step(self) -> dict:
        """
        Ein Durchlauf: spielen und benoten, lernen, ab und zu messen.

        :return: Messwerte für metrics.jsonl.
        """
        start = time.time()
        self.known = [*self.known, self.rate()][-self.config["window"]:]
        rated = time.time()
        self.iteration += 1
        self.rounds += ROUNDS
        for group in self.optimizer.param_groups:
            group["lr"] = self.config["rate"] * max(0.05, 1 - self.rounds / self.total)
        data, starts, choices = self.others_choices
        for _ in range(int(len(self.known[-1][1]) * self.config["reuse"] / BATCH)):
            known = random.choice(self.known)
            xs, grid, notes = self.batch(known, np.random.randint(0, len(known[1]), BATCH))
            values = table(self.net, xs, grid)
            with torch.no_grad():
                before = table(self.teacher, xs, grid)
            level = torch.where(grid.to(self.device), values - before, 0.0).sum(1) / grid.sum(1).to(self.device)
            loss = self.config["advice"] * advise(values, notes, grid) + (level ** 2).mean()
            xs, grid, _ = pick(data, starts, np.random.choice(choices, BATCH))
            with torch.no_grad():
                before = table(self.teacher, xs, grid)
            values = table(self.net, xs, grid)
            self.update(loss + (torch.where(grid.to(self.device), values - before, 0.0) ** 2).sum() / grid.sum())
        entry = {"iteration": self.iteration, "rounds": self.rounds, "decisions": len(self.known[-1][1])}
        measure = self.iteration % self.config["measure_every"] == 0
        if self.iteration % 5 == 0:
            entry |= self.compare()
        if measure:
            entry["match"] = self.measure()
        self.seconds += time.time() - start
        self.save(measure)
        return entry | {"seconds": round(self.seconds, 1), "speed": round(ROUNDS / (rated - start)), "time": round(time.time())}


def main() -> None:
    """
    Lernt aus Probespielen.
    """
    parser = argparse.ArgumentParser(description="Lernen aus Probespielen")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--set", nargs="*", default=[], metavar="NAME=WERT", help="Einstellungen ändern, siehe DEFAULTS in train.py")
    parser.add_argument("--rounds", type=int, default=120000, help="Runden insgesamt")
    parser.add_argument("--worlds", type=int, default=0, help="zufällige Verteilungen je Entscheidung, 0 = die echten Karten")
    parser.add_argument("--wishes", action="store_true", help="auch Wunsch und Drachen üben")
    parser.add_argument("--minutes", type=float, default=1e9, help="Zeitlimit für diesen Aufruf")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    args = parser.parse_args()
    changes = read_changes(parser, args.set)
    run(args.name, args.minutes, lambda: Practice(args.name, changes, args.workers, args.rounds, args.worlds, args.wishes),
        lambda training: training.step() if training.rounds < args.rounds else None)


if __name__ == "__main__":
    main()
