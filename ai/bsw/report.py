"""
Wertet die Partien der Brettspielwelt aus und schreibt das Ergebnis nach data/bsw/report.json. Angezeigt wird es von
public/dev/report/bsw.php, erklärt in docs/Brettspielwelt.md. Die Datenbank wird nur gelesen.

- bestand: Partien, Runden, Stiche und Fehler
- punkte: Verteilung der Punktdifferenz je Runde und des Punktestands der Partie
- spieler: Erfahrung der Spieler (fehlerfreie Partien ohne Spielerwechsel) und unsinnige Tichu-Ansagen
- auswahl: Was übrig bleibt, je nach verlangter Mindesterfahrung und Gewinnquote
- ziehung: Wie viele Runden je Vorbild man ziehen muss, um auf eine bestimmte Menge zu kommen
- training: Was davon in data/training/bsw-sample-v3.npz gelandet ist (erzeugt mit ai/training/prepare.py)
- vergleich: Ob diese Stichprobe zur Gesamtheit passt (sample.py)

Ohne Angabe werden alle Teile berechnet, das dauert einige Minuten. Einzelne Teile ersetzen nur sich selbst.
Nach einem Import oder einer neuen Stichprobe noch einmal aufrufen.

Aufruf: python ai/bsw/report.py [bestand punkte spieler auswahl ziehung training vergleich] [--database <Datei>]
"""

import argparse
import json
import sqlite3
import time
from math import comb
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from sample import compare, fewest_rounds, read_seats, rounds_each

DATA_PATH = Path(__file__).resolve().parents[2] / "data"
"""Datenverzeichnis des Projekts."""

EXPERIENCES = (0, 10, 20, 50, 100, 200, 500, 1000)
"""Mindesterfahrungen, die verglichen werden."""

EXPERIENCE = 50
"""Mindesterfahrung für die Auswahl zum Lernen, wie in ai/training/prepare.py."""

DRAWS = (50, 100, 200, 300, 500, 1000)
"""Runden je Vorbild, die verglichen werden."""

DRAWN = 1190000
"""So viele Runden zieht ai/training/prepare.py, damit nach Abzug der Hausregeln eine Million bleibt."""

PROCESSES = 4
"""Prozesse, die gleichzeitig lesen."""


def number(value: float, digits: int = 0) -> str:
    """Zahl in deutscher Schreibweise."""
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def table(title: str, head: tuple, rows: list, bars: int | None = None) -> dict:
    """
    Baut eine Tabelle für die Seite.

    :param title: Überschrift.
    :param head: Spaltenköpfe.
    :param rows: Zeilen; Zahlen werden formatiert.
    :param bars: Spalte, deren Zahlen zusätzlich als Balken erscheinen.
    """
    return {"title": title, "head": head, "rows": [[c if isinstance(c, str) else number(c) for c in row] for row in rows],
            "column": bars, "bars": [] if bars is None else [int(row[bars]) for row in rows]}


def open_database(path: str) -> sqlite3.Connection:
    """Öffnet die Datenbank, nur zum Lesen."""
    return sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)


def query_part(job: tuple) -> np.ndarray:
    """Führt eine Abfrage für einen Abschnitt der Tabelle aus."""
    path, sql, first, last = job
    return np.array(open_database(path).execute(sql, (first, last)).fetchall(), np.float64)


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
    return np.concatenate([part for part in parts if len(part)])


def report_stock(db: sqlite3.Connection) -> list:
    """Partien, Runden, Stiche und Fehler."""
    blocks = []
    total, clean, unchanged, rounds, clean_rounds, tricks, turns = db.execute("""
        SELECT COUNT(*), SUM(error_code = 0), SUM(error_code = 0 AND player_changed = 0), SUM(num_rounds),
               SUM(num_rounds * (error_code = 0)), SUM(num_rounds * avg_tricks_per_round * (error_code = 0)),
               SUM(num_rounds * avg_turns_per_round * (error_code = 0))
        FROM games""").fetchone()
    blocks.append(table("Bestand", ("Was", "Anzahl"), [
        ("Partien", total), ("– davon fehlerfrei", clean), ("– davon ohne Spielerwechsel", unchanged),
        ("Runden", rounds), ("– in fehlerfreien Partien", clean_rounds),
        ("Spieler", db.execute("SELECT COUNT(*) FROM players").fetchone()[0])]))
    blocks.append(table("Mittelwerte der fehlerfreien Partien", ("Was", "Wert"), [
        ("Runden je Partie", number(clean_rounds / clean, 2)), ("Stiche je Runde", number(tricks / clean_rounds, 2)),
        ("Spielzüge je Runde, samt Passen", number(turns / clean_rounds, 2))]))
    for source, name in (("games", "Partien"), ("rounds", "Runden")):
        rows = db.execute(f"""SELECT COALESCE(e.description, '?'), n FROM
            (SELECT error_code, COUNT(*) AS n FROM {source} GROUP BY error_code) LEFT JOIN errors e ON e.code = error_code
            ORDER BY n DESC""").fetchall()
        blocks.append(table(f"{name} nach Fehler", ("Fehler", name), rows))
    blocks.append(table("Partien nach Jahr", ("Jahr", "Partien", "fehlerfrei"), [
        (str(year), *counts) for year, *counts in
        db.execute("SELECT log_year, COUNT(*), SUM(error_code = 0) FROM games GROUP BY log_year ORDER BY log_year")], 1))
    return blocks


def report_scores(db: sqlite3.Connection) -> list:
    """Punktdifferenz je Runde und Punktestand der Partie zu Beginn der Runde."""
    blocks = []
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
    blocks.append(table("Punktdifferenz je Runde (Team 20 minus Team 31, fehlerfreie Runden)", ("Was", "Wert"), [
        ("Runden", number(total)), ("Mittelwert", number(mean, 1)),
        ("Standardabweichung", number((((values - mean) ** 2 * counts).sum() / total) ** 0.5, 1))]))
    share = counts.cumsum() / total
    blocks.append(table("In diesem Bereich liegen", ("Anteil der Runden", "von", "bis"), [
        (f"{percent} %", int(values[np.searchsorted(share, (100 - percent) / 200)]),
         int(values[min(np.searchsorted(share, (100 + percent) / 200), len(values) - 1)])) for percent in (50, 90, 98, 99, 100)]))
    blocks.append(table("Häufigste Punktdifferenzen", ("Differenz", "Runden", "Anteil"), [
        (int(values[i]), int(counts[i]), number(100 * counts[i] / total, 1) + " %") for i in np.argsort(-counts)[:8]], 1))
    values, counts = (np.array(column) for column in zip(*sorted(stands.items())))
    share = counts.cumsum() / counts.sum()
    distance = np.log(1000 - values)
    mean = (distance * counts).sum() / counts.sum()
    blocks.append(table("Punktestand eines Teams zu Beginn der Runde (fehlerfreie Partien)", ("Was", "Wert"), [
        ("niedrigster", number(values[0])), ("ein Viertel liegt unter", number(values[np.searchsorted(share, 0.25)])),
        ("die Hälfte liegt unter", number(values[np.searchsorted(share, 0.5)])),
        ("drei Viertel liegen unter", number(values[np.searchsorted(share, 0.75)])), ("höchster", number(values[-1])),
        ("log(1000 - Stand), Mittelwert", number(mean, 3)),
        ("log(1000 - Stand), Standardabweichung", number(((distance - mean) ** 2 * counts).sum() ** 0.5
                                                         / counts.sum() ** 0.5, 3))]))
    blocks.append({"text": f"Runden, in denen der Phönix auf dem niedrigeren Rang liegt: {number(low)}"})
    return blocks


def report_players(db: sqlite3.Connection) -> list:
    """Erfahrung der Spieler und unsinnige Ansagen."""
    blocks = []
    rows = query_parts(db, "players_rounds", """
        SELECT player_id, MAX(experience), SUM(tichu_position > -3), SUM(is_tichu_suicidal), SUM(is_tichu_premature)
        FROM players_rounds NOT INDEXED WHERE id BETWEEN ? AND ? GROUP BY player_id""")
    # Erfahrung = fehlerfreie Partien ohne Spielerwechsel vor der jeweiligen Partie (import.py); hier die vor der letzten.
    games = np.full(int(rows[:, 0].max()) + 1, -1)
    np.maximum.at(games, rows[:, 0].astype(int), rows[:, 1].astype(int))
    games = games[games >= 0]
    blocks.append(table("Erfahrung der Spieler in ihrer letzten Partie", ("Anteil der Spieler", "höchstens"), [
        (f"{percent} %", int(np.quantile(games, percent / 100, method="inverted_cdf"))) for percent in (50, 75, 90, 99, 100)]))
    blocks.append(table("Spieler mit mindestens dieser Erfahrung", ("Erfahrung", "Spieler", "Anteil"), [
        (limit, int((games >= limit).sum()), number(100 * (games >= limit).mean(), 1) + " %") for limit in EXPERIENCES[1:]], 1))
    blocks.append(table("Tichu-Ansagen", ("Was", "Anzahl"), [
        ("alle", int(rows[:, 2].sum())), ("obwohl schon jemand fertig war", int(rows[:, 3].sum())),
        ("verfrüht, ohne direkt danach selbst auszuspielen", int(rows[:, 4].sum()))]))
    return blocks


def report_selection(db: sqlite3.Connection) -> list:
    """Was je nach Mindesterfahrung und Gewinnquote übrig bleibt."""
    blocks = []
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
    blocks.append(table("Fehlerfreie Partien, in denen alle vier Spieler diese Erfahrung haben",
                ("Erfahrung ab", "Partien", "ohne Spielerwechsel", "mit mindestens einem Vorbild",
                "Plätze von Vorbildern", "Gewinnquote aller", "Gewinnquote der Vorbilder"),
                result, 2))
    blocks.append({"text": "Vorbilder haben eine Gewinnquote über 50 %. Alles ab der dritten Spalte zählt nur Partien ohne Spielerwechsel."})
    points = [(limit, float(100 * (row := summary(limit, False))[6] / row[2] / 4)) for limit in
              (0, 10, 20, 30, 40, 50, 60, 80, 100, 150, 200, 300, 400, 500, 750, 1000)]
    lines = [np.polyfit(*zip(*part), 1).tolist() for part in (points[:4], points[-4:])]
    bend = (lines[1][1] - lines[0][1]) / (lines[0][0] - lines[1][0])
    blocks.append({"title": "Mittlere Gewinnquote aller Spieler je nach Mindesterfahrung", "points": points, "lines": lines, "bend": bend,
                   "text": "Die Quote steigt erst steil, dann flach. Die Geraden durch Anfang (0 bis 30) und Ende (400 bis 1.000) "
                           f"schneiden sich bei {number(bend)} Partien. Bis dahin lohnt sich eine strengere Grenze am meisten."})
    blocks.append(table("Wer auf Dauer nur 40 % gewinnt, hat trotzdem über 50 % nach", ("Partien", "Wahrscheinlichkeit"), [
        (n, number(100 * sum(comb(n, k) * 0.4 ** k * 0.6 ** (n - k) for k in range(n // 2 + 1, n + 1)), 1) + " %")
        for n in EXPERIENCES[1:6]]))
    return blocks


def report_draw(db: sqlite3.Connection) -> list:
    """Was zusammenkommt, wenn je Vorbild gleich viele Runden gezogen werden."""
    with Pool(PROCESSES) as pool:
        seats = read_seats(db, pool)
    games, lengths, fewest, place = fewest_rounds(seats)
    own = np.bincount(seats[:, 1], seats[:, 2])
    counts = np.sort(own[own > 0])
    blocks = [table(f"Partien ohne Spielerwechsel, alle vier mit mindestens {EXPERIENCE} Partien Erfahrung", ("Was", "Anzahl"), [
        ("Partien mit mindestens einem Vorbild", len(games)), ("Runden darin", int(lengths.sum())), ("Vorbilder", len(counts))]),
        table("Runden je Vorbild", ("Anteil der Vorbilder", "höchstens"), [
            (f"{percent} %", int(np.quantile(counts, percent / 100, method="inverted_cdf"))) for percent in (10, 25, 50, 75, 90, 99, 100)])]
    result, needed = [], rounds_each(lengths, fewest, DRAWN)
    for draw in sorted((*DRAWS, needed, int(counts[-1]))):
        chance = np.minimum(1, draw / fewest)
        examples = np.sort(np.bincount(seats[:, 1], (lengths * chance)[place]))[::-1]
        result.append(("alle" if draw == counts[-1] else number(draw) + (" (gewählt)" if draw == needed else ""),
                       int((lengths * chance).sum()), int((1 - (1 - chance) ** lengths).sum()), number(100 * (counts <= draw).mean()) + " %",
                       number(100 * examples[:100].sum() / examples.sum(), 1) + " %"))
    blocks.append(table("Gleich viele Runden je Vorbild", ("Runden je Vorbild", "Runden", "aus so vielen Partien",
                        "Vorbilder, die mit allen Runden dabei sind", "Anteil der 100 häufigsten Vorbilder an den Beispielen"), result, 1))
    blocks.append({"text": "Wer weniger Runden hat, ist mit allen dabei. Runden mit Hausregel-Verstoß sind hier noch mitgezählt."})
    return blocks


def report_training(db: sqlite3.Connection) -> list:
    """Was in der Stichprobe zum Lernen steckt."""
    blocks = []
    folder = DATA_PATH / "training"
    if not (folder / "bsw-sample-v3.npz").exists():
        return [{"text": "Keine Stichprobe vorhanden, siehe ai/training/prepare.py."}]
    with np.load(folder / "bsw-sample-v3.npz") as data:
        good, games = data["good"], np.unique(data["games"]).tolist()
    seats = np.array([row for i in range(0, len(games), 500) for row in db.execute(f"""
        SELECT p.player_id, p.win_rate FROM rounds r JOIN players_rounds p ON p.round_id = r.id
        WHERE r.round_index = 0 AND r.game_id IN ({",".join(map(str, games[i:i + 500]))})""")])
    blocks.append(table("Stichprobe zum Lernen", ("Was", "Wert"), [
        ("Partien", number(len(games))), ("Spieler", number(len(np.unique(seats[:, 0])))),
        ("– davon Vorbilder", number(len(np.unique(seats[seats[:, 1] > 0.5, 0])))), ("Runden", number(len(good))),
        ("Plätze, von denen gelernt wird", number(100 * good.mean(), 1) + " %"),
        ("Runden mit mindestens einem solchen Platz", number(100 * good.any(1).mean(), 1) + " %")]))
    return blocks


def report_comparison(db: sqlite3.Connection) -> list:
    """Ob die Stichprobe zur Gesamtheit passt."""
    blocks, groups = [], {}
    results = compare(db, PROCESSES)
    outside = sum(abs(value - expected) > 2 * error for *_, expected, value, error, _ in results)
    blocks.append({"text": f"{outside} von {len(results)} Merkmalen liegen weiter auseinander als der doppelte Zufall (±). "
                           f"Rund {number(0.05 * len(results))} wären auch bei einer perfekten Ziehung zu erwarten."})
    for group, name, everyone, expected, value, error, mean in results:
        factor, unit = (1, "") if mean else (100, " %")
        groups.setdefault(group, []).append((name, *(number(factor * x, 2) + unit for x in (everyone, expected, value)),
                                             f"{'+' if value > expected else '−'}{number(factor * abs(value - expected), 2)} ± {number(factor * error, 2)}"))
    for group, rows in groups.items():
        blocks.append(table(group, ("Merkmal", "Gesamtheit", "Gesamtheit, alle Vorbilder zählen gleich", "Stichprobe", "Abstand"), rows))
    return blocks


PARTS = {"bestand": report_stock, "punkte": report_scores, "spieler": report_players, "auswahl": report_selection,
         "ziehung": report_draw, "training": report_training,
         "vergleich": report_comparison}
"""Teile der Auswertung."""


def main() -> None:
    """
    Berechnet die gewünschten Teile, ohne Angabe alle, und speichert sie.
    """
    parser = argparse.ArgumentParser(description="Partien der Brettspielwelt auswerten")
    parser.add_argument("parts", nargs="*", metavar="Teil", help=", ".join(PARTS))
    parser.add_argument("--database", type=Path, default=DATA_PATH / "bsw" / "bsw.sqlite", help="Datei der Datenbank")
    args = parser.parse_args()
    if unknown := set(args.parts) - set(PARTS):
        parser.error(f"unbekannter Teil: {', '.join(sorted(unknown))}")
    db = open_database(str(args.database.resolve()))
    target = args.database.parent / "report.json"
    report = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    for name in args.parts or PARTS:
        start = time.time()
        report[name] = {"time": round(start), "blocks": PARTS[name](db)}
        target.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        print(f"{name}: {number(time.time() - start)} s", flush=True)


if __name__ == "__main__":
    main()
