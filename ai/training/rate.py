"""
Bewertet ein Netz für das Dashboard (public/dev/report/index.php), nur mit Partien, die es im Training nie gesehen hat:
- Menschlichkeit: Entscheidungen guter Spieler aus data/training/bsw-sample-check.npz (prepare.py). Der Fehler geht von 0 (wählt immer
  das Übliche) bis 1 (nie). Was üblich ist und wie einig sich Menschen sind, schätzt der Menschenkenner.
- Spielstärke: ganze Partien mit neu gemischten Karten gegen die Referenz, den Menschenkenner und die beiden Heuristiken.
Schreibt data/training/<Name>/rating.json.

Aufruf: python ai/training/rate.py <Name> [--games 4000] [--workers 6]
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import torch

import config
from lib.human import SHARE, HumanGames, batches, table, unity
from lib.net import ValueNet
from measure import REFERENCE, as_second, load, load_any, play_match

JUDGE = "human-316k-v3"
"""Der Menschenkenner."""


def load_net(name: str) -> ValueNet:
    """Das gemittelte Netz eines Laufs."""
    path = Path(config.DATA_PATH, "training", name)
    settings = json.loads((path / "config.json").read_text(encoding="utf-8"))
    net = ValueNet(settings["sizes"], settings.get("inputs", 400), settings.get("notes", True), settings.get("gru", 0), settings.get("open", False)).requires_grad_(False)
    net.load_state_dict(torch.load(path / "state.pt", weights_only=True)["average"])
    return net


def rate_choices(data: tuple, net: ValueNet, judge: ValueNet) -> list:
    """
    Vergleicht die Wahl eines Netzes mit der üblichen.

    :param data: Entscheidungen aus HumanGames.load().
    :return: Fehler von 0 bis 1, Standardfehler.
    """
    weights, wrong = [], []
    for xs, grid, _ in batches(data, 768, False):
        usual, values = table(judge, xs, grid), table(net, xs, grid)
        choice = values.argmax(1)
        weights.append(unity(usual))
        # Gleichwertige Möglichkeiten, etwa zwei Karten desselben Rangs, sind genauso üblich.
        wrong.append(usual.max(1).values - usual.gather(1, choice[:, None])[:, 0] > 1e-5)
    weight, miss = torch.cat(weights).double(), torch.cat(wrong).double()
    error = float((weight * miss).sum() / weight.sum())
    spread = float((weight * (miss - error)).square().sum().sqrt() / weight.sum())
    return [round(error, 4), round(spread, 4)]


def main() -> None:
    """
    Bewertet und speichert.
    """
    parser = argparse.ArgumentParser(description="Netz für das Dashboard bewerten")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--games", type=int, default=4000, help="ganze Partien je Gegner")
    parser.add_argument("--workers", type=int, default=6, help="Threads")
    args = parser.parse_args()
    judge = load_net(JUDGE)
    with ThreadPoolExecutor(args.workers) as pool:
        humans = HumanGames(pool, "bsw-sample-check.npz")
        rounds = len(humans.data["score"])
        data = humans.load(range(0, rounds, SHARE))
        result = {"time": int(time.time()), "rounds": rounds, "choices": len(data[1]), "judge": JUDGE, "reference": REFERENCE,
                  "error": {name: rate_choices(data, load_net(name), judge) for name in (args.name, REFERENCE, JUDGE)},
                  "games": args.games // args.workers * args.workers, "won": {}}
        print("Fehler:", result["error"], flush=True)
        net, row = load(args.name)
        for name in (REFERENCE, JUDGE, "heuristik-v2", "heuristik-v1"):
            other, second = load_any(name)
            match = play_match(pool, args.workers, (net, other or net), row, as_second(second), args.workers, args.games)
            result["won"][name] = match["won"]
            print(f"gegen {name}: {match['won'][0]:.1f} ± {match['won'][1]:.1f} % der Partien gewonnen", flush=True)
    file = Path(config.DATA_PATH, "training", args.name, "rating.json")
    file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
