"""
Selbstspiel-Training (Stufe 3 aus docs/KI-Plan.md): spielen, lernen, messen, wieder von vorn.

Alles zu einem Lauf liegt in data/training/<Name>/: config.json (Einstellungen), metrics.jsonl (Messwerte, zeigt
dashboard.py als Diagramme), state.pt (letzter Stand zum Fortsetzen), nets/ (ältere Stände als Gegner).

Aufruf: python ai/training/train.py <Name> [--minutes 60] [--set rate=0.0005 sizes=[512,256,128] ...]
        Derselbe Name setzt den Lauf fort. Anhalten mit Strg+C oder auf der Diagrammseite.
"""

import argparse
import copy
import ctypes
import json
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch

import config
from lib.features import FEATURES, SCALES
from lib.net import ValueNet, engine_weights
from lib.play import HEURISTIC, duel, play_many
from measure import win_games

DEFAULTS = {
    "sizes": [256, 128, 64],    # Knoten der verdeckten Schichten
    "whole": True,              # das Netz entscheidet alles, sonst nur den Zug (Rest: heuristik-agent)
    "start": "",                # Lauf, dessen letzter Stand der Ausgangspunkt ist
    "note": "",                 # wozu der Lauf dient
    "rounds": 8000,             # Runden Selbstspiel je Durchlauf
    "share_old": 0.25,          # Anteil der Runden gegen ältere Stände
    "share_h1": 0.15,           # Anteil der Runden gegen den heuristik-agent (H1)
    "epsilon": 0.05,            # Anteil zufälliger Züge
    "window": 6,                # aus so vielen letzten Durchläufen wird gelernt
    "reuse": 2.0,               # so oft wird jede Lage im Mittel benutzt
    "batch": 2048,              # Lagen je Lernschritt
    "rate": 0.0007,             # Lernrate am Anfang
    "halving": 2000000,         # nach so vielen Runden halbiert sie sich
    "measure_every": 5,         # Durchläufe zwischen zwei Messungen
    "deals": 2000,              # Kartenverteilungen je Messung
    "games": 800,               # ganze Partien je Messung
}
"""Einstellungen eines neuen Laufs."""

SMOOTHING = 0.998
"""Gespielt und gemessen wird mit gemittelten Gewichten; so viel bleibt je Lernschritt vom bisherigen Mittel."""


BINARY, NUMBERS = np.flatnonzero(SCALES == 1), np.flatnonzero(SCALES != 1)
"""Merkmale, die nur 0 oder 1 sein können, und die übrigen."""


def pack(xs: np.ndarray) -> tuple:
    """Legt Merkmale platzsparend ab (rund ein Viertel): 0/1 als Bits, der Rest als Bytes."""
    return np.packbits(xs[:, BINARY], axis=1), xs[:, NUMBERS]


def unpack(packed: tuple, index: np.ndarray) -> torch.Tensor:
    """Holt Lagen aus pack() zurück."""
    xs = np.empty((len(index), FEATURES), np.uint8)
    xs[:, BINARY] = np.unpackbits(packed[0][index], axis=1, count=len(BINARY))
    xs[:, NUMBERS] = packed[1][index]
    return torch.from_numpy(xs)


def lower_priority() -> None:
    """Niedrige Priorität, damit der Rechner nebenher benutzbar bleibt."""
    if os.name == "nt":
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()), 0x4000)  # BELOW_NORMAL_PRIORITY_CLASS
    else:
        os.nice(10)


def show_life(file: Path, finished: threading.Event) -> None:
    """
    Aktualisiert alle zwei Sekunden eine Datei, an der die Diagrammseite den laufenden Lauf erkennt.

    :param file: Die Datei; am Ende wird sie gelöscht.
    :param finished: Beendet das Lebenszeichen.
    """
    while not finished.is_set():
        file.touch()
        finished.wait(2)
    file.unlink(missing_ok=True)


class Training:
    """Ein Trainingslauf."""

    def __init__(self, name: str, changes: dict, workers: int):
        """
        Legt den Lauf an oder lädt ihn.

        :param name: Name des Laufs, zugleich sein Ordner.
        :param changes: Einstellungen, die von DEFAULTS bzw. von den gespeicherten abweichen.
        :param workers: Threads zum Spielen und Lernen.
        """
        self.path = Path(config.DATA_PATH, "training", name)
        (self.path / "nets").mkdir(parents=True, exist_ok=True)
        file = self.path / "config.json"
        # Läufe aus der Zeit vor "whole" wählen nur den Zug
        old = {"whole": False} | json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
        self.config = DEFAULTS | old | changes
        file.write_text(json.dumps(self.config, indent=2, ensure_ascii=False), encoding="utf-8")
        self.workers = workers
        self.pool = ThreadPoolExecutor(workers)
        torch.set_num_threads(workers)

        self.net = ValueNet(self.config["sizes"])
        self.average = copy.deepcopy(self.net).requires_grad_(False)
        self.optimizer = torch.optim.Adam(self.net.parameters(), lr=self.config["rate"])
        self.iteration = self.rounds = self.steps = 0
        self.seconds = 0.0
        self.window = []
        if (self.path / "state.pt").exists():
            state = torch.load(self.path / "state.pt", weights_only=True)
            self.net.load_state_dict(state["net"])
            self.average.load_state_dict(state["average"])
            self.optimizer.load_state_dict(state["optimizer"])
            self.iteration, self.rounds, self.steps, self.seconds = state["progress"]
        elif self.config["start"]:
            state = torch.load(self.path.parent / self.config["start"] / "state.pt", weights_only=True)
            self.net.load_state_dict(state["average"])
            self.average.load_state_dict(state["average"])

    def old_net(self, back: int = 0) -> tuple:
        """
        Ein älterer Stand für die Engine.

        :param back: 0 = zufällig gewählt, sonst der so vielte von hinten.
        """
        files = sorted((self.path / "nets").glob("*.pt"))
        if not files:
            return engine_weights(self.average.state_dict())
        file = files[max(0, len(files) - back)] if back else random.choice(files)
        return engine_weights(torch.load(file, weights_only=True))

    def play(self) -> tuple:
        """
        Selbstspiel mit allen Threads.

        :return: Merkmale und Ergebnisse.
        """
        c, share = self.config, self.config["rounds"] // self.workers
        current = engine_weights(self.average.state_dict())
        jobs = [self.pool.submit(play_many, share, random.getrandbits(31), (current, self.old_net()), c["whole"],
                                 c["share_old"],
                                 c["share_h1"], c["epsilon"]) for _ in range(self.workers)]
        parts = [job.result() for job in jobs]
        self.rounds += share * self.workers
        return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])

    def errors(self, xs: np.ndarray, ys: np.ndarray) -> float:
        """Wie viel Prozent der Schwankung im Rundenergebnis das Netz erklärt."""
        with torch.no_grad():
            guess = torch.cat([self.average(part) for part in torch.from_numpy(xs).split(20000)]).numpy()
        return 100 * (1 - float(np.mean((guess - ys) ** 2) / np.var(ys)))

    def learn(self, size: int) -> None:
        """
        Lernt aus zufälligen Lagen der letzten Durchläufe.

        :param size: Zahl der neu dazugekommenen Lagen.
        """
        c = self.config
        for group in self.optimizer.param_groups:
            group["lr"] = c["rate"] * 0.5 ** (self.rounds / c["halving"])
        batches = [torch.randperm(len(ys)).split(c["batch"]) for _, ys in self.window]
        for _ in range(int(size * c["reuse"] / c["batch"])):
            k = random.randrange(len(self.window))
            index = random.choice(batches[k])
            packed, ys = self.window[k]
            loss = torch.nn.functional.mse_loss(self.net(unpack(packed, index.numpy())), torch.from_numpy(ys)[index])
            self.update(loss)

    def update(self, loss: torch.Tensor) -> None:
        """Ein Lernschritt, danach wandern die gemittelten Gewichte nach."""
        self.optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(self.net.parameters(), 1.0)
        self.optimizer.step()
        self.steps += 1
        keep = min(SMOOTHING, self.steps / (self.steps + 10))
        with torch.no_grad():
            for a, b in zip(self.average.parameters(), self.net.parameters()):
                a.lerp_(b, 1 - keep)

    def measure(self, opponent: int, other: tuple | None = None) -> tuple:
        """
        Misst das Netz.

        :param opponent: HEURISTIC oder 1 für das andere Netz.
        :param other: Das andere Netz.
        :return: Punkte je Runde, Standardfehler und Tichus des Netzes [klein, geschafft, groß, geschafft].
        """
        current = engine_weights(self.average.state_dict())
        share = self.config["deals"] // self.workers
        jobs = [self.pool.submit(duel, share, random.getrandbits(31), (current, other or current), 0, opponent,
                                 np.array([self.config["whole"]] * 2))
                for _ in range(self.workers)]
        points = np.concatenate([job.result()[0] for job in jobs])
        tichus = sum(job.result()[1] for job in jobs)[0].tolist()
        return [round(float(points.mean()), 2), round(float(points.std() / len(points) ** 0.5), 2)], tichus

    def win_share(self) -> list:
        """
        Spielt ganze Partien bis 1000 Punkte gegen den heuristik-agent.

        :return: Gewonnene Partien und Standardfehler in Prozent.
        """
        net, share = engine_weights(self.average.state_dict()), self.config["games"] // self.workers
        jobs = [self.pool.submit(win_games, share, random.getrandbits(31), (net, net), 0, HEURISTIC,
                                 np.array([self.config["whole"]] * 2)) for _ in range(self.workers)]
        games = share * self.workers
        won = sum(job.result() for job in jobs) / games
        return [round(100 * won, 2), round(100 * (won * (1 - won) / games) ** 0.5, 2)]

    def save(self, keep: bool) -> None:
        """
        Speichert den Stand; erst daneben, damit ein Abbruch nichts zerstört.

        :param keep: Zusätzlich als älteren Stand aufheben.
        """
        temporary = self.path / "state.tmp"
        torch.save({"net": self.net.state_dict(), "average": self.average.state_dict(),
                    "optimizer": self.optimizer.state_dict(),
                    "progress": [self.iteration, self.rounds, self.steps, self.seconds]}, temporary)
        for attempt in range(20):
            try:
                temporary.replace(self.path / "state.pt")
                break
            except PermissionError:  # Unter Windows sperrt z. B. der Virenscanner die Datei kurz.
                if attempt == 19:
                    raise
                time.sleep(0.5)
        if keep:
            torch.save(self.average.state_dict(), self.path / "nets" / f"{self.iteration:06}.pt")

    def step(self) -> dict:
        """
        Ein Durchlauf: spielen, lernen, ab und zu messen.

        :return: Messwerte für metrics.jsonl.
        """
        start = time.time()
        self.iteration += 1
        xs, ys = self.play()
        played = time.time()
        unseen = self.errors(xs, ys)  # Vor dem Lernen, die Runden sind dem Netz also neu.
        self.window = [*self.window, (pack(xs), ys)][-self.config["window"]:]
        self.learn(len(ys))
        entry = {"iteration": self.iteration, "rounds": self.rounds, "unseen": round(unseen, 2),
                 "learned": round(self.errors(xs[:50000], ys[:50000]), 2)}
        measure = self.iteration % self.config["measure_every"] == 0
        if measure:
            entry["h1"], entry["tichus"] = self.measure(HEURISTIC)
            entry["deals"] = self.config["deals"] // self.workers * self.workers
            entry["previous"], _ = self.measure(1, self.old_net(back=2))
            entry["won"] = self.win_share()
        self.seconds += time.time() - start
        self.save(measure)
        return entry | {"seconds": round(self.seconds, 1),
                        "speed": round(self.config["rounds"] / (played - start)), "time": round(time.time())}


def run(name: str, minutes: float, create, step) -> None:
    """
    Führt einen Lauf aus: bis zum Zeitlimit, bis Strg+C, bis die Datei "stop" in seinem Ordner auftaucht oder bis step()
    nichts mehr liefert. Jeder Durchlauf landet in metrics.jsonl.

    :param name: Name des Laufs.
    :param minutes: Zeitlimit.
    :param create: Legt den Lauf an und gibt das Training zurück.
    :param step: Bekommt das Training, macht einen Durchlauf und gibt die Messwerte zurück, None = fertig.
    """
    path = Path(config.DATA_PATH, "training", name)
    running, stop = path / "running", path / "stop"
    if running.exists() and time.time() - running.stat().st_mtime < 10:
        raise SystemExit("Dieser Lauf rechnet schon.")
    path.mkdir(parents=True, exist_ok=True)
    finished = threading.Event()
    life = threading.Thread(target=show_life, args=(running, finished), daemon=True)
    life.start()
    end = time.time() + minutes * 60
    try:
        lower_priority()
        training = create()
        stop.unlink(missing_ok=True)
        while time.time() < end and not stop.exists() and (entry := step(training)):
            with open(path / "metrics.jsonl", "a", encoding="utf-8") as file:
                file.write(json.dumps(entry) + "\n")
            print(entry, flush=True)
    except KeyboardInterrupt:
        print("Angehalten; der letzte vollständige Durchlauf ist gespeichert.")
    finally:
        stop.unlink(missing_ok=True)
        finished.set()
        life.join()


def main() -> None:
    """
    Trainiert durch Selbstspiel.
    """
    parser = argparse.ArgumentParser(description="Selbstspiel-Training")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--set", nargs="*", default=[], metavar="NAME=WERT", help="Einstellungen ändern, siehe DEFAULTS")
    parser.add_argument("--minutes", type=float, default=1e9, help="Zeitlimit für diesen Aufruf")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    args = parser.parse_args()
    changes = {}
    for name, value in (item.split("=", 1) for item in args.set):
        if name not in DEFAULTS:
            parser.error(f"Unbekannte Einstellung: {name}")
        changes[name] = value if isinstance(DEFAULTS[name], str) else json.loads(value)
    run(args.name, args.minutes, lambda: Training(args.name, changes, args.workers), Training.step)


if __name__ == "__main__":
    main()
