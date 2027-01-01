"""
Mittelt die Gewichte mehrerer Läufe, die vom selben Netz aus weitergelernt haben, und legt das Ergebnis als eigenen Lauf ab. Gemittelt
und gemessen wird auch zu jedem früheren Zeitpunkt, von dem alle Läufe ihren Stand gespeichert haben; das ergibt die Kurve.

Aufruf: python ai/training/average.py <neuer Name> <Lauf> <Lauf> ... [--workers 10]
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import torch

import config
from lib.features import OPEN_CARDS
from lib.net import engine_weights, widen
from lib.play import full_agent
from measure import REFERENCE, as_second, load, play_match


def mean(states: list, inputs: int) -> dict:
    """Mittelwert der Gewichte; Läufe mit weniger Eingaben bekommen für die fehlenden das Gewicht 0."""
    states = [widen(state, inputs) for state in states]
    return {key: sum(state[key] for state in states) / len(states) for key in states[0]}


def main() -> None:
    """
    Mittelt, misst und speichert.
    """
    parser = argparse.ArgumentParser(description="Gewichte mehrerer Läufe mitteln")
    parser.add_argument("name", help="Name des neuen Laufs")
    parser.add_argument("runs", nargs="+", help="Läufe")
    parser.add_argument("--workers", type=int, default=10, help="Threads")
    args = parser.parse_args()
    root = Path(config.DATA_PATH, "training")
    settings = [json.loads((root / run / "config.json").read_text(encoding="utf-8")) for run in args.runs]
    widest = max(settings, key=lambda s: s["inputs"])
    sees_all = widest.get("open", False)
    inputs = widest["inputs"] + widest.get("gru", 0) + OPEN_CARDS * sees_all
    if len({s["start"] for s in settings}) > 1:
        raise SystemExit("Die Läufe haben nicht dasselbe Ausgangsnetz.")
    lines = [json.loads(line) for line in (root / args.runs[0] / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    reference, row = load(REFERENCE)
    metrics = []
    with ThreadPoolExecutor(args.workers) as pool:
        for line in lines:
            files = [root / run / "nets" / f"{line['iteration']:06}.pt" for run in args.runs]
            if not all(file.exists() for file in files):
                continue
            net = engine_weights(mean([torch.load(file, weights_only=True) for file in files], inputs), sees_all)
            match = play_match(pool, args.workers, (net, reference), full_agent(0, True, "net"), as_second(row),
                               widest["deals"], widest["games"])
            metrics.append({"iteration": line["iteration"], "rounds": line["rounds"], "match": match, "seconds": line["seconds"]})
            print(line["rounds"], match["won"], match["points"], flush=True)
    if not metrics or metrics[-1]["rounds"] < lines[-1]["rounds"]:
        metrics.append({key: lines[-1][key] for key in ("iteration", "rounds", "seconds")})
    now = round(time.time())
    average = mean([torch.load(root / run / "state.pt", weights_only=True)["average"] for run in args.runs], inputs)
    path = root / args.name
    path.mkdir()
    note = {"note": "Mittelwert der Gewichte von " + ", ".join(args.runs)}
    (path / "config.json").write_text(json.dumps(widest | note, indent=2, ensure_ascii=False), encoding="utf-8")
    (path / "metrics.jsonl").write_text("".join(json.dumps(m | {"time": now}) + "\n" for m in metrics), encoding="utf-8")
    torch.save({"average": average, "progress": [lines[-1]["iteration"], lines[-1]["rounds"], 0, lines[-1]["seconds"]]}, path / "state.pt")


if __name__ == "__main__":
    main()
