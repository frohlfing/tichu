"""
Vergleicht die Agenten miteinander: jeder gegen jeden, jede Kartenverteilung zweimal mit vertauschten Teams. Misst außerdem,
wie gut heuristik-agent und statistik-v1-agent ihre Chancen schätzen. Schreibt data/training/comparison.json und die Diagramme
docs/Statistik-Vergleich.svg und docs/Statistik-Schaetzung.svg. Beschrieben sind die Agenten in docs/KI-Vergleich.md, die
statistik-agents und die Diagramme in docs/Wahrscheinlichkeitsberechnung.md.

Aufruf: python ai/training/compare.py <Lauf des Netzes> [--deals 10000] [--workers 6] [--draw]
"""

import argparse
import itertools
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import config
from agents import heuristic_agent, statistic_agent
from lib import engine as e
from lib.hands import NAMES, has_combination, has_flush
from lib.play import HEURISTIC, RANDOM, STATISTIC_V1, STATISTIC_V2, duel
from measure import load

PLAYERS = {"random-agent": RANDOM, "statistik-v1-agent": STATISTIC_V1, "statistik-v2-agent": STATISTIC_V2,
           "heuristik-agent": HEURISTIC}
"""Die Agenten ohne Netz und ihre Nummer in lib/play.py."""

RESULT = Path(config.DATA_PATH, "training", "comparison.json")
"""Ergebnis des letzten Vergleichs."""

DOCS = Path(config.DATA_PATH, "..", "docs")
"""Ordner der Diagramme."""

STYLE = """<style>
text { font: 14px system-ui, sans-serif; fill: #191919; } .muted { fill: #666666; font-size: 13px; }
.page { fill: #ffffff; } .a { fill: #257de0; } .b { fill: #f47230; }
.line { stroke: #666666; } .error { stroke: #191919; stroke-width: 1.5; }
@media (prefers-color-scheme: dark) { text { fill: #efefef; } .muted { fill: #9c9c9c; } .page { fill: #191919; }
.a { fill: #338ced; } .b { fill: #e76624; } .line { stroke: #9c9c9c; } .error { stroke: #efefef; } }
</style>"""


def play_all(name: str, net: tuple, whole: bool, deals: int, workers: int) -> dict:
    """
    Lässt jeden Agenten gegen jeden spielen.

    :param name: Lauf des Netzes, z. B. behavior-selfplay-279k-v2.
    :return: "A gegen B" => [Punkte je Runde aus Sicht von A, Standardfehler].
    """
    result = {}
    with ThreadPoolExecutor(workers) as pool:
        for (a, number_a), (b, number_b) in itertools.combinations([*PLAYERS.items(), (name, 0)], 2):
            jobs = [pool.submit(duel, deals // workers, random.getrandbits(31), (net, net), number_a, number_b,
                                np.array([whole, whole])) for _ in range(workers)]
            points = np.concatenate([job.result()[0] for job in jobs])
            result[f"{a} gegen {b}"] = [round(points.mean(), 2), round(points.std() / len(points) ** 0.5, 2)]
            print(f"{a} gegen {b}: {points.mean():+.1f} ± {points.std() / len(points) ** 0.5:.1f}", flush=True)
    return result


def measure_errors(positions: int, samples: int) -> dict:
    """
    Prüft die Schätzungen: verteilt die verdeckten Karten immer wieder neu und zählt, wie oft ein Mitspieler wirklich
    überstechen kann.

    :return: Typ => [mittlerer Fehler des heuristik-agent, des statistik-v1-agent, Zahl der Kombinationen], in Prozentpunkten.
    """
    work, s, errors = e.new_workspace(), np.zeros(e.SIZE, np.int64), {}
    while positions:
        e.start_round(s, np.random.permutation(56))
        for p in range(4):
            e.decide_grand(s, p, False)
        for p in range(4):
            e.give_cards(s, p, *heuristic_agent.decide_schupf(work, s, p))
        while s[e.PHASE] != e.OVER:
            turn = s[e.TURN]
            if s[e.PHASE] == e.WISH:
                e.make_wish(s, heuristic_agent.decide_wish(s, turn))
            elif s[e.PHASE] != e.PLAY:
                e.take_trick(s, heuristic_agent.decide_dragon(s, turn) if s[e.PHASE] == e.DRAGON else turn)
            else:
                if positions and random.random() < 0.1:
                    positions -= 1
                    _measure_position(work, s, turn, samples, errors)
                index = heuristic_agent.play(work, s, turn)
                e.play_cards(s, turn, *(work[0][index] if index >= 0 else np.zeros(4, np.int64)))
    return {NAMES[kind]: [round(100 * float(np.mean(column)), 1) for column in zip(*rows)] + [len(rows)]
            for kind, rows in sorted(errors.items(), reverse=True)}


def _measure_position(work, s, player: int, samples: int, errors: dict) -> None:
    """Fehler beider Schätzungen für eine Kombination je Typ auf der Hand des Spielers."""
    n = e.build_combinations(work, s[e.HANDS + player])
    chosen = {}
    for i in np.random.permutation(n):
        cards, kind, length, rank = (int(x) for x in work[0][i])
        # Hund und Phönix haben eigene Regeln, Bomben sind auf der Hand zu selten.
        if kind != e.BOMB and cards not in (e.DOG, e.PHOENIX):
            chosen.setdefault(kind, (i, length, rank // 2))
    estimates = []
    for rate in (lambda: heuristic_agent.add_chances(work, n, s, player), lambda: statistic_agent.add_chances(work, n, s, player, 1)):
        rate()
        estimates.append(work[4][:n, 1].copy())
    played = sum(int(s[e.PLAYED_BY + p]) for p in range(4))
    hidden = [card for card in range(56) if not (played | int(s[e.HANDS + player])) >> card & 1]
    sizes = [int(e.count_cards(s[e.HANDS + (player + offset) % 4])) for offset in (1, 2, 3)]
    hits = dict.fromkeys(chosen, 0)
    for _ in range(samples):
        random.shuffle(hidden)
        ends = np.cumsum(sizes)
        hands = [hidden[end - size:end] for end, size in zip(ends, sizes)]
        if any(has_combination(hand, e.BOMB, 4, 0, 99) or has_flush(hand, 5, 5) for hand in hands):
            hits = {kind: number + 1 for kind, number in hits.items()}
            continue
        for kind, (_, length, rank) in chosen.items():
            hits[kind] += any(has_combination(hand, kind, length, rank, 99) for hand in hands)
    for kind, (i, _, _) in chosen.items():
        errors.setdefault(kind, []).append([abs(estimate[i] - hits[kind] / samples) for estimate in estimates])


def number(value: float) -> str:
    """Zahl mit Vorzeichen und Komma."""
    return f"{value:+.1f}".replace("-", "−").replace(".", ",")


def draw_points(name: str, result: dict) -> str:
    """Balken: Punkte je Runde gegen den heuristik-agent, mit 95-%-Bereich."""
    base = "heuristik-agent"
    rows = []
    for name in (*PLAYERS, name):
        points, error = result.get(f"{name} gegen {base}") or result.get(f"{base} gegen {name}") or (0, 0)
        rows.append((name, points if f"{name} gegen {base}" in result else -points, 1.96 * error))
    low, high = min(row[1] for row in rows), max(row[1] for row in rows)
    left, right, top = 260, 680, 74

    def x(value: float) -> float:
        return left + (value - low) / (high - low) * (right - left)

    parts = ['<text x="20" y="28" font-weight="600">Statistik-KI: Spielt sie mit genauen Wahrscheinlichkeiten besser?</text>',
             '<text x="20" y="50" class="muted">Punkte je Runde gegen den heuristik-agent. Rechts der Linie besser, links '
             'schlechter. Strich: 95-%-Bereich.</text>']
    for i, (name, points, error) in enumerate(rows):
        y = top + 34 * i
        a, b = sorted((x(0), x(points)))
        parts.append(f'<text x="20" y="{y + 15}">{name}</text>')
        parts.append(f'<rect class="a" x="{a:.1f}" y="{y}" width="{max(b - a, 1):.1f}" height="20" rx="2"/>')
        if error:
            parts.append(f'<path class="error" d="M{x(points - error):.1f} {y + 10}H{x(points + error):.1f}"/>')
        label = f"{number(points)} ± {error:.1f}".replace(".", ",") if error else "Maßstab: 0"
        end = max(x(points + error), x(0)) + 8
        parts.append(f'<text x="{end:.1f}" y="{y + 15}">{label}</text>')
    parts.append(f'<path class="line" d="M{x(0):.1f} {top - 6}V{top + 34 * len(rows) - 8}"/>')
    return _svg(800, top + 34 * len(rows) + 8, "Statistik-KI: Punkte je Runde gegen den heuristik-agent", parts)


def draw_errors(errors: dict) -> str:
    """Balkenpaare: mittlerer Fehler der Schätzung je Typ."""
    left, width, top = 130, 560, 96
    most = max(max(row[:2]) for row in errors.values())
    parts = ['<text x="20" y="28" font-weight="600">Statistik-KI: Wie genau schätzt sie, ob mich jemand überstechen kann?</text>',
             '<text x="20" y="50" class="muted">Mittlerer Abstand zur wahren Wahrscheinlichkeit in Prozentpunkten. '
             'Kürzer ist besser.</text>',
             '<rect class="b" x="20" y="64" width="12" height="12" rx="2"/><text x="38" y="75" class="muted">heuristik-agent</text>',
             '<rect class="a" x="140" y="64" width="12" height="12" rx="2"/><text x="158" y="75" class="muted">statistik-v1-agent</text>']
    for i, (name, (rule, table, _)) in enumerate(errors.items()):
        y = top + 44 * i
        parts.append(f'<text x="20" y="{y + 21}">{name}</text>')
        for style, value, offset in (("b", rule, 0), ("a", table, 16)):
            parts.append(f'<rect class="{style}" x="{left}" y="{y + offset}" width="{value / most * width:.1f}" '
                         'height="14" rx="2"/>')
            parts.append(f'<text x="{left + value / most * width + 8:.1f}" y="{y + offset + 12}" class="muted">'
                         + f"{value:.1f}".replace(".", ",") + "</text>")
    return _svg(800, top + 44 * len(errors) + 4, "Statistik-KI: Fehler der Schätzungen", parts)


def _svg(width: int, height: int, title: str, parts: list) -> str:
    """Rahmen eines Diagramms, hell und dunkel."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'role="img" aria-label="{title}">\n{STYLE}\n<rect class="page" width="{width}" height="{height}" rx="12"/>\n'
            + "\n".join(parts) + "\n</svg>\n")


def main() -> None:
    """
    Vergleicht, speichert und zeichnet.
    """
    parser = argparse.ArgumentParser(description="Agenten vergleichen")
    parser.add_argument("name", nargs="?", help="Lauf des Netzes, z. B. behavior-selfplay-279k-v2")
    parser.add_argument("--deals", type=int, default=10000, help="Kartenverteilungen je Paarung, jede zweimal gespielt")
    parser.add_argument("--workers", type=int, default=6, help="Threads")
    parser.add_argument("--draw", action="store_true", help="nur die Diagramme aus dem letzten Ergebnis neu zeichnen")
    args = parser.parse_args()
    if not args.draw:
        if not args.name:
            parser.error("Lauf des Netzes fehlt")
        net, whole = load(args.name)
        errors = measure_errors(400, 200)
        points = play_all(args.name, net, whole, args.deals, args.workers)
        RESULT.write_text(json.dumps({"net": args.name, "deals": args.deals, "points": points, "errors": errors},
                                     ensure_ascii=False, indent=2), encoding="utf-8")
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    DOCS.joinpath("Statistik-Vergleich.svg").write_text(draw_points(result["net"], result["points"]), encoding="utf-8")
    DOCS.joinpath("Statistik-Schaetzung.svg").write_text(draw_errors(result["errors"]), encoding="utf-8")


if __name__ == "__main__":
    main()
