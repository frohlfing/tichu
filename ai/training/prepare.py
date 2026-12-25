"""
Wandelt Partien der Brettspielwelt in ein kompaktes Format zum Lernen um: data/training/human.npz (ohne Spielernamen).

Auswahl nach docs/Brettspielwelt.md: fehlerfreie Partien, in denen alle vier Spieler mindestens 50 Partien Erfahrung haben.
Gelernt wird später nur von Spielern mit mehr als 50 % Gewinnquote und ohne unsinnige Tichu-Ansage (Feld "good").

Jeder Block wird einzeln in data/training/human/ gespeichert; ein neuer Aufruf macht dort weiter.

Aufruf: python ai/training/prepare.py [--games 200000] [--processes 4]
"""

import argparse
import sqlite3
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import config

DATABASE = Path(config.DATA_PATH, "bsw", "bsw.sqlite")
"""Die Partien."""

TARGET = Path(config.DATA_PATH, "training", "human.npz")
"""Ergebnis."""

PARTS = Path(config.DATA_PATH, "training", "human")
"""Zwischenergebnisse, eine Datei je Block."""

NAMES = ("decks", "given", "announced", "wish", "dragon", "good", "score", "lengths")
"""Felder je Runde."""

BLOCK = 2500
"""So viele Partien liest ein Prozess am Stück."""

RANKS = "23456789ZBDKA"
CARDS = {"Hu": 0, "Ma": 1, "Dr": 54, "Ph": 55} | {s + r: 2 + 4 * i + j for i, r in enumerate(RANKS)
                                                  for j, s in enumerate("SBGR")}
"""Kürzel => Nummer wie in lib/engine.py."""


def numbers(text: str) -> list:
    """Kartennummern zu Kürzeln ohne Leerzeichen."""
    return [CARDS[text[i:i + 2]] for i in range(0, len(text), 2)]


def read_block(first: int) -> None:
    """
    Liest einen Block Partien und speichert ihn.

    :param first: Erste Partie-ID.
    Je Runde: decks (je Spieler 14 Karten, zuerst die ersten acht), given, announced, wish, dragon, good, score, lengths
    (Länge ihrer Züge); dazu moves, alle Züge hintereinander (je Zug Spieler + 4 x Kartenzahl, dann die Karten).
    """
    if (PARTS / f"{first}.npz").exists():
        return
    db = sqlite3.connect(f"file:{DATABASE.as_posix()}?mode=ro", uri=True)
    columns = [[] for _ in range(8)]
    moves = bytearray()
    query = """SELECT r.id, r.wish_value, r.dragon_recipient, r.score_diff, r.history
               FROM games g JOIN rounds r ON r.game_id = g.id
               WHERE g.id >= ? AND g.id < ? AND g.error_code = 0 AND g.min_experience >= 50 AND r.error_code = 0
                 AND r.is_phoenix_low = 0"""
    for round_id, wish, dragon, score, history in db.execute(query, (first, first + BLOCK)).fetchall():
        players = db.execute("""SELECT start_cards, schupf_cards, tichu_position, win_rate, is_tichu_suicidal,
                                is_tichu_premature FROM players_rounds WHERE round_id = ? ORDER BY player_index""",
                             (round_id,)).fetchall()
        start = len(moves)
        for turn in history.split("|"):
            player, _, cards = turn.split(";")[0].partition(":")
            played = numbers(cards)
            moves.append(int(player) + 4 * len(played))
            moves.extend(played)
        row = ([c for p in players for c in numbers(p[0])], [c for p in players for c in numbers(p[1])],
               [p[2] for p in players], wish, dragon, [p[3] > 0.5 and not p[4] and not p[5] for p in players], score,
               len(moves) - start)
        for column, value in zip(columns, row):
            column.append(value)
    db.close()
    types = (np.uint8, np.uint8, np.int16, np.int8, np.int8, np.bool_, np.int16, np.int32)
    data = {name: np.array(c, t) for name, c, t in zip(NAMES, columns, types)}
    temporary = PARTS / f"{first}.tmp.npz"
    np.savez(temporary, moves=np.frombuffer(bytes(moves), np.uint8), **data)
    temporary.replace(PARTS / f"{first}.npz")


def main() -> None:
    """
    Liest gleichmäßig über alle Jahre verteilte Blöcke und speichert sie gemischt.
    """
    parser = argparse.ArgumentParser(description="Partien der Brettspielwelt umwandeln")
    parser.add_argument("--games", type=int, default=200000, help="so viele Partien durchsehen")
    parser.add_argument("--processes", type=int, default=4)
    args = parser.parse_args()
    db = sqlite3.connect(f"file:{DATABASE.as_posix()}?mode=ro", uri=True)
    low, high = db.execute("SELECT min(id), max(id) FROM games").fetchone()
    db.close()
    # Feste zufällige Reihenfolge über alle Jahre: Mehr Partien setzen die Auswahl fort.
    starts = np.random.default_rng(1).permutation(np.arange(low, high - BLOCK, BLOCK))[:args.games // BLOCK].tolist()
    PARTS.mkdir(parents=True, exist_ok=True)
    with Pool(args.processes) as pool:
        for number, _ in enumerate(pool.imap_unordered(read_block, starts), 1):
            if number % 10 == 0:
                print(f"{number} von {len(starts)} Blöcken", flush=True)
    blocks = []
    for first in starts:
        with np.load(PARTS / f"{first}.npz") as file:
            if len(file["score"]):
                blocks.append(dict(file))
    data = {name: np.concatenate([block[name] for block in blocks]) for name in (*NAMES, "moves")}
    np.savez(TARGET, **data)
    print(f"{len(data['score'])} Runden, {TARGET.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
