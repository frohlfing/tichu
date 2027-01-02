"""
Übersetzt den Spielstand in die Sprache der KI von ainze (Anleitung: data/ainze, INFERENCE_API.md) und ihre Antworten zurück.

Ihre KI merkt sich nichts: Jede Frage enthält alles, was der Spieler sieht, auch Zähler darüber, wer bisher worauf gepasst hat. Die Zähler
führt Notes genau so wie ihre eigene Spielverwaltung.
"""

import http.client
import json

from lib import engine as e

MAX_SINGLE = 14
KINDS = {e.SINGLE: 0, e.PAIR: 1, e.TRIPLE: 2, e.FULLHOUSE: 3, e.STAIR: 4, e.STREET: 5}
"""Nummern der Kombinationen in den Zählern der fremden KI."""


def _foreign(card: int) -> int:
    """Nummer einer Karte bei ihr."""
    return {0: 53, 1: 52, 54: 55, 55: 54}.get(card, (card - 2) % 4 * 13 + (card - 2) // 4)


FOREIGN = [_foreign(card) for card in range(56)]
OWN = [FOREIGN.index(card) for card in range(56)]
PHOENIX = FOREIGN[55]


def to_cards(cards: int) -> list:
    """Kartenmenge als Liste ihrer Kartennummern."""
    return [FOREIGN[card] for card in range(56) if int(cards) >> card & 1]


def from_cards(cards: list) -> int:
    """Liste ihrer Kartennummern als Kartenmenge."""
    return sum(1 << OWN[card] for card in cards)


def low_rank(kind: int, length: int, rank: int) -> int:
    """Der niedrigste Rang einer Kombination (beim Full House der des Drillings); rank ist wie in der Engine verdoppelt."""
    steps = length // 2 if kind == e.STAIR else length if kind == e.STREET or kind == e.BOMB and length > 4 else 1
    return rank // 2 - steps + 1


def to_combination(cards: int, kind: int, length: int, rank: int, leads: bool) -> dict:
    """
    Kombination in ihrer Schreibweise.

    :param rank: Rang beim Ausspielen (verdoppelt), siehe played_rank().
    :param leads: Ob sie den Stich eröffnet.
    """
    numbers, low = to_cards(cards), low_rank(kind, length, rank)
    plain = {}
    for card in numbers:
        if card < 53:
            plain.setdefault(1 if card == 52 else card % 13 + 2, []).append(card)

    def group(name: str, at: int, size: int) -> dict:
        found = plain.get(at, [])
        return {"kind": name, "cards": found + [PHOENIX] * (size - len(found))}

    if kind == e.SINGLE:
        return {"kind": "Single", "card": numbers[0], "as_rank": rank / 2 if numbers[0] == PHOENIX and not leads else None}
    if kind == e.PAIR:
        return group("Pair", low, 2)
    if kind == e.TRIPLE:
        return group("Triple", low, 3)
    if kind == e.FULLHOUSE:
        return {"kind": "FullHouse", "triple": group("Triple", low, 3), "pair": group("Pair", next(r for r in plain if r != low), 2)}
    if kind == e.STAIR:
        return {"kind": "PairStep", "pairs": [group("Pair", r, 2) for r in range(low, low + length // 2)]}
    if kind == e.BOMB and length == 4:
        return group("FourOfAKindBomb", low, 4)
    run = [plain.get(r, [PHOENIX])[0] for r in range(low, low + length)]
    if kind == e.BOMB:
        return {"kind": "StraightFlushBomb", "cards": run}
    return {"kind": "Straight", "cards": run, "phoenix_as_rank": low + run.index(PHOENIX) if PHOENIX in run else None}


def from_combination(combination: dict) -> int:
    """Kartenmenge ihrer Kombination."""
    if "card" in combination:
        return from_cards([combination["card"]])
    if "triple" in combination:
        return from_cards(combination["triple"]["cards"] + combination["pair"]["cards"])
    if "pairs" in combination:
        return from_cards([card for pair in combination["pairs"] for card in pair["cards"]])
    return from_cards(combination["cards"])


def is_phoenix_low(combination: dict, kind: int, length: int, rank: int) -> bool:
    """Ob sie den Phönix in Straße oder Full House niedriger spielen wollte, als die Engine ihn wertet (rank wie dort verdoppelt)."""
    if combination["kind"] == "Straight" and combination["phoenix_as_rank"]:
        first = combination["cards"][0]
        low = combination["phoenix_as_rank"] if first == PHOENIX else 1 if first == 52 else first % 13 + 2
    elif combination["kind"] == "FullHouse":
        low = min(card % 13 + 2 for card in combination["triple"]["cards"] if card != PHOENIX)
    else:
        return False
    return low < low_rank(kind, length, rank)


class Notes:
    """Was in der laufenden Runde geschah, soweit es nicht im Spielstand steht."""

    def __init__(self):
        """Leer am Anfang der Runde."""
        self.plays = []
        self.leads, self.passes = [[0, 0] for _ in range(4)], [[0, 0] for _ in range(4)]
        self.ranks, self.counts = [[0] * 18 for _ in range(4)], [[0] * 6 for _ in range(4)]
        self.lengths, self.stake, self.bombs = [[0, 0] for _ in range(4)], [0] * 4, [0] * 4
        self.void, self.soft = [[0] * 13 for _ in range(4)], [[0] * 13 for _ in range(4)]
        self.high, self.order, self.number = [0] * 4, [0] * 56, 0

    def record(self, s, player: int, cards: int, kind: int, length: int, rank: int) -> None:
        """Hält einen Zug fest, bevor play_cards() ihn ausführt (Parameter wie dort)."""
        cards, top, wish = int(cards), int(s[e.TYPE]), int(s[e.WISHED])
        self.passes[player][1] += 1
        fulfilled = wish and cards & int(e.RANK_MASKS[wish])
        if cards:
            self.number += 1
            for card in to_cards(cards):
                self.order[card] = self.number
            leads = top == e.PASS
            rank = int(e.played_rank(s, cards, rank))
            if leads:
                self.plays = []
                self.leads[player][0] += 1
                if kind == e.SINGLE and to_cards(cards)[0] < 52:
                    single, low = rank // 2, self.leads[player][1]
                    self.leads[player][1] = min(single, low) if low else single
                    self.high[player] = max(self.high[player], single)
                if wish and not fulfilled:
                    self.void[player][wish - 2] = 1
            self.plays.append({"player": player, "combination": to_combination(cards, int(kind), int(length), rank, leads)})
        else:
            self.passes[player][0] += 1
            if top == e.BOMB:
                self.bombs[player] += 1
            else:
                self._decline(s, player, KINDS[top])
        if wish and not fulfilled:
            self.soft[player][wish - 2] = 1

    def _decline(self, s, player: int, number: int) -> None:
        """Hält fest, worauf jemand gepasst hat."""
        top, length = int(s[e.TYPE]), int(s[e.LENGTH])
        rank = min(MAX_SINGLE, int(s[e.RANK]) // 2) if top == e.SINGLE else low_rank(top, length, int(s[e.RANK]))
        place = 3 * number + int(s[e.OWNER] - player) % 2
        self.ranks[player][place] = max(self.ranks[player][place], rank)
        self.counts[player][number] += 1
        if number >= 4:
            steps = length // 2 if top == e.STAIR else length
            self.lengths[player][number - 4] = max(self.lengths[player][number - 4], steps)
        self.stake[player] = max(self.stake[player], int(s[e.TRICK_POINTS]))


def view(s, notes: Notes, player: int, pending: dict | None = None) -> dict:
    """
    Alles, was der Spieler sieht (private_state).

    :param pending: Ausstehende Entscheidung: schupfen, mahjong_wish oder dragon_give; beim Drachen ist der Stich dort schon abgeräumt.
    """
    open_trick = s[e.TYPE] != e.PASS and not (pending and pending["kind"] == "dragon_give")
    given = s[e.GIVEN:e.GIVEN + 12].reshape(4, 3)
    dealt = bool((given >= 0).all())
    exchange = [[FOREIGN[given[(player + 1 + i) % 4, 2 - i]] for i in range(3)], [FOREIGN[card] for card in given[player]]]
    return {
        "player": player,
        "hand": to_cards(s[e.HANDS + player]),
        "schupfen_received": exchange[0] if dealt else [None] * 3,
        "schupfen_given": exchange[1] if dealt else [None] * 3,
        "public": {
            "current_player": max(0, int(s[e.TURN])),
            "hand_sizes": [int(e.count_cards(s[e.HANDS + p])) for p in range(4)],
            "scores": [int(s[e.TOTAL]), int(s[e.TOTAL + 1])],
            "trick": {"plays": notes.plays, "leader": int(s[e.OWNER]), "passes": [p for p in range(4) if s[e.PASSED + p]]}
            if open_trick else {"plays": [], "leader": None, "passes": []},
            "mahjong_wish": int(s[e.WISHED]) or None,
            "pending_decision": pending,
            "round_points_by_player": [int(points) for points in s[e.POINTS:e.POINTS + 4]],
            "out_order": [int(p) for p in s[e.ORDER:e.ORDER + 3] if p >= 0],
            "tichu_callers": [p for p in range(4) if s[e.ANNOUNCED + p] == 1],
            "grand_tichu_callers": [p for p in range(4) if s[e.ANNOUNCED + p] == 2],
            "played_cards_by_player": [to_cards(s[e.PLAYED_BY + p]) for p in range(4)],
            "declined_top_by_player": [[0] * 6] * 4,  # liest ihre KI nicht mehr, das Feld muss aber da sein
            "lead_summary_by_player": notes.leads,
            "pass_stats_by_player": notes.passes,
            "rich_history": {
                "declined_ctx": notes.ranks, "declined_counts": notes.counts, "declined_lengths": notes.lengths,
                "declined_stake": notes.stake, "declined_bomb": notes.bombs, "wish_void": notes.void, "wish_soft": notes.soft,
                "lead_high_single": notes.high, "card_play_order": notes.order, "plays_so_far": notes.number,
            },
        },
    }


class Client:
    """Fragt den Dienst der fremden KI und zählt mit, was er über seine Antworten sagt."""

    def __init__(self, address: str, difficulty: str):
        """
        :param address: Rechner und Port, zum Beispiel localhost:8000.
        :param difficulty: Stufe, zum Beispiel master oder grandmaster.
        """
        self.connection, self.difficulty, self.counts = http.client.HTTPConnection(address, timeout=60), difficulty, {}

    def count(self, name: str) -> None:
        """Zählt ein Ereignis."""
        self.counts[name] = self.counts.get(name, 0) + 1

    def _post(self, path: str, body: dict) -> dict:
        self.connection.request("POST", path, json.dumps({"difficulty": self.difficulty, **body}), {"Content-Type": "application/json"})
        response = self.connection.getresponse()
        text = response.read().decode("utf-8")
        if response.status != 200:
            raise RuntimeError(f"{path}: {response.status} {text[:300]}")
        return json.loads(text)

    def act(self, state: dict) -> dict:
        """Ihre Entscheidung im Zustand aus view()."""
        answer = self._post("/act", {"private_state": state})
        self.count("act")
        if answer["fallback_used"]:
            self.count("fallback")
        if answer["search"]:
            self.count("search_" + answer["search"])
        return answer["action"]

    def call(self, state: dict, kind: str) -> bool:
        """Ob sie ansagt; kind ist tichu oder grand."""
        return self._post("/call", {"kind": kind, "private_state": state})["call"]
