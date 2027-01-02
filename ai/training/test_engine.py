"""
Vergleicht lib/ mit den Regeln und der KI in PHP: jede Entscheidung, jede Zahl erlaubter Züge, jedes Ergebnis, die Merkmale
und die Wahl des Netzes.

Aufruf: python ai/training/test_engine.py [--php php] [--seconds 20] [--processes 6] [--net tichu-316k-v1]
"""

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np

from agents import heuristic_agent, net_agent
from lib import engine as e
from lib.features import AT_MOVES, AT_NOTES, FEATURES, INPUTS, MOVE, write_features


def mask(cards) -> int:
    """Bitmuster einer Kartenliste."""
    return sum(1 << card for card in cards)


def net_choice(work, s, player: int, net: tuple) -> tuple:
    """
    Was das Netz in Python täte, ohne den Spielstand zu ändern.

    :return: Bezeichnung der Entscheidung, [Aktion, Wert] wie in PHP (Karten als Bitmuster).
    """
    s, announced = s.copy(), s[e.ANNOUNCED + player]
    x, best = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    phase, on_turn = s[e.PHASE], player == s[e.TURN]
    if phase == e.SCHUPF:
        if e.count_cards(s[e.HANDS + player]) == 8:
            return "großes Tichu", ["grand", bool(net_agent.decide_grand(s, player, net, 0.0, x, best))]
        cards, _ = net_agent.decide_schupf(s, player, net, 0.0, x, np.empty((3, FEATURES), np.uint8), np.empty(3, np.int64), 0, False)
        return "Schupfen", ["schupf", cards.tolist()]
    if not on_turn or phase == e.DRAGON:
        index, _ = net_agent.decide_bomb(work, s, player, net, 0.0, x, best)
        if index >= 0 or not on_turn:
            return "Bombe", ["play", int(work[0][index, 0]) if index >= 0 else 0]
        return "Drache", ["dragon", int(net_agent.decide_dragon(s, player, net, 0.0, x, best))]
    if phase == e.WISH:
        return "Wunsch", ["wish", int(net_agent.decide_wish(s, player, net, 0.0, x, best))]
    index, _ = net_agent.play(work, s, player, net, 0.0, x, best, True)
    if s[e.ANNOUNCED + player] != announced:
        return "Zug", ["tichu", None]
    return "Zug", ["play", int(work[0][index, 0]) if index >= 0 else 0]


def check_round(line: str, work, count: Counter, net: tuple) -> None:
    """
    Spielt eine Runde aus PHP nach und zählt Vergleiche und Fehler.

    :param line: JSON-Zeile von test_engine.php.
    :param work: Arbeitsspeicher der Engine.
    :param count: Zähler: Bezeichnung => Anzahl, Fehler mit "FEHLER" davor.
    :param net: Das Netz aus PHP.
    """
    deck, steps, score, before = json.loads(line)
    s = np.zeros(e.SIZE, np.int64)
    s[e.TOTAL:e.TOTAL + 2] = before
    e.start_round(s, np.array(deck, np.int64))

    def check(name, actual, expected):
        count[name] += 1
        if actual != expected:
            count["FEHLER " + name] += 1

    for player, action, value, extra in steps:
        if action == "net":
            action, choice = net_choice(work, s, player, net)
            if value == "schupf":  # Gleich hohe Karten sind für das Netz gleichwertig.
                choice[1], extra = ([(card + 2) // 4 if 1 < card < 54 else -card for card in cards]
                                    for cards in (choice[1], extra))
            check(f"Netz: {action}", choice, [value, mask(extra) if value == "play" else extra])
            continue
        if s[e.PHASE] != e.SCHUPF:
            # Wer vor diesem Spieler gefragt wurde, hat keine Bombe geworfen.
            others = [p for p in range(4) if p != s[e.TURN]] + [int(s[e.TURN])]
            for p in others[:others.index(player)]:
                check("keine Bombe", heuristic_agent.decide_bomb(work, s, p)[0], 0)
        if action == "grand":
            check("großes Tichu", bool(heuristic_agent.decide_grand(work, s, player)), value)
            e.decide_grand(s, player, value)
        elif action == "schupf":
            right, partner, left = value
            check("Schupfen", heuristic_agent.highest_card(heuristic_agent.schupf_candidates(work, s, player, 2, 0)), partner)
            check("Schupfen", heuristic_agent.schupf_candidates(work, s, player, 1, 1 << partner), mask(extra[0]))
            check("Schupfen", heuristic_agent.schupf_candidates(work, s, player, 3, 1 << partner | 1 << right), mask(extra[1]))
            e.give_cards(s, player, *value)
        elif action == "tichu":
            check("Tichu", bool(heuristic_agent.decide_tichu(work, s, player)), True)
            s[e.ANNOUNCED + player] = 1
        elif action == "play":
            bomb = heuristic_agent.decide_bomb(work, s, player)[0] if s[e.PHASE] != e.PLAY or player != s[e.TURN] else 0
            if bomb or s[e.PHASE] != e.PLAY or player != s[e.TURN]:
                check("Bombe", bomb, mask(value))
            else:
                check("kein Tichu", bool(heuristic_agent.decide_tichu(work, s, player)), False)
                index = heuristic_agent.play(work, s, player)
                check("Zug", int(work[0][index, 0]) if index >= 0 else 0, mask(value))
                n = e.build_combinations(work, s[e.HANDS + player])
                playable, can_pass = e.mark_playable(work, n, s)
                check("Zahl erlaubter Züge", playable + can_pass, extra[0])
            cards = mask(extra[1])
            n = e.build_combinations(work, s[e.HANDS + player])
            row = next((r for r in work[0][:n] if r[0] == cards), (0, 0, 0, 0))
            play = [np.int64(x) for x in (cards, *row[1:])]
            if len(extra) > 2:
                x = np.empty(FEATURES, np.uint8)
                write_features(x, s, player, *play)
                expected = np.zeros(INPUTS, np.uint8)
                for index, number in dict(extra[2]).items():
                    expected[int(index)] = number
                check("Merkmale", x[:INPUTS].tolist(), expected.tolist())
                count["Merkmale mit Notizen"] += x[AT_NOTES:AT_MOVES].any()
                count["Merkmale mit voller Zugliste"] += x[INPUTS - MOVE:INPUTS].any()
                for p in range(4):
                    if s[e.WITHOUT + p]:
                        check("Rang nach unerfülltem Wunsch fehlt", int(s[e.HANDS + p] & e.RANK_MASKS[s[e.WITHOUT + p]]), 0)
            e.play_cards(s, player, *play)
        elif action == "wish":
            check("Wunsch", heuristic_agent.wish_candidates(s, player), mask(extra))
            e.make_wish(s, value)
        elif action == "dragon":
            check("Drache", heuristic_agent.decide_dragon(s, player) in extra, True)
            e.take_trick(s, value)
        else:
            e.take_trick(s, player)
    check("Ergebnis", [int(s[e.SCORE]), int(s[e.SCORE + 1])], score)


def main() -> None:
    """
    Lässt PHP spielen, vergleicht und gibt die Zahl der Prüfungen aus.
    """
    parser = argparse.ArgumentParser(description="Engine mit PHP vergleichen")
    parser.add_argument("--php", default="php", help="PHP-Programm, z. B. C:/xampp/php/php.exe")
    parser.add_argument("--seconds", type=float, default=20, help="Spielzeit von PHP")
    parser.add_argument("--processes", type=int, default=6, help="gleichzeitige PHP-Prozesse")
    parser.add_argument("--net", default="tichu-316k-v1", help="Name des Netzes in data/training/final/")
    args = parser.parse_args()
    script = str(Path(__file__).with_suffix(".php"))
    processes = [subprocess.Popen([args.php, "-d", "xdebug.mode=off", "-d", "memory_limit=512M", script,
                                   str(args.seconds), str(i), args.net], stdout=subprocess.PIPE, text=True)
                 for i in range(args.processes)]
    count, work = Counter(), e.new_workspace()
    file = Path(__file__).parents[2] / f"data/training/final/{args.net}.bin"
    sizes = json.loads(file.with_suffix(".json").read_text(encoding="utf-8"))["layers"]
    ends = np.cumsum([rows * columns for rows, columns in sizes])
    net = tuple(layer.reshape(size) for layer, size in zip(np.split(np.fromfile(file, "<f4"), ends[:-1]), sizes))
    inputs = len(net[0]) - 1  # die letzte Zeile sind die Schwellen; ältere Netze kennen weniger Merkmale
    net = (np.insert(net[0], inputs, np.zeros((INPUTS - inputs, net[0].shape[1]), np.float32), 0), *net[1:],
           *(np.zeros((0, 0), np.float32) for _ in range(5)))  # am Tisch noch ohne Gedächtnis
    for process in processes:
        for line in process.communicate()[0].splitlines():
            check_round(line, work, count, net)
    for name, number in sorted(count.items()):
        print(f"{number:8} {name}")
    if any(name.startswith("FEHLER") for name in count):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
