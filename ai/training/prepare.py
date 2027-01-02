"""
Wandelt Partien der Brettspielwelt in ein kompaktes Format zum Lernen um: data/training/bsw-sample-v3.npz (ohne Spielernamen).

Auswahl nach docs/Brettspielwelt.md:
1. Infrage kommen fehlerfreie Partien ohne Spielerwechsel, in denen alle vier Spieler mindestens 50 Partien Erfahrung haben.
2. Vorbilder sind darin die Spieler mit mehr als 50 % Gewinnquote.
3. Je Vorbild werden zufällig gleich viele seiner Runden gezogen; wer weniger hat, ist mit allen dabei. So verteilen sie sich auf
   möglichst viele Partien, und jede Runde eines Vorbilds hat dieselbe Chance.
4. Runden, die gegen unsere Hausregeln verstoßen, fallen weg.

Gelernt wird später nur von den Vorbildern, außer in Runden mit einer verfrühten Tichu-Ansage von ihnen (Feld "good").

Jeder Teil wird einzeln in data/training/bsw-sample-v3/ gespeichert; ein neuer Aufruf mit derselben Zahl Runden macht dort weiter.
Ob die Stichprobe zur Gesamtheit passt, prüft ai/bsw/report.py (Teil vergleich).

Aufruf: python ai/training/prepare.py [--rounds 1000000] [--processes 4]
"""

import argparse
import sqlite3
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import config

DATABASE = Path(config.DATA_PATH, "bsw", "bsw.sqlite")
"""Die Partien."""

TARGET = Path(config.DATA_PATH, "training", "bsw-sample-v3.npz")
"""Ergebnis."""

CHECK = Path(config.DATA_PATH, "training", "bsw-sample-check.npz")
"""Prüfpartien: übrige Runden, aus denen kein Netz je gelernt hat, für rate.py."""

OLDER = ("bsw-sample-v2.npz", "bsw-sample-v1.npz")
"""Frühere Stichproben, aus denen ältere Netze gelernt haben."""

PARTS = Path(config.DATA_PATH, "training", "bsw-sample-v3")
"""Zwischenergebnisse, eine Datei je Teil."""

NAMES = ("decks", "given", "announced", "wish", "dragon", "good", "score", "totals", "lengths", "games", "numbers",
         "rates", "experiences")
"""Felder je Runde."""

EXPERIENCE = 50
"""So viele Partien muss jeder der vier Spieler vorher gespielt haben."""

BLOCK = 10000
"""So viele Runden liest ein Prozess am Stück."""

RESERVE = 1.19
"""So viel mehr Runden werden gezogen, weil danach noch welche wegfallen (Hausregeln, Phönix)."""

RANKS = "23456789ZBDKA"
CARDS = {"Hu": 0, "Ma": 1, "Dr": 54, "Ph": 55} | {s + r: 2 + 4 * i + j for i, r in enumerate(RANKS)
                                                  for j, s in enumerate("SBGR")}
"""Kürzel => Nummer wie in lib/engine.py."""


def open_database() -> sqlite3.Connection:
    """Öffnet die Datenbank, nur zum Lesen."""
    return sqlite3.connect(f"file:{DATABASE.as_posix()}?mode=ro", uri=True)


def read_seats(section: tuple) -> np.ndarray:
    """
    Liest die Vorbilder aller Partien, die infrage kommen.

    :param section: Erste und letzte Partie-ID.
    :return: Je Zeile Partie-ID, Spieler-ID und Zahl der Runden.
    """
    rows = open_database().execute(f"""
        SELECT g.id, p.player_id, g.num_rounds
        FROM games g JOIN rounds r ON r.game_id = g.id AND r.round_index = 0 JOIN players_rounds p ON p.round_id = r.id
        WHERE g.id BETWEEN ? AND ? AND +g.error_code = 0 AND g.player_changed = 0
              AND g.min_experience >= {EXPERIENCE} AND p.win_rate > 0.5""", section).fetchall()
    return np.array(rows, np.int64).reshape(-1, 3)


def draw_rounds(seats: np.ndarray, count: int) -> tuple:
    """
    Zieht Runden, möglichst gleich viele je Vorbild.

    :param seats: Partie-ID, Spieler-ID und Zahl der Runden je Platz eines Vorbilds.
    :param count: Zahl der Runden.
    :return: Je Zeile Partie-ID und Nummer der Runde darin, Partien in zufälliger Reihenfolge; Runden je Vorbild.
    """
    # Fester Zufall: Derselbe Aufruf zieht dieselben Runden.
    generator = np.random.default_rng(1)
    games, first, place = np.unique(seats[:, 0], return_index=True, return_inverse=True)
    lengths = seats[first, 2]
    starts = np.concatenate([[0], np.cumsum(lengths)])
    # Jede Runde bekommt eine Zufallszahl; jedes Vorbild nimmt von seinen Runden die mit den kleinsten.
    chance = generator.permutation(starts[-1]).astype(np.int32)
    order = np.argsort(seats[:, 1], kind="stable")
    lowest = np.full(starts[-1], starts[-1], np.int32)
    for seat in np.split(order, np.flatnonzero(np.diff(seats[order, 1])) + 1):
        own = np.concatenate([np.arange(starts[i], starts[i + 1]) for i in place[seat]])
        own = own[np.argsort(chance[own])]
        lowest[own] = np.minimum(lowest[own], np.arange(1, len(own) + 1))
    # Bei k Runden je Vorbild sind alle dabei, die für eins ihrer Vorbilder unter den ersten k sind.
    drawn = np.lexsort((chance, lowest))[:count]
    game = np.searchsorted(starts, drawn, "right") - 1
    picks = np.stack([games[game], drawn - starts[game]], 1)
    # Runden derselben Partie bleiben beisammen, damit keine zugleich zum Lernen und zur Kontrolle dient.
    return picks[np.lexsort((picks[:, 1], generator.permutation(len(games))[game]))], int(lowest[drawn].max())


def numbers(text: str) -> list:
    """Kartennummern zu Kürzeln ohne Leerzeichen."""
    return [CARDS[text[i:i + 2]] for i in range(0, len(text), 2)]


def breaks_house_rules(announced: list, late: bool, wish: int, history: str) -> bool:
    """
    Ob in einer Runde etwas vorkommt, das es bei uns nicht gibt.

    :param announced: Je Spieler, wann er Tichu angesagt hat: -3 = nie, -2 = großes, -1 = kleines vor dem Ende des Schupfens.
    :param late: Ob jemand Tichu angesagt hat, obwohl schon ein anderer fertig war.
    :param wish: Gewünschter Rang, 0 = keiner.
    :param history: Alle Züge der Runde.
    """
    both = any(announced[p] > -3 and announced[p + 2] > -3 for p in (0, 1))
    return both or late or -1 in announced or (wish < 2 and "Ma" in history)


def read_rounds(picks: np.ndarray) -> dict:
    """
    Liest Runden aus der Datenbank.

    :param picks: Je Zeile Partie-ID und Nummer der Runde darin.
    :return: Je Runde decks (je Spieler 14 Karten, zuerst die ersten acht), given, announced, wish, dragon, good, score, totals
             (Stand der Partie vor der Runde), lengths (Länge ihrer Züge), games (Partie-ID), numbers (Nummer der Runde darin ab 0), rates und
             experiences (Gewinnquote und Erfahrung je Spieler); dazu moves, alle Züge hintereinander (je Zug
             Spieler + 4 x Kartenzahl, dann die Karten).
    """
    db = open_database()
    columns = [[] for _ in NAMES]
    moves = bytearray()
    for game, index in picks.tolist():
        for round_id, wish, dragon, score, own, other, history in db.execute(
                """SELECT id, wish_value, dragon_recipient, score_diff, score_cum_20, score_cum_31, history
                   FROM rounds WHERE game_id = ? AND round_index = ? AND is_phoenix_low = 0""", (game, index)).fetchall():
            players = db.execute("""SELECT start_cards, schupf_cards, tichu_position, win_rate, is_tichu_suicidal,
                                    is_tichu_premature, experience FROM players_rounds WHERE round_id = ? ORDER BY player_index""",
                                 (round_id,)).fetchall()
            if breaks_house_rules([p[2] for p in players], any(p[4] for p in players), wish, history):
                continue
            start = len(moves)
            for turn in history.split("|"):
                player, _, cards = turn.split(";")[0].partition(":")
                played = numbers(cards)
                moves.append(int(player) + 4 * len(played))
                moves.extend(played)
            row = ([c for p in players for c in numbers(p[0])], [c for p in players for c in numbers(p[1])],
                   [p[2] for p in players], wish, dragon, [p[3] > 0.5 and not p[5] for p in players], score,
                   (own, other), len(moves) - start, game, index, [p[3] for p in players], [p[6] for p in players])
            for column, value in zip(columns, row):
                column.append(value)
    db.close()
    types = (np.uint8, np.uint8, np.int16, np.int8, np.int8, np.bool_, np.int16, np.int16, np.int32, np.int32,
             np.uint8, np.float32, np.int32)
    return {name: np.array(c, t) for name, c, t in zip(NAMES, columns, types)} | {"moves": np.frombuffer(bytes(moves), np.uint8)}


def read_block(job: tuple) -> None:
    """
    Liest einen Teil der Runden und speichert ihn.

    :param job: Datei des Teils, Runden wie in read_rounds().
    """
    target, picks = job
    if target.exists():
        with np.load(target) as file:
            if "picks" in file and np.array_equal(file["picks"], picks):
                return
    temporary = target.with_suffix(".tmp.npz")
    np.savez(temporary, picks=picks, **read_rounds(picks))
    temporary.replace(target)


def read_parts(paths: list) -> dict:
    """Setzt die Teile zusammen, Felder wie in read_rounds()."""
    blocks = []
    for path in paths:
        with np.load(path) as file:
            blocks.append({name: file[name] for name in (*NAMES, "moves")})
    return {name: np.concatenate([block[name] for block in blocks]) for name in (*NAMES, "moves")}


def fingerprints(decks: np.ndarray) -> np.ndarray:
    """Eine Kennung je Runde: die Karten aller Spieler, unabhängig von ihrer Reihenfolge."""
    hands = np.ascontiguousarray(np.sort(decks.reshape(-1, 4, 14), 2).reshape(-1, 56))
    return hands.view(np.dtype((np.void, 56))).ravel()


def write_check(data: dict, count: int) -> int:
    """
    Speichert Prüfpartien: Runden hinter der Stichprobe, deren Partie nicht darin vorkommt und die in keiner früheren stehen.

    :param data: Alle gelesenen Runden.
    :param count: So viele davon bilden die Stichprobe.
    :return: Zahl der Prüfrunden.
    """
    keep = ~np.isin(data["games"], data["games"][:count])
    keep[:count] = False
    for name in OLDER:
        if (TARGET.parent / name).exists():
            with np.load(TARGET.parent / name) as file:
                rest = np.flatnonzero(keep)
                keep[rest] = ~np.isin(fingerprints(data["decks"][rest]), fingerprints(file["decks"]))
    check = {name: data[name][keep] for name in NAMES} | {"moves": data["moves"][np.repeat(keep, data["lengths"])]}
    np.savez(CHECK, **check)
    return len(check["score"])


def main() -> None:
    """
    Zieht die Runden, liest und speichert sie.
    """
    parser = argparse.ArgumentParser(description="Partien der Brettspielwelt umwandeln")
    parser.add_argument("--rounds", type=int, default=1000000, help="so viele Runden sollen übrig bleiben")
    parser.add_argument("--processes", type=int, default=4)
    args = parser.parse_args()
    db = open_database()
    last = db.execute("SELECT max(id) FROM games").fetchone()[0]
    db.close()
    PARTS.mkdir(parents=True, exist_ok=True)
    step = last // 64 + 1
    with Pool(args.processes) as pool:
        seats = np.concatenate(pool.map(read_seats, [(a, a + step - 1) for a in range(1, last + 1, step)], 1))
        picks, share = draw_rounds(seats, round(args.rounds * RESERVE))
        print(f"{len(picks)} Runden gezogen, bis zu {share} je Vorbild", flush=True)
        jobs = [(PARTS / f"{i // BLOCK}.npz", picks[i:i + BLOCK]) for i in range(0, len(picks), BLOCK)]
        for number, _ in enumerate(pool.imap_unordered(read_block, jobs), 1):
            if number % 10 == 0:
                print(f"{number} von {len(jobs)} Teilen", flush=True)
    data = read_parts([path for path, _ in jobs])
    print(f"{write_check(data, args.rounds)} Runden zum Prüfen")
    data = {name: data[name][:args.rounds] for name in NAMES} | {"moves": data["moves"][:data["lengths"][:args.rounds].sum()]}
    np.savez(TARGET, **data)
    print(f"{len(data['score'])} Runden aus {len(np.unique(data['games']))} Partien, {TARGET.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
