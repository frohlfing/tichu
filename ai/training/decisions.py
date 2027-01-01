"""
Misst, wie gut ein Netz die einzelnen Arten von Entscheidungen trifft. Es spielt gegen sich selbst, bei einem Team trifft
aber ein anderer Agent genau eine Art von Entscheidung, zum Beispiel das Schupfen. Der Vorsprung des unveränderten Teams
zeigt, wie viel besser das Netz sie trifft. Entscheidungen, die bei beiden derselbe trifft, entfallen. Schreibt
data/training/<Name>/decisions.json, bei Agenten ohne Netz decisions in versions.json; zu sehen auf public/dev/report/training.php.

Aufruf: python ai/training/decisions.py <Name> [--by heuristik-v1] [--rounds 1000000] [--deals 12000] [--games 3000] [--workers 8]
        --by nennt den anderen Agenten: einen aus measure.py oder ein anderes Netz.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import config
from lib.play import full_agent
from measure import AGENTS, REFERENCE, as_second, load, load_any, play_match

KINDS = ("großes Tichu", "Schupfen", "kleines Tichu", "Zug", "Wunsch", "Drache verschenken", "Bombe außer der Reihe")
"""Arten von Entscheidungen, Reihenfolge wie in lib/play.py."""


def main() -> None:
    """
    Misst jede Art und speichert die Ergebnisse.
    """
    parser = argparse.ArgumentParser(description="Entscheidungen einzeln messen")
    parser.add_argument("name", help="Name des Laufs oder Agenten")
    parser.add_argument("--by", default="heuristik-v1", help="wer die eine Entscheidung stattdessen trifft")
    parser.add_argument("--rounds", type=int, help="älterer Stand des Laufs: höchstens so viele gelernte Runden")
    parser.add_argument("--deals", type=int, default=12000, help="Kartenverteilungen, jede wird zweimal gespielt")
    parser.add_argument("--games", type=int, default=3000, help="ganze Partien")
    parser.add_argument("--workers", type=int, default=8, help="Threads")
    args = parser.parse_args()
    net, row = load_any(args.name, args.rounds)
    net = net or load(REFERENCE)[0]  # ohne Netz bleibt sein Platz ungenutzt, leer darf er für Numba nicht sein
    if args.by in AGENTS:
        other, replacement = net, full_agent(AGENTS[args.by])
    else:
        other, replacement = load(args.by)
        replacement = as_second(replacement)
    result = {"by": args.by, "rounds": args.rounds, "kinds": {}}
    with ThreadPoolExecutor(args.workers) as pool:
        for kind, text in enumerate(KINDS):
            if row[kind] == replacement[kind]:
                continue
            changed = row.copy()
            changed[kind] = replacement[kind]
            match = play_match(pool, args.workers, (net, other), row, changed, args.deals, args.games)
            result["kinds"][text] = {"points": match["points"], "won": match["won"]}
            (points, error), (won, won_error) = match["points"], match["won"]
            print(f"{text:24}{points:+6.1f} ± {error:.1f} Punkte je Runde, {won:.1f} ± {won_error:.1f} % der Partien",
                  flush=True)
    if args.name in AGENTS:
        file = Path(config.DATA_PATH, "training", "versions.json")
        versions = json.loads(file.read_text(encoding="utf-8"))
        next(agent for agent in versions if agent["name"] == args.name)["decisions"] = [result]
        file.write_text(json.dumps(versions, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    file = Path(config.DATA_PATH, "training", args.name, "decisions.json")
    old = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
    others = [entry for entry in old if (entry["by"], entry.get("rounds")) != (args.by, args.rounds)]
    file.write_text(json.dumps([*others, result], ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
