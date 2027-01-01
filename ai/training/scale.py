"""
Misst Spieler auf einer Skala von Zufall (0) bis Hellseher (100), in zwei Disziplinen: Punkte je Runde und gewonnene Partien. Ein Platz wird
geprüft, auf den drei anderen sitzt die KI am Tisch. Alle geprüften Spieler bekommen dieselben Karten. Läuft auch als Job für die Nodes
(script = scale.py, siehe pack.py).

Aufruf: python ai/training/scale.py <Name> --who <Lauf oder Agent> [--kind agent|trials|cheater|oracle] [--first 0] [--rounds 1000]
        [--budget 30] [--workers 8]

Schreibt metrics.jsonl; der letzte Eintrag enthält je Paar von Partien [gewonnen, Summe der Punkte, Runden].
"""

import argparse
import json
import os
import platform
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

import config
from lib.net import own_nets
from lib.scale import AGENT, CHEATER, ORACLE, TRIALS, play_games
from measure import REFERENCE, as_second, load, load_any
from train import lower_priority

KINDS = {"agent": AGENT, "trials": TRIALS, "cheater": CHEATER, "oracle": ORACLE}
"""Arten von Spielern."""


def summarize(pairs: np.ndarray) -> dict:
    """
    Fasst Partien zusammen.

    :param pairs: Ergebnis von play_games().
    :return: won = gewonnene Partien in Prozent, points = Punkte je Runde, jeweils mit Standardfehler.
    """
    won, points, rounds = pairs[:, 0] * 50.0, pairs[:, 1], pairs[:, 2]
    mean = points.sum() / rounds.sum()
    spread = (points - mean * rounds).std() / rounds.mean() / len(pairs) ** 0.5
    return {"won": [round(float(won.mean()), 2), round(float(won.std() / len(won) ** 0.5), 2)], "points": [round(float(mean), 2), round(float(spread), 2)]}


def main() -> None:
    """
    Spielt und schreibt das Ergebnis.
    """
    parser = argparse.ArgumentParser(description="Skala von Zufall bis Hellseher")
    parser.add_argument("name", help="Name des Laufs, muss mit scale beginnen")
    parser.add_argument("--who", required=True, help="Lauf oder Agent auf dem geprüften Platz")
    parser.add_argument("--kind", choices=KINDS, default="agent")
    parser.add_argument("--first", type=int, default=0, help="Nummer des ersten Paars von Partien")
    parser.add_argument("--rounds", type=int, default=1000, help="Zahl der Partien")
    parser.add_argument("--budget", type=int, default=30, help="bei trials: Probespiele je Zug")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    parser.add_argument("--set", nargs="*", help="gibt node.py mit, hier ohne Bedeutung")
    args = parser.parse_args()
    if not args.name.startswith("scale"):
        parser.error("Der Name muss mit scale beginnen, damit kein Training überschrieben wird")
    lower_priority()
    (table, other), (own, row) = load(REFERENCE), load_any(args.who)
    nets = own_nets(table, own or table)
    path = Path(config.DATA_PATH, "training", args.name)
    path.mkdir(parents=True, exist_ok=True)
    settings = {key: getattr(args, key) for key in ("who", "kind", "first", "budget")} | {"table": REFERENCE, "machine": platform.node()}
    (path / "config.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")

    def task(number: int) -> np.ndarray:
        """Ein Paar von Partien."""
        return play_games(number, 1, nets, KINDS[args.kind], as_second(row), other, 6, args.budget, 2.5)

    play_games(0, 0, nets, KINDS[args.kind], as_second(row), other, 6, args.budget, 2.5)  # übersetzen
    start, parts, shown = time.time(), [], time.time()
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = [pool.submit(task, args.first + i) for i in range(args.rounds // 2)]
        for job in as_completed(jobs):
            parts.append(job.result())
            if time.time() - shown > 60 or len(parts) == len(jobs):
                shown = time.time()
                entry = {"iteration": len(parts), "rounds": 2 * len(parts), "seconds": round(shown - start, 1), "time": round(shown),
                         **summarize(np.concatenate(parts))}
                print(entry, flush=True)
                if len(parts) == len(jobs):
                    entry["pairs"] = np.concatenate([job.result() for job in jobs]).tolist()
                with open(path / "metrics.jsonl", "a", encoding="utf-8") as file:
                    file.write(json.dumps(entry) + "\n")


if __name__ == "__main__":
    main()
