"""
Misst den Probespieler (lib/montecarlo.py). Gegner ist das Netz, das er auch in seinen Probespielen einsetzt. Läuft auch als Job für die
Nodes (script = montecarlo.py, siehe pack.py); dann steht das Ergebnis unter dem Namen des Jobs.

Aufruf: python ai/training/montecarlo.py <Name> --what check
        python ai/training/montecarlo.py <Name> --what collect --rounds 2400 [--share 0.2] [--top 12] [--count 30]
        python ai/training/montecarlo.py <Name> --what play --rounds 400 [--top 6] [--budget 90] [--limit 2.5]
        python ai/training/montecarlo.py <Name> --what games --rounds 500 [--top 6] [--budget 90] [--limit 2.5]
        python ai/training/montecarlo.py <Name> --what watch --rounds 1000 [--top 6] [--budget 30] [--limit 2.5]
        python ai/training/montecarlo.py <Name> --what human --rounds 1000 [--top 6] [--budget 30] [--limit 2.5]
        dazu je [--net nnet-316k-v6-avg] [--workers 8]

collect sammelt Entscheidungen in state.pt, play lässt ihn einzelne Runden spielen, games ganze Partien; beide schreiben metrics.jsonl.
Bei games zählt rounds die Partien, und der letzte Eintrag enthält blocks: gewonnene Partien je Block, in der Reihenfolge der Blöcke.
watch zählt in Runden mit vier Probespielern die Kriterien (criteria.py): je Kriterium [traf zu, davon unüblich gewählt]. human misst den Fehler
von 0 (menschlich) bis 1 wie rate.py an Runden der Brettspielwelt.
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
import torch

import config
from criteria import watch
from lib import engine as e
from lib.criteria import TEXTS
from lib.human import FIELDS, SHARE, HumanGames, batches, first_rows, replay, table, unity
from lib.montecarlo import check_deals, check_step, choose, collect, duel, win_games
from lib.net import own_nets
from lib.play import make_seats
from measure import load, mean_error
from rate import JUDGE, load_net
from train import lower_priority

SIZE, GAMES = 2, 10
"""Runden bzw. ganze Partien je Aufgabe eines Threads."""


def pack(found: dict) -> dict:
    """
    Verkleinert die gesammelten Entscheidungen, denn der Server nimmt höchstens 16 MB je Datei an.

    :return: results nur für die vorhandenen Züge, der Reihe nach, in Schritten von 5 Punkten.
    """
    results = (found["results"][~torch.isnan(found["values"])] / 5).round().clamp(-127, 127).to(torch.int8)
    return found | {"results": results, "values": found["values"].float(), "truth": found["truth"].float()}


def measure_error(args: argparse.Namespace, nets: tuple, pool: ThreadPoolExecutor) -> dict:
    """
    Misst, wie oft er anders wählt, als es gute Spieler üblicherweise tun, zum Vergleich auch sein Netz allein; siehe rate.py.

    :return: error = Fehler und Standardfehler, alone = dasselbe für das Netz allein, change = Unterschied und Standardfehler,
             choices = Entscheidungen, tried = davon mit Probespielen geprüft, other = davon anders gewählt als das Netz.
    """
    humans, judge, net = HumanGames(pool, "bsw-sample-check.npz"), load_net(JUDGE), load_net(args.net)

    def task(a: int) -> tuple:
        """Ein Teil zu SHARE Runden: je Entscheidung Gewicht und ob das Netz bzw. der Probespieler Unübliches wählt."""
        b = min(a + SHARE, len(humans.data["score"]))
        states = np.zeros(((b - a) * 100 + 1000, e.SIZE + 1), np.int64)
        xs, sizes, ys, kinds, _ = replay(a, *(humans.data[name][a:b] for name in FIELDS), humans.data["moves"][humans.offsets[a]:humans.offsets[b]],
                                         np.zeros((len(TEXTS), 2), np.int64), states)
        own = states[:len(sizes), e.SIZE] == 1
        chosen = choose(states[:len(sizes)][own], xs[np.repeat(own, sizes)], sizes[own], a, nets, args.top, args.budget, args.limit)
        usual, values = [], []
        for rows, grid, _ in batches((xs, sizes, ys), 768, False):
            usual.append(table(judge, rows, grid))
            values.append(table(net, rows, grid))
        usual, alone = torch.cat(usual), torch.cat(values).argmax(1).numpy()
        picked = alone.copy()
        # Gleich bewertete Möglichkeiten zählen nicht als andere Wahl
        picked[own] = np.where((chosen[:, 1] >= 0) & (chosen[:, 1] != chosen[:, 0]), chosen[:, 1], alone[own])
        odd = [(usual.max(1).values - usual.gather(1, torch.from_numpy(choice)[:, None])[:, 0] > 1e-5).double().numpy() for choice in (alone, picked)]
        return unity(usual).double().numpy(), *odd, own, picked != alone

    parts = list(pool.map(task, range(0, min(args.rounds, len(humans.data["score"])), SHARE)))
    weight, alone, odd, own, other = (np.concatenate([part[i] for part in parts]) for i in range(5))

    def mean(values: np.ndarray) -> list:
        """Gewichtetes Mittel und Standardfehler."""
        value = (weight * values).sum() / weight.sum()
        return [round(float(value), 4), round(float(np.sqrt(np.square(weight * (values - value)).sum()) / weight.sum()), 4)]

    return {"error": mean(odd), "alone": mean(alone), "change": mean(odd - alone), "choices": len(weight), "tried": int(own.sum()),
            "other": int(other.sum())}


def main() -> None:
    """
    Prüft, sammelt oder spielt.
    """
    parser = argparse.ArgumentParser(description="Probespieler messen")
    parser.add_argument("name", help="Name des Laufs, muss mit montecarlo beginnen")
    parser.add_argument("--what", choices=("check", "collect", "play", "games", "watch", "human"), required=True)
    parser.add_argument("--net", default="nnet-316k-v6-avg", help="Lauf, dessen Netz spielt")
    parser.add_argument("--rounds", type=int, default=400, help="Runden, bei play jede zweimal mit vertauschten Teams; bei games die Zahl der Partien")
    parser.add_argument("--share", type=float, default=0.2, help="Anteil der geprüften Züge")
    parser.add_argument("--count", type=int, default=30, help="bei collect: Probespiele je Zug")
    parser.add_argument("--budget", type=int, default=90, help="bei play, games, watch und human: Probespiele je Entscheidung")
    parser.add_argument("--top", type=int, default=6, help="so viele Züge prüfen")
    parser.add_argument("--limit", type=float, default=2.5, help="nötiger Vorteil in Standardfehlern")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    parser.add_argument("--set", nargs="*", help="gibt node.py mit, hier ohne Bedeutung")
    args = parser.parse_args()
    if not args.name.startswith("montecarlo"):
        parser.error("Der Name muss mit montecarlo beginnen, damit kein Training überschrieben wird")
    lower_priority()
    net, row = load(args.net)
    nets, seats = (net,), make_seats(0, row, row, row)
    if args.what == "check":
        print("Runden mit anderem Ausgang als bei play_round():", check_step(200, 1, nets))
        tested, wrong, other, same = check_deals(100, 1, nets)
        print(f"Verteilungen geprüft {tested}, falsch {wrong}, andere Karten als in Wahrheit {other}, unabhängig von den echten Händen {same}")
        return

    path = Path(config.DATA_PATH, "training", args.name)
    path.mkdir(parents=True, exist_ok=True)
    settings = {key: getattr(args, key) for key in ("what", "net", "count", "budget", "top", "limit", "share")} | {"machine": platform.node()}
    (path / "config.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    play, whole = args.what == "play", args.what == "games"
    block = GAMES if whole else SIZE

    def task(size: int, count: int, budget: int) -> tuple:
        """Eine Aufgabe für einen Thread."""
        seed = random.getrandbits(31)
        if whole:
            return (win_games(size, seed, nets, args.top, budget, args.limit),)
        if args.what == "watch":
            return watch(size, seed, own_nets(nets[0], nets[0]), seats, np.empty((0, 0)), np.empty((0, 0)), args.top, budget, args.limit)[:1]
        return duel(size, seed, nets, args.top, budget, args.limit) if play else collect(size, seed, nets, args.share, args.top, count)

    if args.what == "human":
        torch.set_num_threads(1)
        start = time.time()
        with ThreadPoolExecutor(args.workers) as pool:
            entry = {"rounds": args.rounds, **measure_error(args, nets, pool)}
        entry |= {"iteration": 1, "seconds": round(time.time() - start, 1), "time": round(time.time())}
        with open(path / "metrics.jsonl", "a", encoding="utf-8") as file:
            file.write(json.dumps(entry) + "\n")
        print(entry)
        return
    task(2 if whole else 1, 2, 6)  # übersetzen
    start, parts, done, shown = time.time(), [], 0, time.time()
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = [pool.submit(task, block, args.count, args.budget) for _ in range(args.rounds // block)]
        for job in as_completed(jobs):
            parts.append(job.result())
            done += block
            if time.time() - shown > 60 or done == block * len(jobs):
                shown = time.time()
                entry = {"iteration": len(parts), "rounds": done, "seconds": round(shown - start, 1), "time": round(shown)}
                if play:
                    entry["match"] = {"points": mean_error(np.concatenate([part[0] for part in parts])),
                                      "tichus": sum(part[1] for part in parts).tolist()}
                if args.what == "watch":
                    entry["seen"] = sum(part[0] for part in parts).tolist()
                if whole:
                    entry["match"] = {"won": mean_error(100 * np.concatenate([part[0] for part in parts]))}
                    if done == block * len(jobs):
                        entry["blocks"] = [int(2 * job.result()[0].sum()) for job in jobs]
                with open(path / "metrics.jsonl", "a", encoding="utf-8") as file:
                    file.write(json.dumps(entry) + "\n")
                print(entry, flush=True)
    if args.what == "collect":
        names = ("results", "values", "kinds", "moves", "truth")
        found = {name: torch.tensor(np.concatenate([part[i] for part in parts])) for i, name in enumerate(names) if name != "moves"}
        torch.save(pack(found | {"moves": sum(part[3] for part in parts), "rounds": done}), path / "state.pt")


if __name__ == "__main__":
    main()
