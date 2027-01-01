"""
Versuch: Wie viel schneller lernt ein Netz, wenn mehrere Rechner gemeinsam daran rechnen? Ein Rechner spielt dafür alle Nodes nacheinander.

Jeder Node macht einen Durchlauf mit eigenen Runden, danach werden die Gewichte aller Nodes gemittelt und an alle verteilt.
Die Messwerte stehen wie bei train.py in data/training/<Name>/metrics.jsonl; seconds ist die Zeit, die der Cluster gebraucht hätte
(Mittel der Nodes, ohne Messen und Übertragen).

Aufruf: python ai/training/cluster_test.py <Name> --rounds 320000 [--nodes 4] [--mix 1] [--set ...]
        --mix: Durchläufe zwischen zwei Mischungen. --rounds: Runden je Node. --set wie bei train.py, measure_every = Durchläufe zwischen zwei Messungen.
"""

import argparse
import json
import os
import time

import torch

import train
from train import DEFAULTS, Training, run

NEVER = 10 ** 9
"""So viele Durchläufe macht kein Lauf: Die Nodes messen nicht selbst."""


class Cluster:
    """Mehrere Nodes auf einem Rechner."""

    def __init__(self, name: str, changes: dict, workers: int, nodes: int, mix: int):
        """
        :param nodes: Zahl der Nodes.
        :param mix: Durchläufe zwischen zwei Mischungen.
        """
        humans = []
        original = train.HumanGames

        def shared(pool):
            """Die Partien der Menschen liegen nur einmal im Speicher."""
            if not humans:
                humans.append(original(pool))
            return humans[0]

        train.HumanGames = shared
        self.mix, self.every = mix, changes.pop("measure_every", 2)
        self.nodes = [Training(name, changes | {"measure_every": NEVER}, workers) for _ in range(nodes)]
        self.save = self.nodes[0].save
        for node in self.nodes:
            node.save = lambda keep: None
            # Alle beginnen gleich
            node.net.load_state_dict(self.nodes[0].net.state_dict())
            node.average.load_state_dict(self.nodes[0].average.state_dict())

    def share(self) -> None:
        """Mittelt die Gewichte aller Nodes."""
        for kind in ("net", "average"):
            states = [getattr(node, kind).state_dict() for node in self.nodes]
            mean = {key: torch.stack([state[key] for state in states]).mean(0) for key in states[0]}
            for node in self.nodes:
                getattr(node, kind).load_state_dict(mean)

    def step(self) -> dict:
        """
        Ein Durchlauf aller Nodes, dann mischen und ab und zu messen.

        :return: Messwerte für metrics.jsonl.
        """
        entries = [node.step() for node in self.nodes]
        first = self.nodes[0]
        measure = first.iteration % self.every == 0
        if first.iteration % self.mix == 0:
            self.share()
        entry = {key: round(sum(e[key] for e in entries) / len(entries), 2) for key in entries[0]}
        entry |= {"iteration": first.iteration, "rounds": first.rounds}
        if measure:
            # Gemessen wird immer das gemeinsame Netz, auch wenn die Nodes noch nicht mischen
            own = first.average.state_dict()
            states = [node.average.state_dict() for node in self.nodes]
            own = {key: value.clone() for key, value in own.items()}
            first.average.load_state_dict({key: torch.stack([state[key] for state in states]).mean(0) for key in own})
            entry["match"] = first.measure()
            first.average.load_state_dict(own)
        if first.iteration % self.mix == 0:
            self.save(measure)
        return entry | {"time": round(time.time())}


def main() -> None:
    """
    Rechnet einen Versuch.
    """
    parser = argparse.ArgumentParser(description="Gemeinsames Lernen mehrerer Nodes nachspielen")
    parser.add_argument("name")
    parser.add_argument("--rounds", type=int, required=True)
    parser.add_argument("--nodes", type=int, default=1)
    parser.add_argument("--mix", type=int, default=1)
    parser.add_argument("--set", nargs="*", default=[], metavar="NAME=WERT")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = parser.parse_args()
    changes = {name: value if isinstance(DEFAULTS[name], str) else json.loads(value) for name, value in (item.split("=", 1) for item in args.set)}
    run(args.name, 1e9, lambda: Cluster(args.name, changes, args.workers, args.nodes, args.mix),
        lambda cluster: cluster.step() if cluster.nodes[0].rounds < args.rounds else None)


if __name__ == "__main__":
    main()
