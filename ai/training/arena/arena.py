"""
Endbewertung an gemischten Tischen: Ein Agent sitzt allein am Tisch, Partner und beide Gegner werden für jede Partie ausgelost
(characters.py). Alle Agenten spielen dieselben Tische mit denselben Karten, so zählt nur ihr eigener Beitrag. Das Spielprogramm
(lib/play.py) bleibt dabei unverändert.

Schreibt je Agent data/training/arena/<Name>.npz; wer schon gemessen ist, wird nur noch verglichen. Ab 8000 Tischen kommt die
Zusammenfassung nach data/training/arena.json, die Diagrammseite zeigt sie.

Aufruf: python ai/training/arena/arena.py <Name...> [--final <Name>] [--tables 8000] [--workers 8]
        Name: Läufe oder Agenten aus measure.py; der erste ist der Maßstab für die übrigen.
        --final: die Partien dieses Agenten ausführlich auswerten (final_result).
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from numba import njit

sys.path.insert(0, str(Path(__file__).parents[1]))

import config
from characters import COMPUTERS, HUMANS, MISTAKES, SHARES, character
from lib import engine as e
from lib.features import FEATURES
from lib.play import add_score, is_game_over, play_round
from measure import load, load_any, mean_error
from rate import JUDGE

PLAYERS = (*HUMANS, *COMPUTERS)
"""Alle Mitspieler."""

SETTINGS = repr((HUMANS, SHARES, MISTAKES))
"""Alle Eigenarten; ändern sie sich, wird neu gemessen."""

SEATS = ("Partner", "Gegner")

GOOD = tuple(name for name in HUMANS if name != "Anfänger") + ("nnet-290k-v1e",)
"""Die guten Mitspieler: Ohne einen von ihnen schneidet die KI in Siegen oder Punkten besser ab (final_result)."""


@njit(cache=True, nogil=True)
def play_game(seed, seats, nets):
    """
    Spielt eine Partie bis 1000 Punkte.

    :param seed: Bestimmt die Karten; dieselbe Zahl ergibt dieselben.
    :param seats: Agent je Platz und Art der Entscheidung, wie in play_round().
    :param nets: Je Platz ein Netz.
    :return: 1, wenn das Team von Platz 0 gewinnt, sonst 0; sein Vorsprung in Punkten je Runde.
    """
    np.random.seed(seed)
    decks = np.empty((60, 56), np.int64)
    for k in range(len(decks)):
        decks[k] = np.random.permutation(56)
    work, s = e.new_workspace(), np.zeros(e.SIZE, np.int64)
    xs, players, nobody = np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), np.zeros(4, np.bool_)
    number = 0
    while not is_game_over(s):
        deck = decks[number] if number < len(decks) else np.random.permutation(56)
        play_round(work, s, deck, seats, nets, 0.0, nobody, xs, players, 0)
        add_score(s)
        number += 1
    lead = s[e.TOTAL] - s[e.TOTAL + 1]
    return 1.0 if lead > 0 else 0.0, lead / number


def draw_tables(count: int) -> np.ndarray:
    """
    Lost die Mitspieler aus, bei jedem Aufruf dieselben.

    :param count: Zahl der Tische.
    :return: Je Tisch die Nummern in PLAYERS von rechtem Gegner, Partner und linkem Gegner.
    """
    chances = np.concatenate([np.full(len(names), share / len(names)) for names, share in SHARES])
    # Zeile für Zeile gezogen: Mehr Tische ändern die ersten nicht.
    return np.searchsorted(np.cumsum(chances), np.random.default_rng(1).random((count, 3)) * chances.sum(), "right").clip(max=len(PLAYERS) - 1)


def load_players() -> list:
    """Alle Mitspieler als Gewichte und Aufteilung der Entscheidungen, wie load() in measure.py."""
    judge, row = load(JUDGE)
    return [(character(judge, name), row) if name not in COMPUTERS else load_any(name) for name in PLAYERS]


def play_tables(pool: ThreadPoolExecutor, agent: tuple, players: list, tables: np.ndarray) -> np.ndarray:
    """
    Setzt einen Agenten an alle Tische.

    :param agent: Gewichte und Aufteilung der Entscheidungen, ebenso players.
    :return: Je Tisch Sieg (0 oder 1) und Punkte je Runde.
    """
    spare = next(net for net, _ in players if net)

    def play(number: int) -> tuple:
        table = [agent, *(players[i] for i in tables[number])]
        seats = np.stack([np.where(row >= 0, seat, row) for seat, (_, row) in enumerate(table)])
        return play_game(number, seats, tuple(net or spare for net, _ in table))

    return np.array(list(pool.map(play, range(len(tables)))))


def show(title: str, values: np.ndarray, sign: str = "") -> str:
    """Mittelwert mit Standardfehler; sign = "+": auch positive Werte mit Vorzeichen."""
    value, error = mean_error(values)
    return f"{title} {value:{sign}.1f} ± {error:.1f}"


def summary(name: str, results: np.ndarray, first: np.ndarray, tables: np.ndarray) -> dict:
    """
    Fasst die Partien eines Agenten für die Diagrammseite zusammen.

    :param first: Partien des Maßstabs an denselben Tischen.
    :return: Je Wert Mittel und Standardfehler; seats: je Mitspieler gewonnene Partien in %, wenn er Partner und wenn er Gegner ist.
    """
    def pair(values: np.ndarray) -> list:
        return [round(float(x), 2) for x in mean_error(values)]

    won = 100 * results[:, 0]
    return {"name": name, "won": pair(won), "points": pair(results[:, 1]), "gain": pair(won - 100 * first[:, 0]),
            "seats": [[pair(won[tables[:, 1] == i]), pair(won[(tables[:, [0, 2]] == i).any(1)])] for i in range(len(PLAYERS))]}


def final_result(results: np.ndarray, tables: np.ndarray) -> dict:
    """
    Wertet die Partien eines Agenten aus: alle, nur mit guten Mitspielern und je einmal ohne einen Mitspieler.

    Fehlt ein schwacher Mitspieler, schneidet die KI schlechter ab, denn er sitzt doppelt so oft beim Gegner wie als Partner.
    """
    def values(chosen: np.ndarray) -> dict:
        return {"games": int(chosen.sum()), "won": mean_error(100 * results[chosen, 0]), "points": mean_error(results[chosen, 1])}

    without = []
    for number, name in enumerate(PLAYERS):
        there = (tables == number).any(1)
        # Beide Auswertungen teilen sich Partien: Der Unterschied hängt nur am Abstand der Partien mit und ohne ihn
        change = [there.mean() * (results[~there, i] - results[there, i].mean()).mean() for i in (0, 1)]
        error = [there.mean() * np.hypot(mean_error(results[~there, i])[1], mean_error(results[there, i])[1]) for i in (0, 1)]
        without.append({"name": name, **values(~there), "change_won": [100 * change[0], 100 * error[0]], "change": [change[1], error[1]]})
        print(f"  ohne {name:<27} {100 * change[0]:+5.2f} ± {100 * error[0]:.2f} % gewonnen, {change[1]:+5.2f} ± {error[1]:.2f} Punkte je Runde")
    good = np.isin(tables, [PLAYERS.index(name) for name in GOOD]).all(1)
    final = {"all": values(np.ones(len(tables), dtype=bool)), "good": values(good), "players": GOOD, "without": without}
    print(f"  alle {final['all']}\n  nur gute Mitspieler {final['good']}")
    return final


def main() -> None:
    """
    Misst die Agenten nacheinander und vergleicht sie.
    """
    parser = argparse.ArgumentParser(description="Endbewertung an gemischten Tischen")
    parser.add_argument("names", nargs="+", help="Läufe oder Agenten")
    parser.add_argument("--final", help="Agent, dessen Partien ausführlich ausgewertet werden")
    parser.add_argument("--tables", type=int, default=8000, help="Tische, je eine Partie")
    parser.add_argument("--workers", type=int, default=8, help="Threads")
    args = parser.parse_args()
    folder = Path(config.DATA_PATH, "training", "arena")
    folder.mkdir(exist_ok=True)
    tables, players, results = draw_tables(args.tables), load_players(), {}
    with ThreadPoolExecutor(args.workers) as pool:
        for name in args.names:
            file = folder / f"{name}.npz"
            if file.exists():
                with np.load(file) as old:
                    if str(old["settings"]) == SETTINGS and len(old["results"]) >= len(tables):
                        results[name] = old["results"][:len(tables)]
            if name not in results:
                results[name] = play_tables(pool, load_any(name), players, tables)
                np.savez(file, settings=SETTINGS, results=results[name])
            won, points = 100 * results[name][:, 0], results[name][:, 1]
            first = results[args.names[0]]
            print(f"\n{name}: {show('gewonnen in %', won)}, {show('Punkte je Runde', points, '+')}")
            if name != args.names[0]:
                print(f"  gegenüber {args.names[0]}: {show('gewonnen in %', won - 100 * first[:, 0], '+')}, "
                      f"{show('Punkte je Runde', points - first[:, 1], '+')}")
            for i, player in enumerate(PLAYERS):
                parts = zip(SEATS, (tables[:, 1] == i, (tables[:, [0, 2]] == i).any(1)))
                print(f"  {player:<26}" + "   ".join(show(f"als {seat}", won[rows]) for seat, rows in parts), flush=True)
    if args.tables >= 8000:
        data = {"tables": len(tables), "players": PLAYERS,
                "agents": [summary(name, results[name], results[args.names[0]], tables) for name in args.names]}
        if args.final:
            data["final"] = final_result(results[args.final], tables)
        (folder.parent / "arena.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
