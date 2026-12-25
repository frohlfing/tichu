"""
Liefert die Zahlen zu den Partien der Brettspielwelt, auf die sich docs/Brettspielwelt.md bezieht. Die Datenbank wird nur
gelesen.

- bestand: Partien, Runden, Stiche und Fehler
- punkte: Verteilung der Punktdifferenz je Runde und des Punktestands der Partie
- spieler: Erfahrung der Spieler (fehlerfreie Partien ohne Spielerwechsel) und unsinnige Tichu-Ansagen
- auswahl: Was übrig bleibt, je nach verlangter Mindesterfahrung und Gewinnquote
- training: Was davon in data/training/human.npz gelandet ist (erzeugt mit ai/training/prepare.py)

Aufruf: python ai/bsw/report.py [bestand punkte spieler auswahl training] [--database <Datei>]
"""

import argparse
import sqlite3
import time
from math import comb
from multiprocessing import Pool
from pathlib import Path

import numpy as np

DATA_PATH = Path(__file__).resolve().parents[2] / "data"
"""Datenverzeichnis des Projekts."""

EXPERIENCES = (0, 10, 20, 50, 100, 200, 500, 1000)
"""Mindesterfahrungen, die verglichen werden."""

PROCESSES = 4
"""Prozesse, die gleichzeitig lesen."""


def number(value: float, digits: int = 0) -> str:
    """Zahl in deutscher Schreibweise."""
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def print_table(title: str, head: tuple, rows: list) -> None:
    """Gibt eine Tabelle aus; Zahlen stehen rechtsbündig."""
    cells = [[cell if isinstance(cell, str) else number(cell) for cell in row] for row in [head, *rows]]
    widths = [max(len(row[i]) for row in cells) for i in range(len(head))]
    print(f"\n{title}\n")
    for i, row in enumerate(cells):
        texts = [isinstance(rows[0][j], str) and not rows[0][j][:1].isdigit() for j in range(len(head))] if rows else []
        print("  " + "  ".join(cell.ljust(w) if text else cell.rjust(w) for cell, w, text in zip(row, widths, texts)))
        if not i:
            print("  " + "  ".join("-" * width for width in widths))


def open_database(path: str) -> sqlite3.Connection:
    """Öffnet die Datenbank, nur zum Lesen."""
    return sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)


def query_part(job: tuple) -> list:
    """Führt eine Abfrage für einen Abschnitt der Tabelle aus."""
    path, sql, first, last = job
    return open_database(path).execute(sql, (first, last)).fetchall()


def query_parts(db: sqlite3.Connection, table: str, sql: str) -> np.ndarray:
    """
    Führt eine Abfrage abschnittsweise in mehreren Prozessen aus. Am Stück dauert sie bei den großen Tabellen sehr lange.

    :param sql: Abfrage mit zwei Platzhaltern für die erste und die letzte ID des Abschnitts.
    :return: Die Zeilen aller Abschnitte; Gruppen kommen darin mehrfach vor.
    """
    path = db.execute("PRAGMA database_list").fetchone()[2]
    last = db.execute(f"SELECT MAX(id) FROM {table}").fetchone()[0]
    step = last // 64 + 1
    with Pool(PROCESSES) as pool:
        parts = pool.map(query_part, [(path, sql, first, first + step - 1) for first in range(1, last + 1, step)], 1)
    return np.array([row for part in parts for row in part], np.float64)


def show_stock(db: sqlite3.Connection) -> None:
    """Partien, Runden, Stiche und Fehler."""
    total, clean, unchanged, rounds, clean_rounds, tricks, turns = db.execute("""
        SELECT COUNT(*), SUM(error_code = 0), SUM(error_code = 0 AND player_changed = 0), SUM(num_rounds),
               SUM(num_rounds * (error_code = 0)), SUM(num_rounds * avg_tricks_per_round * (error_code = 0)),
               SUM(num_rounds * avg_turns_per_round * (error_code = 0))
        FROM games""").fetchone()
    print_table("Bestand", ("Was", "Anzahl"), [
        ("Partien", total), ("  davon fehlerfrei", clean), ("  davon ohne Spielerwechsel", unchanged),
        ("Runden", rounds), ("  in fehlerfreien Partien", clean_rounds),
        ("Spieler", db.execute("SELECT COUNT(*) FROM players").fetchone()[0])])
    print_table("Mittelwerte der fehlerfreien Partien", ("Was", "Wert"), [
        ("Runden je Partie", number(clean_rounds / clean, 2)), ("Stiche je Runde", number(tricks / clean_rounds, 2)),
        ("Spielzüge je Runde, samt Passen", number(turns / clean_rounds, 2))])
    for table, name in (("games", "Partien"), ("rounds", "Runden")):
        rows = db.execute(f"""SELECT COALESCE(e.description, '?'), n FROM
            (SELECT error_code, COUNT(*) AS n FROM {table} GROUP BY error_code) LEFT JOIN errors e ON e.code = error_code
            ORDER BY n DESC""").fetchall()
        print_table(f"{name} nach Fehler", ("Fehler", name), rows)
    print_table("Partien nach Jahr", ("Jahr", "Partien", "fehlerfrei"), [
        (str(year), *counts) for year, *counts in
        db.execute("SELECT log_year, COUNT(*), SUM(error_code = 0) FROM games GROUP BY log_year ORDER BY log_year")])


def show_scores(db: sqlite3.Connection) -> None:
    """Punktdifferenz je Runde und Punktestand der Partie zu Beginn der Runde."""
    # Eine Runde ohne Fehler kann zu einer fehlerhaften Partie gehören; für den Punktestand zählt die ganze Partie.
    diffs, stands, low = {}, {}, 0
    cursor = db.execute("""SELECT r.error_code, g.error_code, r.score_diff, r.score_cum_20, r.score_cum_31, r.is_phoenix_low
                           FROM rounds r JOIN games g ON g.id = r.game_id""")
    for error, game_error, diff, first, second, phoenix in cursor:
        low += phoenix
        if not error:
            diffs[diff] = diffs.get(diff, 0) + 1
        if not game_error:
            stands[first] = stands.get(first, 0) + 1
            stands[second] = stands.get(second, 0) + 1
    values, counts = (np.array(column) for column in zip(*sorted(diffs.items())))
    total = counts.sum()
    mean = (values * counts).sum() / total
    print_table("Punktdifferenz je Runde (Team 20 minus Team 31, fehlerfreie Runden)", ("Was", "Wert"), [
        ("Runden", number(total)), ("Mittelwert", number(mean, 1)),
        ("Standardabweichung", number((((values - mean) ** 2 * counts).sum() / total) ** 0.5, 1))])
    share = counts.cumsum() / total
    print_table("In diesem Bereich liegen", ("Anteil der Runden", "von", "bis"), [
        (f"{percent} %", int(values[np.searchsorted(share, (100 - percent) / 200)]),
         int(values[min(np.searchsorted(share, (100 + percent) / 200), len(values) - 1)])) for percent in (50, 90, 98, 99, 100)])
    print_table("Häufigste Punktdifferenzen", ("Differenz", "Runden", "Anteil"), [
        (int(values[i]), int(counts[i]), number(100 * counts[i] / total, 1) + " %") for i in np.argsort(-counts)[:8]])
    values, counts = (np.array(column) for column in zip(*sorted(stands.items())))
    share = counts.cumsum() / counts.sum()
    distance = np.log(1000 - values)
    mean = (distance * counts).sum() / counts.sum()
    print_table("Punktestand eines Teams zu Beginn der Runde (fehlerfreie Partien)", ("Was", "Wert"), [
        ("niedrigster", number(values[0])), ("ein Viertel liegt unter", number(values[np.searchsorted(share, 0.25)])),
        ("die Hälfte liegt unter", number(values[np.searchsorted(share, 0.5)])),
        ("drei Viertel liegen unter", number(values[np.searchsorted(share, 0.75)])), ("höchster", number(values[-1])),
        ("log(1000 - Stand), Mittelwert", number(mean, 3)),
        ("log(1000 - Stand), Standardabweichung", number(((distance - mean) ** 2 * counts).sum() ** 0.5
                                                         / counts.sum() ** 0.5, 3))])
    print(f"\nRunden, in denen der Phönix auf dem niedrigeren Rang liegt: {number(low)}")


def show_players(db: sqlite3.Connection) -> None:
    """Erfahrung der Spieler und unsinnige Ansagen."""
    rows = query_parts(db, "players_rounds", """
        SELECT player_id, MAX(experience), SUM(tichu_position > -3), SUM(is_tichu_suicidal), SUM(is_tichu_premature)
        FROM players_rounds NOT INDEXED WHERE id BETWEEN ? AND ? GROUP BY player_id""")
    # Erfahrung = fehlerfreie Partien ohne Spielerwechsel vor der jeweiligen Partie (import.py); hier die vor der letzten.
    games = np.full(int(rows[:, 0].max()) + 1, -1)
    np.maximum.at(games, rows[:, 0].astype(int), rows[:, 1].astype(int))
    games = games[games >= 0]
    print_table("Erfahrung der Spieler in ihrer letzten Partie", ("Anteil der Spieler", "höchstens"), [
        (f"{percent} %", int(np.quantile(games, percent / 100, method="inverted_cdf"))) for percent in (50, 75, 90, 99, 100)])
    print_table("Spieler mit mindestens dieser Erfahrung", ("Erfahrung", "Spieler", "Anteil"), [
        (limit, int((games >= limit).sum()), number(100 * (games >= limit).mean(), 1) + " %") for limit in EXPERIENCES[1:]])
    print_table("Tichu-Ansagen", ("Was", "Anzahl"), [
        ("alle", int(rows[:, 2].sum())), ("obwohl schon jemand fertig war", int(rows[:, 3].sum())),
        ("verfrüht, ohne direkt danach selbst auszuspielen", int(rows[:, 4].sum()))])


def show_selection(db: sqlite3.Connection) -> None:
    """Was je nach Mindesterfahrung und Gewinnquote übrig bleibt."""
    rows = query_parts(db, "games", """
        SELECT min_experience, player_changed, COUNT(*), SUM(num_rounds), SUM(good > 0), SUM(good), SUM(rates), SUM(good_rates)
        FROM (SELECT g.id, g.min_experience, g.player_changed, g.num_rounds, SUM(p.win_rate > 0.5) AS good,
                     SUM(p.win_rate) AS rates, SUM(p.win_rate * (p.win_rate > 0.5)) AS good_rates
              FROM games g JOIN rounds r ON r.game_id = g.id AND r.round_index = 0
              JOIN players_rounds p ON p.round_id = r.id
              WHERE g.id BETWEEN ? AND ? AND +g.error_code = 0 GROUP BY g.id)
        GROUP BY min_experience, player_changed""")

    def summary(limit: int, with_changed: bool) -> np.ndarray:
        return rows[(rows[:, 0] >= limit) & (with_changed | (rows[:, 1] == 0))].sum(0)

    result = []
    for limit in EXPERIENCES:
        _, _, games, _, some, good, rates, good_rates = summary(limit, False)
        result.append((limit, int(summary(limit, True)[2]), int(games), number(100 * some / games) + " %",
                       number(100 * good / games / 4) + " %", number(100 * rates / games / 4, 1) + " %",
                       number(100 * good_rates / good, 1) + " %"))
    print_table("Fehlerfreie Partien, in denen alle vier Spieler diese Erfahrung haben. Gute Spieler: Gewinnquote über 50 %.\n"
                "Alles ab der dritten Spalte ohne Partien mit Spielerwechsel.",
                ("Erfahrung ab", "Partien", "ohne Wechsel", "mit gutem Spieler", "gute Plätze", "Quote aller", "Quote der guten"),
                result)
    print_table("Wer auf Dauer nur 40 % gewinnt, hat trotzdem über 50 % nach", ("Partien", "Wahrscheinlichkeit"), [
        (n, number(100 * sum(comb(n, k) * 0.4 ** k * 0.6 ** (n - k) for k in range(n // 2 + 1, n + 1)), 1) + " %")
        for n in EXPERIENCES[1:6]])


def show_training(db: sqlite3.Connection) -> None:
    """Was in der Stichprobe zum Lernen steckt."""
    folder = DATA_PATH / "training"
    blocks = sorted(int(file.stem) for file in (folder / "human").glob("*.npz") if file.stem.isdigit())
    if not blocks:
        print("\nKeine Stichprobe vorhanden, siehe ai/training/prepare.py.")
        return
    seen, passed, changed = np.sum([db.execute("""
        SELECT COUNT(*), SUM(error_code = 0 AND min_experience >= 50),
               SUM(error_code = 0 AND min_experience >= 50 AND player_changed) FROM games WHERE id >= ? AND id < ?""",
        (first, first + 2500)).fetchone() for first in blocks], 0)
    with np.load(folder / "human.npz") as data:
        good = data["good"]
    print_table("Stichprobe zum Lernen", ("Was", "Wert"), [
        ("Blöcke zu 2500 Partien", number(len(blocks))), ("Partien durchgesehen", number(seen)),
        ("  davon passend", number(passed)), ("  davon mit Spielerwechsel", number(changed)), ("Runden", number(len(good))),
        ("Plätze, von denen gelernt wird", number(100 * good.mean(), 1) + " %"),
        ("Runden mit mindestens einem solchen Platz", number(100 * good.any(1).mean(), 1) + " %")])


PARTS = {"bestand": show_stock, "punkte": show_scores, "spieler": show_players, "auswahl": show_selection,
         "training": show_training}
"""Teile der Auswertung."""


def main() -> None:
    """
    Gibt die gewünschten Teile aus, ohne Angabe alle.
    """
    parser = argparse.ArgumentParser(description="Zahlen zu den Partien der Brettspielwelt")
    parser.add_argument("parts", nargs="*", metavar="Teil", help=", ".join(PARTS))
    parser.add_argument("--database", type=Path, default=DATA_PATH / "bsw" / "bsw.sqlite", help="Datei der Datenbank")
    args = parser.parse_args()
    if unknown := set(args.parts) - set(PARTS):
        parser.error(f"unbekannter Teil: {', '.join(sorted(unknown))}")
    db = open_database(str(args.database.resolve()))
    for name in args.parts or PARTS:
        start = time.time()
        print(f"\n=== {name} ===")
        PARTS[name](db)
        print(f"\n({number(time.time() - start)} s)", flush=True)


if __name__ == "__main__":
    main()
