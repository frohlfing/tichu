"""
Mini-Netz trainieren: Selbstspiel in PHP, Lernen mit NumPy, Messen gegen den heuristik-v1. Aufbau und Ergebnisse stehen in
docs/NNet.md. Netze und Spielsituationen landen in data/training/mini-8k-v1/.

Aufruf: python ai/training/mini/learn.py [--rounds 5] [--play 150] [--measure 60] [--processes 9] [--php php]
        python ai/training/mini/learn.py --only-measure data/training/mini-8k-v1/n5.json
"""

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
"""Ordner dieses Skripts."""

DATA = HERE.parents[2] / "data/training/mini-8k-v1"
"""Ablage der Netze (n1.json, …) und Spielsituationen (d1-0.bin, …)."""

SIZES = [86, 64, 32, 1]
"""Knoten je Schicht."""

EPOCHS, BATCH, RATE = 14, 512, 0.0015
"""Durchgänge, Spielsituationen je Schritt, anfängliche Lernrate."""


def run_php(args, script: str, params) -> list:
    """
    Startet ein PHP-Skript mehrfach gleichzeitig.

    :param args: Aufrufparameter (PHP-Programm, Zahl der Prozesse).
    :param script: Name des Skripts in diesem Ordner.
    :param params: Funktion Prozessnummer -> Parameter.
    :return: Die Ausgaben; Prozesse mit Fehler brechen den Lauf ab.
    """
    processes = [subprocess.Popen([args.php, "-d", "xdebug.mode=off", "-d", "memory_limit=512M", str(HERE / script),
                                   *map(str, params(i))], stdout=subprocess.PIPE, text=True, encoding="utf-8")
                 for i in range(args.processes)]
    outputs = [process.communicate()[0] for process in processes]
    if any(process.returncode for process in processes):
        raise SystemExit("PHP meldet einen Fehler:\n" + "\n".join(outputs)[:2000])
    return outputs


def measure(args, net: Path) -> None:
    """
    Misst ein Netz gegen den heuristik-v1 und gibt das Ergebnis aus.

    :param args: Aufrufparameter.
    :param net: Datei mit dem Netz.
    """
    results = [json.loads(line) for line in run_php(args, "arena.php", lambda i: [args.measure, net])]
    count, total, squares = map(sum, zip(*results))
    mean = total / count
    print(f"{net.stem}: {mean:+.1f} ± {((squares / count - mean ** 2) / count) ** 0.5:.1f} Punkte je Runde gegen die "
          f"heuristik-v1 ({count} Verteilungen)", flush=True)


def train(files: list, target: Path) -> None:
    """
    Trainiert ein Netz von vorn (Adam, quadratischer Fehler) und speichert den besten Stand.

    :param files: Dateien mit Spielsituationen; die letzten 8 % jeder Datei dienen zur Kontrolle.
    :param target: Datei für das Netz.
    """
    parts = [np.fromfile(file, "<f4").reshape(-1, SIZES[0] + 1) for file in files]
    learn = np.concatenate([part[:int(len(part) * 0.92)] for part in parts])
    control = np.concatenate([part[int(len(part) * 0.92):] for part in parts])
    rng = np.random.default_rng(1)
    params = [rng.normal(0, (2 / a) ** 0.5, (b, a)).astype("f4") for a, b in zip(SIZES, SIZES[1:])]
    params[-1] *= 0.1
    params += [np.zeros(b, "f4") for b in SIZES[1:]]
    layers = len(SIZES) - 1
    first, second = [np.zeros_like(p) for p in params], [np.zeros_like(p) for p in params]

    def forward(values):
        """Rechnet alle Schichten aus."""
        result = [values]
        for i in range(layers):
            values = values @ params[i].T + params[layers + i]
            result.append(np.maximum(values, 0) if i < layers - 1 else values)
            values = result[-1]
        return result

    variance = np.mean((control[:, -1] - learn[:, -1].mean()) ** 2)
    best, step = np.inf, 0
    for epoch in range(EPOCHS):
        rate = RATE * 0.5 * (1 + np.cos(np.pi * epoch / EPOCHS)) + 2e-5
        order = rng.permutation(len(learn))
        for start in range(0, len(learn) - BATCH + 1, BATCH):
            batch = learn[order[start:start + BATCH]]
            values = forward(batch[:, :-1])
            error = 2 * (values[-1] - batch[:, -1:]) / BATCH
            step += 1
            gradients = [None] * len(params)
            for i in reversed(range(layers)):
                gradients[i] = error.T @ values[i] + 1e-5 * params[i]
                gradients[layers + i] = error.sum(0)
                if i:
                    error = (error @ params[i]) * (values[i] > 0)
            for i, gradient in enumerate(gradients):
                first[i] = 0.9 * first[i] + 0.1 * gradient
                second[i] = 0.999 * second[i] + 0.001 * gradient ** 2
                params[i] -= (rate * first[i] / (1 - 0.9 ** step)
                              / (np.sqrt(second[i] / (1 - 0.999 ** step)) + 1e-8)).astype("f4")
        loss = np.mean((forward(control[:, :-1])[-1][:, 0] - control[:, -1]) ** 2)
        if loss < best:
            best = loss
            target.write_text(json.dumps([[np.round(params[i], 5).tolist(), np.round(params[layers + i], 5).tolist()]
                                          for i in range(layers)]), encoding="utf-8")
    print(f"{target.stem}: {len(learn)} Spielsituationen, erklärt {100 * (1 - best / variance):.1f} % der Schwankung", flush=True)


def main() -> None:
    """
    Wiederholt Selbstspiel, Lernen und Messen.
    """
    parser = argparse.ArgumentParser(description="Mini-Netz trainieren")
    parser.add_argument("--rounds", type=int, default=5, help="Lernrunden")
    parser.add_argument("--play", type=float, default=150, help="Sekunden Selbstspiel je Lernrunde")
    parser.add_argument("--measure", type=float, default=60, help="Sekunden Messen je Lernrunde")
    parser.add_argument("--processes", type=int, default=9, help="gleichzeitige PHP-Prozesse")
    parser.add_argument("--php", default="php", help="PHP-Programm, z. B. C:/xampp/php/php.exe")
    parser.add_argument("--name", default="n", help="Anfang der Dateinamen der Netze")
    parser.add_argument("--only-measure", type=Path, help="nur dieses Netz messen")
    args = parser.parse_args()
    if args.only_measure:
        return measure(args, args.only_measure)
    DATA.mkdir(parents=True, exist_ok=True)
    for number in range(1, args.rounds + 1):
        previous = [DATA / f"{args.name}{number - 1}.json"] if number > 1 else []
        files = [[DATA / f"d{args.name}{n}-{i}.bin" for i in range(args.processes)] for n in range(1, number + 1)]
        run_php(args, "selfplay.php", lambda i: [args.play, files[-1][i], 0.1 if previous else 0.15, *previous])
        net = DATA / f"{args.name}{number}.json"
        train(sum(files[-3:], []), net)
        measure(args, net)


if __name__ == "__main__":
    main()
