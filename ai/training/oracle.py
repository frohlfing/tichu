"""
Misst den Hellseher (lib/oracle.py): einer am Tisch, die drei anderen sind das faire Netz. Zum Vergleich spielt der Schummler dieselben Karten auf
demselben Platz. Läuft auch als Job für die Nodes (script = oracle.py, siehe pack.py).

Aufruf: python ai/training/oracle.py <Name> [--net nnet-316k-v6-avg] [--cheater cheater-402k-v3a] [--rounds 2000] [--look 1] [--workers 8]
"""

import argparse
import json
import os
import platform
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

import config
from lib.oracle import duel
from measure import load, mean_error
from train import lower_priority

SIZE = 2
"""Verteilungen je Aufgabe eines Threads."""


def main() -> None:
    """
    Lässt den Hellseher spielen und schreibt metrics.jsonl.
    """
    parser = argparse.ArgumentParser(description="Hellseher messen")
    parser.add_argument("name", help="Name des Laufs, muss mit oracle beginnen")
    parser.add_argument("--net", default="nnet-316k-v6-avg", help="Lauf, dessen Netz auf den anderen Plätzen spielt")
    parser.add_argument("--cheater", default="cheater-402k-v3a", help="Lauf des Schummlers")
    parser.add_argument("--rounds", type=int, default=2000, help="Verteilungen, jede einmal in jedem Team")
    parser.add_argument("--look", type=int, choices=(1, 2), default=1, help="so viele eigene Züge im Voraus probieren")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    parser.add_argument("--set", nargs="*", help="gibt node.py mit, hier ohne Bedeutung")
    args = parser.parse_args()
    if not args.name.startswith("oracle"):
        parser.error("Der Name muss mit oracle beginnen, damit kein Training überschrieben wird")
    lower_priority()
    nets = (load(args.net)[0], load(args.cheater)[0])
    path = Path(config.DATA_PATH, "training", args.name)
    path.mkdir(parents=True, exist_ok=True)
    settings = {"net": args.net, "cheater": args.cheater, "look": args.look, "machine": platform.node()}
    (path / "config.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    duel(1, 1, nets, args.look)  # übersetzen
    start, parts, shown = time.time(), [], time.time()
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = [pool.submit(duel, SIZE, random.getrandbits(31), nets, args.look) for _ in range(args.rounds // SIZE)]
        for job in as_completed(jobs):
            parts.append(job.result())
            if time.time() - shown > 60 or len(parts) == len(jobs):
                shown = time.time()
                points, counts = np.concatenate([part[0] for part in parts]), sum(part[2] for part in parts)
                entry = {"iteration": len(parts), "rounds": SIZE * len(parts), "seconds": round(shown - start, 1), "time": round(shown),
                         "match": {"points": mean_error(points[:, 0]), "tichus": sum(part[1] for part in parts).tolist()},
                         "cheater": mean_error(points[:, 1]), "gain": mean_error(points[:, 0] - points[:, 1]),
                         "changed": round(int(counts[0]) / 2 / SIZE / len(parts), 2), "unexpected": int(counts[1])}
                with open(path / "metrics.jsonl", "a", encoding="utf-8") as file:
                    file.write(json.dumps(entry) + "\n")
                print(entry, flush=True)


if __name__ == "__main__":
    main()
