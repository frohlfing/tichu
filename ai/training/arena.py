"""
Turnier gegen die KI von ainze: zwei Plätze spielt unser Netz oder der Probespieler, die anderen beiden ihre KI, die als Dienst laufen muss.
Jede Partie wird zweimal mit denselben Karten und vertauschten Teams gespielt. Die Ergebnisse stehen Zeile für Zeile in <Name>/arena.jsonl;
ein neuer Aufruf setzt fort.

Regeln: kleines Tichu nur mit dem ersten eigenen Zug, Wunsch freiwillig, einzelner Phönix immer hoch, Bomben außer der Reihe, keine Schupf-Absprachen.

Aufruf: python ai/training/arena.py <Name> [--address localhost:8000] [--difficulty master] [--budget 0] [--games 1000] [--workers 4]
"""

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import torch
from numba import njit

import config
from agents import heuristic_agent, net_agent
from guess_games import weigh_by
from lib import engine as e
from lib.arena import Client, Notes, from_combination, is_phoenix_low, view
from lib.features import FEATURES
from lib.guess import GuessNet, guess, guess_weights
from lib.montecarlo import find_moves
from lib.net import own_nets
from lib.play import add_score, is_game_over
from measure import load, mean_error


@njit(cache=True)
def seed_numba(seed):
    """Zufall in den übersetzten Funktionen."""
    np.random.seed(seed)


class Own:
    """Unser Spieler: das Netz allein (budget 0) oder der Probespieler."""

    def __init__(self, args: argparse.Namespace):
        """Lädt das Netz und, falls gewünscht, den Kartenschätzer."""
        self.nets, self.args = own_nets(load(args.net)[0]), args
        self.work, self.other = e.new_workspace(), e.new_workspace()
        self.x, self.best = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
        self.weights = None
        if args.guesser:
            folder = Path(config.DATA_PATH, "training", args.guesser)
            about = json.loads((folder / "config.json").read_text(encoding="utf-8"))
            net = GuessNet(about["inputs"], tuple(about["sizes"]))
            net.load_state_dict(torch.load(folder / "state.pt", weights_only=True, map_location="cpu")["net"])
            self.weights = guess_weights(net)

    def grand(self, s, player: int) -> bool:
        """Großes Tichu."""
        return net_agent.decide_grand(s, player, self.nets[0], 0.0, self.x, self.best)

    def schupf(self, s, player: int) -> list:
        """Karten für rechts, Partner, links."""
        return net_agent.decide_schupf(s, player, self.nets[0], 0.0, self.x, np.empty((1, FEATURES), np.uint8), np.empty(1, np.int64), 0, False)[0]

    def bomb(self, s, player: int) -> tuple | None:
        """Bombe außer der Reihe."""
        index, _ = net_agent.decide_bomb(self.work, s, player, self.nets[0], 0.0, self.x, self.best)
        return tuple(self.work[0][index, :4]) if index >= 0 else None

    def play(self, s, player: int) -> tuple:
        """Zug [Karten, Typ, Länge, Rang] und ob er dabei Tichu ansagt."""
        if not self.args.budget:
            before = s[e.ANNOUNCED + player]
            index, _ = net_agent.play(self.work, s, player, self.nets[0], 0.0, self.x, self.best, True)
            announce, s[e.ANNOUNCED + player] = s[e.ANNOUNCED + player] > before, before
            return tuple(self.work[0][index, :4]) if index >= 0 else (0, 0, 0, 0), announce
        moves, _ = find_moves(self.work, s, player, self.nets[0], self.args.top)
        number = 0
        if len(moves) > 1:
            notes = np.empty((0, 3), np.float32) if self.weights is None else guess(s, player, self.weights, self.x)
            number = weigh_by(self.other, s, player, moves, self.nets, self.args.budget, self.args.limit, notes)
        return tuple(moves[number, :4]), moves[number, 4] > 0

    def wish(self, s, player: int) -> int:
        """Wunsch nach dem Mah Jong."""
        return net_agent.decide_wish(s, player, self.nets[0], 0.0, self.x, self.best)

    def dragon(self, s, player: int) -> int:
        """Wer den Stich mit dem Drachen bekommt."""
        if e.is_round_decided(s):
            return heuristic_agent.decide_dragon(s, player)
        return net_agent.decide_dragon(s, player, self.nets[0], 0.0, self.x, self.best)


class Foreign:
    """Die fremde KI auf einem Platz."""

    def __init__(self, client: Client):
        """Bekommt die Verbindung zum Dienst."""
        self.client, self.work, self.notes = client, e.new_workspace(), None

    def grand(self, s, player: int) -> bool:
        """Großes Tichu: Alle werden gefragt, solange jeder acht Karten hat."""
        state = view(s, self.notes, player)
        state["public"]["hand_sizes"] = [8] * 4
        return self.client.call(state, "grand")

    def schupf(self, s, player: int) -> list:
        """Karten für rechts, Partner, links."""
        state = view(s, self.notes, player, {"kind": "schupfen", "submitted": [None] * 4})
        state["public"]["hand_sizes"] = [14] * 4
        action = self.client.act(state)
        cards = [from_combination({"card": action[key]}) for key in ("to_next", "to_partner", "to_previous")]
        return [card.bit_length() - 1 for card in cards]

    def _find(self, s, cards: int, n: int) -> tuple:
        """Ihre Karten als Kombination der Engine; bei mehreren Deutungen die erste erlaubte."""
        out, marks = self.work[0], self.work[5]
        for i in range(n):
            if out[i, 0] == cards and marks[i]:
                return tuple(out[i, :4])
        raise RuntimeError(f"Unerlaubter Zug: {cards:b}")

    def bomb(self, s, player: int) -> tuple | None:
        """Bombe außer der Reihe; gefragt wird nur, wer eine passende hat."""
        hand = s[e.HANDS + player]
        if s[e.TYPE] == e.PASS or s[e.PHASE] not in (e.PLAY, e.TAKE, e.DRAGON) or e.is_round_decided(s) or not e.has_bomb(hand):
            return None
        n = e.build_combinations(self.work, hand)
        out, marks = self.work[0], self.work[5]
        for i in range(n):
            marks[i] = out[i, 1] == e.BOMB and e.is_playable(s, *out[i, :4])
        if not marks[:n].any():
            return None
        action = self.client.act(view(s, self.notes, player))
        self.client.count("bomb_asked")
        if action["kind"] == "Pass":
            return None
        self.client.count("bomb_thrown")
        return self._find(s, from_combination(action["bomb"]), n)

    def may_call(self, s, player: int) -> bool:
        """Ob sie mit dem ersten eigenen Zug ein kleines Tichu ansagt."""
        return (s[e.FINISHED] == 0 and not s[e.ANNOUNCED + player] and e.count_cards(s[e.HANDS + player]) == 14
                and self.client.call(view(s, self.notes, player), "tichu"))

    def play(self, s, player: int) -> tuple:
        """Zug [Karten, Typ, Länge, Rang] und ob sie dabei Tichu ansagt."""
        n = e.build_combinations(self.work, s[e.HANDS + player])
        count, can_pass = e.mark_playable(self.work, n, s)
        if not count:
            return (0, 0, 0, 0), False
        action = self.client.act(view(s, self.notes, player))
        if action["kind"] == "Pass":
            if not can_pass:
                raise RuntimeError("Passen ist nicht erlaubt")
            return (0, 0, 0, 0), False
        move = self._find(s, from_combination(action), n)
        if is_phoenix_low(action, *(int(value) for value in move[1:])):
            self.client.count("phoenix_low")
        return move, self.may_call(s, player)

    def wish(self, s, player: int) -> int:
        """Wunsch nach dem Mah Jong, 0 = keiner."""
        return self.client.act(view(s, self.notes, player, {"kind": "mahjong_wish", "player": player}))["rank"] or 0

    def dragon(self, s, player: int) -> int:
        """Wer den Stich mit dem Drachen bekommt."""
        pending = {"kind": "dragon_give", "winner": player, "points": int(s[e.TRICK_POINTS])}
        return self.client.act(view(s, self.notes, player, pending))["target"]


def play_round(s, deck: np.ndarray, seats: list) -> None:
    """
    Spielt eine Runde. Der Stand der Partie in s bleibt, wie er ist.

    :param seats: Own oder Foreign je Platz.
    """
    notes = Notes()
    for seat in seats:
        seat.notes = notes
    e.start_round(s, deck)
    for p in range(4):
        e.decide_grand(s, p, seats[p].grand(s, p))
    for p in range(4):
        e.give_cards(s, p, *seats[p].schupf(s, p))

    def put(p: int, move: tuple) -> None:
        notes.record(s, p, *move)
        e.play_cards(s, p, *(np.int64(value) for value in move))

    fresh = False  # Ihre KI wird nur nach einem Zug und vor dem Abräumen nach Bomben gefragt, unsere auch nach dem Passen.
    while s[e.PHASE] != e.OVER:
        turn, phase, thrown = int(s[e.TURN]), s[e.PHASE], False
        for i in range(1, 5 if phase == e.DRAGON else 4):
            p = (turn + i) % 4
            if isinstance(seats[p], Foreign) and not fresh and phase == e.PLAY:
                continue
            bomb = seats[p].bomb(s, p)
            if bomb:
                if isinstance(seats[p], Foreign) and seats[p].may_call(s, p):
                    s[e.ANNOUNCED + p] = 1
                put(p, bomb)
                thrown = True
                break
        if thrown:
            fresh = True
        elif phase == e.PLAY:
            move, announce = seats[turn].play(s, turn)
            if announce:
                s[e.ANNOUNCED + turn] = 1
            put(turn, move)
            fresh = move[0] != 0
        elif phase == e.WISH:
            e.make_wish(s, seats[turn].wish(s, turn))
            fresh = True
        else:
            e.take_trick(s, seats[turn].dragon(s, turn) if phase == e.DRAGON else turn)
            fresh = False


def play_pair(seed: int, own: Own, client: Client) -> dict:
    """
    Zwei Partien mit denselben Karten und vertauschten Teams.

    :return: Siege unserer KI, ihr mittlerer Vorsprung je Runde, Runden, Ansagen und was der Dienst gemeldet hat.
    """
    start, rng = time.time(), np.random.default_rng(seed)
    decks = [rng.permutation(56) for _ in range(60)]
    seed_numba(seed)
    client.counts = {}
    won, points, rounds, calls = 0, 0, 0, np.zeros((2, 4), np.int64)
    for side in range(2):
        s = np.zeros(e.SIZE, np.int64)
        seats = [own if p % 2 == side else Foreign(client) for p in range(4)]
        number = 0
        while not is_game_over(s):
            play_round(s, decks[number] if number < 60 else rng.permutation(56), seats)
            for p in range(4):
                if s[e.ANNOUNCED + p]:
                    kind = 2 * (s[e.ANNOUNCED + p] - 1)
                    calls[int(p % 2 != side), kind] += 1
                    calls[int(p % 2 != side), kind + 1] += s[e.ORDER] == p
            add_score(s)
            number += 1
        won += int(s[e.TOTAL + side] > s[e.TOTAL + 1 - side])
        points += int(s[e.TOTAL + side] - s[e.TOTAL + 1 - side])
        rounds += number
    return {"seed": seed, "won": won, "points": points / rounds, "rounds": rounds, "calls": calls.tolist(), "service": client.counts,
            "seconds": round(time.time() - start, 1)}


PLAYER = {}
"""Spieler und Verbindung eines Prozesses."""


def _prepare(args: argparse.Namespace) -> None:
    PLAYER["own"], PLAYER["client"] = Own(args), Client(args.address, args.difficulty)


def _job(seed: int) -> dict:
    return play_pair(seed, PLAYER["own"], PLAYER["client"])


def summary(results: list) -> str:
    """Zwischenstand in einer Zeile."""
    won = mean_error(np.array([50 * r["won"] for r in results]))
    points = mean_error(np.array([r["points"] for r in results]))
    service = {}
    for result in results:
        for key, value in result["service"].items():
            service[key] = service.get(key, 0) + value
    return f"{2 * len(results)} Partien: {won[0]} ± {won[1]} % gewonnen, {points[0]:+} ± {points[1]} Punkte je Runde, Dienst {service}"


def main() -> None:
    """
    Spielt das Turnier.
    """
    parser = argparse.ArgumentParser(description="Turnier gegen die KI von ainze")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--address", default="localhost:8000", help="Rechner und Port des Dienstes")
    parser.add_argument("--difficulty", default="master", help="Stufe der fremden KI")
    parser.add_argument("--net", default="nnet-316k-v7-avg", help="Lauf, dessen Netz spielt")
    parser.add_argument("--budget", type=int, default=0, help="Probespiele je Entscheidung, 0 = das Netz allein")
    parser.add_argument("--guesser", help="Lauf des Kartenschätzers für die Probespiele")
    parser.add_argument("--top", type=int, default=6, help="so viele Züge prüfen")
    parser.add_argument("--limit", type=float, default=2.5, help="nötiger Vorteil in Standardfehlern")
    parser.add_argument("--games", type=int, default=1000, help="Partien")
    parser.add_argument("--workers", type=int, default=4, help="Prozesse")
    args = parser.parse_args()
    folder = Path(config.DATA_PATH, "training", args.name)
    folder.mkdir(parents=True, exist_ok=True)
    settings = {key: getattr(args, key) for key in ("difficulty", "net", "budget", "guesser", "top", "limit")}
    about, file = folder / "config.json", folder / "arena.jsonl"
    if about.exists() and json.loads(about.read_text(encoding="utf-8")) != settings:
        raise SystemExit(f"{args.name} läuft mit anderen Einstellungen")
    about.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    results = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()] if file.exists() else []
    done = {result["seed"] for result in results}
    with ProcessPoolExecutor(args.workers, initializer=_prepare, initargs=(args,)) as pool, file.open("a", encoding="utf-8") as lines:
        jobs = [pool.submit(_job, seed) for seed in range(args.games // 2) if seed not in done]
        for job in as_completed(jobs):
            results.append(job.result())
            lines.write(json.dumps(results[-1]) + "\n")
            lines.flush()
            if len(results) % 5 == 0:
                print(summary(results), flush=True)
    print(summary(results))


if __name__ == "__main__":
    main()
