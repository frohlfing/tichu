"""
Misst ein Netz genau: Punkte je Runde und gewonnene Partien gegen die Referenz, gegen einen anderen Lauf oder gegen einen
der Agenten ohne Netz.

Aufruf: python ai/training/measure.py <Lauf> [--against <Lauf oder Agent>] [--rounds 1000000] [--deals 9000] [--games 3000] [--workers 6]
"""

import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch

import config
from lib.net import engine_weights, own_nets
from lib.play import HEURISTIC, HEURISTIC_V2, RANDOM, STATISTIC_V1, STATISTIC_V2, duel, full_agent, win_games

REFERENCE = "nnet-316k-v3-avg"
"""Maßstab für alle Messungen seit Generation 5: der Endgewinner von Generation 4. Bis dahin war es behavior-selfplay-279k-v2."""

AGENTS = {"random-v1": RANDOM, "statistik-v1": STATISTIC_V1, "statistik-v2": STATISTIC_V2,
          "heuristik-v1": HEURISTIC, "heuristik-v2": HEURISTIC_V2}
"""Die Agenten ohne Netz."""


def load(name: str, rounds: int | None = None) -> tuple:
    """
    Lädt ein Netz.

    :param rounds: Statt des letzten Stands der letzte gespeicherte mit höchstens so vielen gelernten Runden.
    :return: Gemittelte Gewichte und was das Netz entscheidet (full_agent() für Netz 0).
    """
    path = Path(config.DATA_PATH, "training", name)
    if rounds is None:
        average = torch.load(path / "state.pt", weights_only=True)["average"]
    else:
        lines = [json.loads(line) for line in (path / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
        files = [path / "nets" / f"{entry['iteration']:06}.pt" for entry in lines if entry["rounds"] <= rounds]
        average = torch.load([file for file in files if file.exists()][-1], weights_only=True)
    settings = json.loads((path / "config.json").read_text(encoding="utf-8"))
    return engine_weights(average, settings.get("open", False)), full_agent(0, settings.get("whole", False),
                                                       settings.get("bombs", "net"))


def load_any(name: str, rounds: int | None = None) -> tuple:
    """Wie load(), auch für die Agenten ohne Netz; die brauchen keine Gewichte (None)."""
    return (None, full_agent(AGENTS[name])) if name in AGENTS else load(name, rounds)


def as_second(row: np.ndarray) -> np.ndarray:
    """Dieselbe Aufteilung für Netz 1."""
    return np.where(row >= 0, 1, row)


def play_match(pool: ThreadPoolExecutor, workers: int, nets: tuple, a: np.ndarray, b: np.ndarray, deals: int,
               games: int, partner: np.ndarray | None = None) -> dict:
    """
    Lässt Agent a gegen b antreten.

    :param nets: Die Netze 0 und 1, bei Bedarf 2 für den Partner.
    :param a: Agent je Art der Entscheidung, ebenso b.
    :param deals: Kartenverteilungen, jede wird zweimal gespielt.
    :param games: Ganze Partien.
    :param partner: Agent je Art der Entscheidung für den Partner von a, None = ebenfalls a.
    :return: points und won = [Wert, Standardfehler] aus Sicht von a, won in Prozent; tichus = Ansagen von a [klein, davon
             geschafft, groß, davon geschafft], deals = gespielte Kartenverteilungen.
    """
    partner = a if partner is None else partner
    first = [pool.submit(duel, deals // workers, random.getrandbits(31), own_nets(*nets), a, b, partner) for _ in range(workers)]
    second = [pool.submit(win_games, games // workers, random.getrandbits(31), own_nets(*nets), a, b, partner) for _ in range(workers)]
    points = np.concatenate([job.result()[0] for job in first])
    won = 100 * np.concatenate([job.result() for job in second])
    return {"points": mean_error(points), "won": mean_error(won),
            "tichus": sum(job.result()[1] for job in first)[0].tolist(), "deals": len(points)}


def mean_error(values: np.ndarray) -> list:
    """Mittelwert und Standardfehler."""
    return [round(float(values.mean()), 2), round(float(values.std() / len(values) ** 0.5), 2)] if len(values) else [0, 0]


def main() -> None:
    """
    Misst und gibt das Ergebnis aus.
    """
    parser = argparse.ArgumentParser(description="Netz genau messen")
    parser.add_argument("name", help="Name des Laufs oder Agenten")
    parser.add_argument("--against", default=REFERENCE, help="Gegner statt der Referenz")
    parser.add_argument("--rounds", type=int, help="älterer Stand des Laufs: höchstens so viele gelernte Runden")
    parser.add_argument("--deals", type=int, default=9000, help="Kartenverteilungen, jede wird zweimal gespielt")
    parser.add_argument("--games", type=int, default=3000, help="ganze Partien")
    parser.add_argument("--workers", type=int, default=6, help="Threads")
    parser.add_argument("--alone", action="store_true", help="der Partner ist ebenfalls der Gegner, nur ein Platz wird gemessen")
    args = parser.parse_args()
    (net, row), (other, second) = load_any(args.name, args.rounds), load_any(args.against)
    second = as_second(second)
    # Ohne Netz bleibt sein Platz ungenutzt; ganz leer darf er für Numba nicht sein.
    spare = net or other or load(REFERENCE)[0]
    net, other = net or spare, other or spare
    with ThreadPoolExecutor(args.workers) as pool:
        result = play_match(pool, args.workers, (net, other), row, second, args.deals, args.games, second if args.alone else None)
    (points, error), (won, won_error) = result["points"], result["won"]
    print(f"{args.name}{' allein' if args.alone else ''} gegen {args.against}: {won:.1f} ± {won_error:.1f} % der Partien gewonnen, "
          f"{points:+.1f} ± {error:.1f} Punkte je Runde")


if __name__ == "__main__":
    main()
