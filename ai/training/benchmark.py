"""
Misst, wie lange ein Node für das Training braucht, in Millisekunden pro Runde: spielen, Abweichungen suchen, den Lehrer
fragen und lernen, mit den Einstellungen von nnet-316k-v6a. Gemessen wird in kleineren Durchläufen als beim echten Training,
alle Anteile sind im selben Verhältnis verkleinert. Der erste Durchlauf zählt nicht, darin wird das Programm übersetzt.

Als Job für die Nodes: script = benchmark.py, siehe pack.py. Das Ergebnis steht in metrics.jsonl.

Aufruf: python ai/training/benchmark.py <Name> [--size 2000] [--count 5] [--workers 8]
"""

import argparse
import json
import os
import platform
import time
from pathlib import Path

import torch

import config
import train

SETTINGS = {
    "sizes": [512, 128, 64], "bombs": "net", "start": "nnet-316k-v3-avg", "epsilon": 0.02, "trace": 0.5, "humans": 0.1,
    "judge": "human-316k-v3", "cases": [3, 20, 21, 22, 24, 25, 26, 27], "corrections": 0.03, "rate": 0.0003, "halving": 325000,
    "inputs": 472, "teacher": "teacher-402k-v2", "advice": 1.0, "measure_every": 10 ** 9, "note": "Benchmark, kein Training",
}
"""Einstellungen von nnet-316k-v6a, ohne Messung der Spielstärke."""


def main() -> None:
    """
    Misst diesen Rechner.
    """
    parser = argparse.ArgumentParser(description="Tempo des Trainings messen")
    parser.add_argument("name", help="Name des Laufs, z. B. benchmark-minint")
    parser.add_argument("--size", type=int, default=2000, help="Runden je Durchlauf")
    parser.add_argument("--count", type=int, default=5, help="gemessene Durchläufe")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    parser.add_argument("--rounds", type=int, help="gibt node.py mit, hier ohne Bedeutung")
    parser.add_argument("--set", nargs="*", help="gibt node.py mit, hier ohne Bedeutung")
    args = parser.parse_args()

    # Diese Mengen gelten je Durchlauf zu 8000 Runden
    share = args.size / train.DEFAULTS["rounds"]
    for name in ("HUMAN_PARTS", "CORRECTION_ROUNDS", "ADVICE_ROUNDS"):
        setattr(train, name, max(args.workers, round(getattr(train, name) * share)))

    path = Path(config.DATA_PATH, "training", args.name)
    if not args.name.startswith("benchmark"):
        parser.error("Der Name muss mit benchmark beginnen, damit kein Training überschrieben wird")
    (path / "state.pt").unlink(missing_ok=True)  # immer von vorn, auch nach einem Abbruch
    train.lower_priority()
    training = train.Training(args.name, SETTINGS | {"rounds": args.size}, args.workers)
    times, before = [], 0.0
    for number in range(args.count + 1):
        rounds = training.rounds
        training.step()
        passed, before = training.seconds - before, training.seconds
        time_per_round = 1000 * passed / (training.rounds - rounds)
        print(f"Durchlauf {number}: {time_per_round:.2f} ms pro Runde{'' if number else ' (zählt nicht)'}", flush=True)
        if number:
            times.append(time_per_round)
    card = torch.cuda.get_device_name() if training.device == "cuda" else ""
    entry = {"iteration": args.count, "rounds": training.rounds, "machine": platform.node(), "device": card or "CPU", "workers": args.workers,
             "min": round(min(times), 2), "average": round(sum(times) / len(times), 2), "max": round(max(times), 2), "time": round(time.time())}
    (path / "metrics.jsonl").write_text(json.dumps(entry) + "\n", encoding="utf-8")
    print(entry)


if __name__ == "__main__":
    main()
