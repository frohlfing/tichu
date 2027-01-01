"""
Selbstspiel-Training (siehe docs/NNet.md): spielen, lernen, messen, wieder von vorn.

Alles zu einem Lauf liegt in data/training/<Name>/: config.json (Einstellungen), metrics.jsonl (Messwerte, zeigt
public/dev/report/training.php als Diagramme), state.pt (letzter Stand zum Fortsetzen), nets/ (ältere Stände als Gegner).

Aufruf: python ai/training/train.py <Name> [--minutes 60] [--rounds 400000] [--set rate=0.0005 sizes=[512,256,128] ...]
        Derselbe Name setzt den Lauf fort. Anhalten mit Strg+C.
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

import numba
import numpy as np
import torch

import config
from lib.deviations import find_deviations
from lib.features import FEATURES, INPUTS, OPEN, OPEN_CARDS, SCALES
from lib.human import SHARE, HumanGames, first_rows, imitation, mixed_batches, pick, table, unity
from lib.net import ValueNet, engine_weights, own_nets, widen
from lib.play import full_agent, play_many
from measure import REFERENCE, as_second, load, play_match
from win_chances import load as load_chances

DEFAULTS = {
    "sizes": [256, 128, 64],    # Knoten der verdeckten Schichten
    "whole": True,              # das Netz entscheidet alles, sonst nur den Zug (Rest: heuristik-v1)
    "bombs": "rule",            # wer über Bomben außer der Reihe entscheidet: "rule" = heuristik-v1, "net" = Netz
    "goal": "win",              # Lernziel: "win" = gewonnene Partien, "points" = Punkte je Runde
    "inputs": INPUTS,           # so viele Merkmale kennt das Netz (lib/features.py)
    "notes": True,              # ob es dabei den Notizzettel kennt
    "gru": 0,                   # Größe des Gedächtnisses, das alle Züge der Runde liest, 0 = keins
    "open": False,              # sieht auch die Karten der anderen: ein Lehrer (mit player) oder ein Schummler, der selbst spielt
    "player": "",               # Lauf, dessen Netz spielt und sich nicht ändert; dieses hier lernt nur, die Spielsituationen zu benoten
    "teacher": "",              # Lauf eines Lehrers (open): Seine Noten ersetzen im Lernziel die eigenen Bewertungen, siehe trace
    "advice": 0.0,              # Gewicht der Noten des Lehrers für alle Züge einer Entscheidung; das Lernziel (trace) bleibt dann ohne Lehrer
    "teach": False,             # Der Lehrer lernt aus denselben Runden mit, immer auf das Ergebnis; sonst bleibt er, wie er ist
    "others": [],               # Wer auf allen anderen Plätzen spielt, auch als Partner, statt share_old, share_h1 und share_human: [ab so vielen Runden, Lauf,
                                # dessen Stand nach so vielen Runden oder null = letzter], aufsteigend. Gemessen wird dann auch auf nur einem Platz
    "start": "",                # Lauf, dessen letzter Stand der Ausgangspunkt ist
    "note": "",                 # wozu der Lauf dient
    "rounds": 8000,             # Runden Selbstspiel je Durchlauf
    "share_old": 0.25,          # Anteil der Runden gegen ältere Stände
    "share_h1": 0.15,           # Anteil der Runden gegen den heuristik-v1
    "share_human": 0.0,         # Anteil der Runden mit dem Menschenkenner (judge) als Gegner, zur Hälfte auch als Partner
    "epsilon": 0.05,            # Anteil zufälliger Züge
    "trace": 1.0,               # Lernziel: 1 = nur das Ergebnis; kleiner = auch die eigenen späteren Bewertungen (TD-Lernen)
    "humans": 0.0,              # Gewicht des Nachahmens guter Spieler der Brettspielwelt, 0 = nur Selbstspiel
    "judge": "",                # Lauf, der schätzt, wie einig sich die Menschen sind; danach zählt jede Entscheidung
    "cases": [],                # Kriterien (lib/criteria.py), aus denen die Hälfte ihrer Entscheidungen kommt;
                                # mehrfach genannte werden entsprechend öfter geübt
    "corrections": 0.0,         # Gewicht der Abweichungen im Selbstspiel, wo judge die Menschen für einig hält
    "window": 6,                # aus so vielen letzten Durchläufen wird gelernt
    "reuse": 2.0,               # so oft wird jede Spielsituation im Mittel benutzt
    "batch": 2048,              # Spielsituationen je Lernschritt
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

HUMAN_BATCH = 256
"""Entscheidungen von Menschen je Lernschritt."""

HUMAN_PARTS = 24
"""So viele Teile zu SHARE Runden der Menschen spielt jeder Durchlauf nach."""

SAME_ROUND = 8
"""So viele Spielsituationen desselben Spielers aus derselben Runde lernt ein Netz mit Gedächtnis zusammen, dann muss es den Verlauf nur einmal lesen."""

CORRECTION_ROUNDS, CORRECTION_BATCH = 4000, 128
"""Runden je Durchlauf, in denen Abweichungen gesucht werden; Abweichungen je Lernschritt."""


ADVICE_ROUNDS, ADVICE_SHARE, ADVICE_BATCH = 2000, 0.08, 256
"""Runden je Durchlauf, aus denen Entscheidungen für den Lehrer kommen; Anteil, den er benotet; Entscheidungen je Lernschritt."""


def advise(values: torch.Tensor, notes: torch.Tensor, grid: torch.Tensor) -> torch.Tensor:
    """
    Fehler gegenüber dem Lehrer: Wie viel besser oder schlechter jeder Zug ist als der Durchschnitt der Züge dieser Entscheidung.

    :param values: Tabelle aus table() mit dem lernenden Netz, notes ebenso mit dem Lehrer.
    """
    grid = grid.to(values.device)
    gap = torch.where(grid, values - notes, 0.0)
    gap = torch.where(grid, gap - gap.sum(1, keepdim=True) / grid.sum(1, keepdim=True), 0.0)
    return (gap ** 2).sum() / grid.sum()


def pack(xs: np.ndarray, moves: bool, cards: bool) -> tuple:
    """
    Legt Merkmale platzsparend ab: 0/1 als Bits, der Rest als Bytes.

    :param moves: Ob auch alle Züge der Runde gebraucht werden, nur bei Netzen mit Gedächtnis.
    :param cards: Ob auch die Karten der anderen gebraucht werden, nur bei Lehrern.
    """
    return np.packbits(xs[:, BINARY], axis=1), xs[:, NUMBERS], xs[:, INPUTS:OPEN].copy() if moves else None, np.packbits(xs[:, OPEN:], axis=1) if cards else None


def unpack(packed: tuple, index: np.ndarray) -> torch.Tensor:
    """Holt Spielsituationen aus pack() zurück."""
    xs = np.empty((len(index), FEATURES), np.uint8)
    xs[:, BINARY] = np.unpackbits(packed[0][index], axis=1, count=len(BINARY))
    xs[:, NUMBERS] = packed[1][index]
    if packed[2] is not None:
        xs[:, INPUTS:OPEN] = packed[2][index]
    if packed[3] is not None:
        xs[:, OPEN:] = np.unpackbits(packed[3][index], axis=1, count=OPEN_CARDS)
    return torch.from_numpy(xs)


@numba.njit(cache=True)
def blend(ys, values, groups, trace):
    """
    Lernziele mit den Noten eines Lehrers: je Spielsituation seine Note für sie und die folgenden desselben Spielers, zuletzt das Ergebnis.

    :param values: Noten des Lehrers.
    :param groups: Nummer der Runde und des Spielers je Spielsituation (play_many()).
    :param trace: So viel zählt jeweils alles, was danach kommt.
    """
    goals, later = np.empty_like(ys), np.full(groups.max() + 1, np.nan)
    for i in range(len(ys) - 1, -1, -1):
        goals[i] = trace * (ys[i] if np.isnan(later[groups[i]]) else later[groups[i]]) + (1 - trace) * values[i]
        later[groups[i]] = goals[i]
    return goals


def follow(average: ValueNet, net: ValueNet, keep: float) -> None:
    """Lässt gemittelte Gewichte nachwandern; keep bleibt vom bisherigen Mittel."""
    with torch.no_grad():
        for a, b in zip(average.parameters(), net.parameters()):
            a.lerp_(b, 1 - keep)


def on_cpu(optimizer: torch.optim.Optimizer) -> dict:
    """Stand eines Optimierers auf dem Prozessor."""
    state = optimizer.state_dict()
    return state | {"state": {i: {key: value.cpu() for key, value in values.items()} for i, values in state["state"].items()}}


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
        # Einstellungen, die es bei älteren Läufen noch nicht gab
        old = {"whole": False, "bombs": "net", "goal": "points", "inputs": 400} if file.exists() else {}
        old |= json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
        self.config = DEFAULTS | old | changes
        file.write_text(json.dumps(self.config, indent=2, ensure_ascii=False), encoding="utf-8")
        self.row, self.reference = full_agent(0, self.config["whole"], self.config["bombs"]), None
        self.workers = workers
        self.pool = ThreadPoolExecutor(workers)
        torch.set_num_threads(workers)
        numba.set_num_threads(workers)

        # Gelernt wird auf der Grafikkarte, wenn PyTorch eine findet; gespielt wird immer auf dem Prozessor
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.net = ValueNet(self.config["sizes"], self.config["inputs"], self.config["notes"], self.config["gru"], self.config["open"]).to(self.device)
        self.average = copy.deepcopy(self.net).requires_grad_(False)
        self.optimizer = torch.optim.Adam(self.net.parameters(), lr=self.config["rate"])
        self.iteration = self.rounds = self.steps = 0
        self.seconds = 0.0
        self.teacher = self.fixed_net(self.config["teacher"])[0] if self.config["teacher"] else None
        self.learning_teacher = self.teacher_optimizer = None
        if self.config["teach"]:
            # Wie beim Netz selbst: Eins lernt, benotet wird mit den gemittelten Gewichten
            self.learning_teacher = copy.deepcopy(self.teacher).requires_grad_(True)
            self.teacher_optimizer = torch.optim.Adam(self.learning_teacher.parameters(), lr=self.config["rate"])
        self.window, self.corrections, self.advice = [], [], []
        if (self.path / "state.pt").exists():
            state = torch.load(self.path / "state.pt", weights_only=True)
            self.net.load_state_dict(state["net"])
            self.average.load_state_dict(state["average"])
            self.optimizer.load_state_dict(state["optimizer"])
            self.iteration, self.rounds, self.steps, self.seconds = state["progress"]
            if self.learning_teacher:
                self.learning_teacher.load_state_dict(state["teacher"]["net"])
                self.teacher.load_state_dict(state["teacher"]["average"])
                self.teacher_optimizer.load_state_dict(state["teacher"]["optimizer"])
        elif self.config["start"]:
            state = torch.load(self.path.parent / self.config["start"] / "state.pt", weights_only=True)
            self.net.load_state_dict(self.net.state_dict() | widen(state["average"], self.config["inputs"] + self.config["gru"] + OPEN_CARDS * self.config["open"]))
            self.average.load_state_dict(self.net.state_dict())
        self.humans = HumanGames(self.pool) if self.config["humans"] else None
        self.judge, self.human = None, full_agent(2)
        if self.config["judge"]:
            self.judge, settings = self.fixed_net(self.config["judge"])
            self.human = full_agent(2, settings["whole"], settings["bombs"])
        self.player = self.fixed_net(self.config["player"])[0] if self.config["player"] else None
        self.others = [load(name, rounds) for _, name, rounds in self.config["others"]]
        # Ohne Tabelle lernt play_many() auf Punkte
        self.chances = load_chances() if self.config["goal"] == "win" else (np.empty((0, 0)), np.empty((0, 0)))

    def fixed_net(self, name: str) -> tuple:
        """
        Lädt das Netz eines anderen Laufs, das sich nicht mehr ändert.

        :return: Netz und Einstellungen des Laufs.
        """
        folder = self.path.parent / name
        settings = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        net = ValueNet(settings["sizes"], settings["inputs"], settings.get("notes", True), settings.get("gru", 0), settings.get("open", False)).to(self.device).requires_grad_(False)
        net.load_state_dict(torch.load(folder / "state.pt", weights_only=True)["average"])
        return net, settings

    def old_net(self) -> tuple:
        """Ein zufällig gewählter älterer Stand für die Engine."""
        files = sorted((self.path / "nets").glob("*.pt"))
        if not files:
            return engine_weights(self.average.state_dict(), self.config["open"])
        return engine_weights(torch.load(random.choice(files), weights_only=True), self.config["open"])

    def rival(self) -> int:
        """Wer aus others gerade auf den anderen Plätzen spielt."""
        return max(i for i, (start, _, _) in enumerate(self.config["others"]) if start <= self.rounds)

    def play(self) -> tuple:
        """
        Selbstspiel mit allen Threads.

        :return: Merkmale, Ergebnisse, Lernziele und welche Spielsituationen zum selben Spieler in derselben Runde gehören.
        """
        c, share = self.config, self.config["rounds"] // self.workers
        current = engine_weights((self.player or self.average).state_dict(), self.config["open"] and not self.player)
        human = engine_weights(self.judge.state_dict()) if self.judge else current
        old, row = self.others[self.rival()] if self.others else (None, None)
        old = old or (current if self.player else self.old_net())
        jobs = [self.pool.submit(play_many, share, random.getrandbits(31), own_nets(current, old, human), self.row, self.human if row is None else as_second(row),
                                 c["share_old"], c["share_h1"], c["share_human"], c["epsilon"], *self.chances, c["trace"], bool(self.others)) for _ in range(self.workers)]
        parts = [job.result() for job in jobs]
        self.rounds += share * self.workers
        groups = np.concatenate([part[3] + 4 * share * i for i, part in enumerate(parts)])
        return *(np.concatenate([part[i] for part in parts]) for i in range(3)), groups

    def search(self) -> float:
        """
        Sucht Entscheidungen, bei denen das Netz anders wählt als vermutlich fast alle Menschen, und merkt sie sich.

        :return: Anteil an allen Entscheidungen, bei denen Menschen sich einig wären, in Prozent.
        """
        nets = [engine_weights(self.average.state_dict(), self.config["open"]), engine_weights(self.judge.state_dict())]
        nets.append(self.others[self.rival()][0] if self.others else nets[0])
        parts = [job.result() for job in [self.pool.submit(find_deviations, CORRECTION_ROUNDS // self.workers, random.getrandbits(31), *own_nets(*nets), bool(self.others))
                                          for _ in range(self.workers)]]
        data = tuple(np.concatenate([part[i] for part in parts]) for i in range(3))
        self.corrections = [*self.corrections, (data, first_rows(data[1]))][-self.config["window"]:]
        return 100 * len(data[1]) / sum(part[3] for part in parts)

    def ask_teacher(self) -> float:
        """
        Spielt Runden und merkt sich Entscheidungen mit allen Möglichkeiten, die der Lehrer beim Lernen benotet.

        :return: Anteil der neuen Entscheidungen, bei denen das Netz anders wählt als der Lehrer, in Prozent.
        """
        net = engine_weights(self.average.state_dict(), self.config["open"])
        parts = [job.result() for job in [self.pool.submit(find_deviations, ADVICE_ROUNDS // self.workers, random.getrandbits(31), *own_nets(net, net, net), False, ADVICE_SHARE)
                                          for _ in range(self.workers)]]
        data = tuple(np.concatenate([part[i] for part in parts]) for i in range(3))
        starts = first_rows(data[1])
        self.advice = [*self.advice, (data, starts)][-self.config["window"]:]
        with torch.no_grad():
            xs, grid, _ = pick(data, starts, np.arange(min(2000, len(starts))))
            return 100 * float((table(self.teacher, xs, grid).argmax(1) != 0).float().mean())

    def values(self, xs: np.ndarray, net: ValueNet) -> np.ndarray:
        """Bewertungen eines Netzes."""
        with torch.no_grad():
            return torch.cat([net(part) for part in torch.from_numpy(xs).split(2000)]).cpu().numpy()

    def errors(self, xs: np.ndarray, ys: np.ndarray, net: ValueNet | None = None) -> float:
        """Wie viel Prozent der Schwankung im Ergebnis das Netz erklärt, ohne Angabe das lernende."""
        guess = self.values(xs, net or self.average)
        return 100 * (1 - float(np.mean((guess - ys) ** 2) / np.var(ys)))

    def shuffle(self, groups: np.ndarray) -> torch.Tensor:
        """
        Zufällige Reihenfolge der Spielsituationen eines Durchlaufs. Bei einem Netz mit Gedächtnis bleiben immer bis zu SAME_ROUND
        desselben Spielers aus derselben Runde beisammen, die späteste zuerst (siehe remember() in lib/net.py).
        """
        if not self.config["gru"]:
            return torch.randperm(len(groups))
        mixed = np.random.permutation(len(groups))
        mixed = mixed[np.argsort(groups[mixed], kind="stable")]     # je Spieler und Runde beisammen, darin zufällig
        first = np.flatnonzero(np.diff(groups[mixed], prepend=-1))
        place = np.arange(len(mixed)) - np.repeat(first, np.diff(first, append=len(mixed)))
        part = np.cumsum((place % SAME_ROUND == 0)) - 1
        return torch.from_numpy(mixed[np.lexsort((-mixed, np.random.permutation(part[-1] + 1)[part]))])

    def learn(self, size: int) -> None:
        """
        Lernt aus zufälligen Spielsituationen der letzten Durchläufe.

        :param size: Zahl der neu dazugekommenen Spielsituationen.
        """
        c = self.config
        for group in self.optimizer.param_groups + (self.teacher_optimizer.param_groups if self.teacher_optimizer else []):
            group["lr"] = c["rate"] * 0.5 ** (self.rounds / c["halving"])
        if self.humans:
            starts = [random.randrange(self.humans.total - SHARE) for _ in range(HUMAN_PARTS)]
            data = self.humans.load(starts, sum(1 << k for k in set(c["cases"])), 0.2)
            lessons = mixed_batches(data, HUMAN_BATCH, c["cases"])
        batches = [self.shuffle(groups).split(c["batch"]) for _, _, groups, _ in self.window]
        for _ in range(int(size * c["reuse"] / c["batch"])):
            k = random.randrange(len(self.window))
            index = random.choice(batches[k])
            packed, goals, _, ys = self.window[k]
            xs = unpack(packed, index.numpy())
            if self.learning_teacher:
                self.teach(xs, torch.from_numpy(ys)[index])
            loss = torch.nn.functional.mse_loss(self.net(xs), torch.from_numpy(goals)[index].to(self.device))
            if self.humans:
                xs, grid, _ = next(lessons)
                weights = unity(table(self.judge, xs, grid)) if self.judge else None
                loss = loss + c["humans"] * imitation(table(self.net, xs, grid), weights)
            if self.corrections:
                data, starts = random.choice(self.corrections)
                xs, grid, weights = pick(data, starts, np.random.randint(0, len(starts), CORRECTION_BATCH))
                loss = loss + c["corrections"] * imitation(table(self.net, xs, grid), weights)
            if self.advice:
                data, starts = random.choice(self.advice)
                xs, grid, _ = pick(data, starts, np.random.randint(0, len(starts), ADVICE_BATCH))
                with torch.no_grad():
                    notes = table(self.teacher, xs, grid)
                loss = loss + c["advice"] * advise(table(self.net, xs, grid), notes, grid)
            self.update(loss)

    def update(self, loss: torch.Tensor) -> None:
        """Ein Lernschritt, danach wandern die gemittelten Gewichte nach."""
        self.optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(self.net.parameters(), 1.0)
        self.optimizer.step()
        self.steps += 1
        keep = min(SMOOTHING, self.steps / (self.steps + 10))
        follow(self.average, self.net, keep)

    def teach(self, xs: torch.Tensor, ys: torch.Tensor) -> None:
        """Ein Lernschritt des Lehrers, auf das Ergebnis der Runde."""
        self.teacher_optimizer.zero_grad()
        torch.nn.functional.mse_loss(self.learning_teacher(xs), ys.to(self.device)).backward()
        torch.nn.utils.clip_grad_norm_(self.learning_teacher.parameters(), 1.0)
        self.teacher_optimizer.step()
        follow(self.teacher, self.learning_teacher, SMOOTHING)

    def measure(self) -> dict:
        """
        Misst das Netz gegen die Referenz.

        :return: Ergebnis von play_match().
        """
        current = engine_weights(self.average.state_dict(), self.config["open"])
        if not self.reference:
            net, row = load(REFERENCE)
            self.reference = net, as_second(row)
        net, row = self.reference
        return play_match(self.pool, self.workers, (current, net), self.row, row, self.config["deals"], self.config["games"], row if self.others else None)

    def save(self, keep: bool) -> None:
        """
        Speichert den Stand; erst daneben, damit ein Abbruch nichts zerstört.

        :param keep: Zusätzlich als älteren Stand aufheben.
        """
        temporary = self.path / "state.tmp"
        # Auf dem Prozessor abgelegt, damit auch ein Rechner ohne Grafikkarte weitermachen kann
        average = {key: value.cpu() for key, value in self.average.state_dict().items()}
        state = {"net": {key: value.cpu() for key, value in self.net.state_dict().items()}, "average": average, "optimizer": on_cpu(self.optimizer),
                 "progress": [self.iteration, self.rounds, self.steps, self.seconds]}
        if self.learning_teacher:
            state["teacher"] = {"net": {key: value.cpu() for key, value in self.learning_teacher.state_dict().items()},
                                "average": {key: value.cpu() for key, value in self.teacher.state_dict().items()}, "optimizer": on_cpu(self.teacher_optimizer)}
        torch.save(state, temporary)
        for attempt in range(20):
            try:
                temporary.replace(self.path / "state.pt")
                break
            except PermissionError:  # Unter Windows sperrt z. B. der Virenscanner die Datei kurz.
                if attempt == 19:
                    raise
                time.sleep(0.5)
        if keep:
            torch.save(average, self.path / "nets" / f"{self.iteration:06}.pt")

    def step(self) -> dict:
        """
        Ein Durchlauf: spielen, lernen, ab und zu messen.

        :return: Messwerte für metrics.jsonl.
        """
        start = time.time()
        self.iteration += 1
        rival = self.config["others"][self.rival()] if self.others else None
        xs, ys, goals, groups = self.play()
        played = time.time()
        if self.teacher and not self.config["advice"]:
            goals = blend(ys, self.values(xs, self.teacher), groups, self.config["trace"])
        unseen = self.errors(xs, ys)  # Vor dem Lernen, die Runden sind dem Netz also neu.
        self.window = [*self.window, (pack(xs, self.config["gru"] > 0, self.config["open"] or self.config["teach"]), goals, groups, ys)][-self.config["window"]:]
        deviations = self.search() if self.config["corrections"] else None
        advice = self.ask_teacher() if self.config["advice"] else None
        self.learn(len(ys))
        entry = {"iteration": self.iteration, "rounds": self.rounds, "unseen": round(unseen, 2),
                 "learned": round(self.errors(xs[:50000], ys[:50000]), 2)}
        if self.others:
            # Jede Runde zählt einmal, nicht jede Spielsituation
            result = float(ys[np.unique(groups, return_index=True)[1]].mean())
            entry |= {"others": rival, "result": round(result, 3)}
        if self.player:
            entry["player"] = round(self.errors(xs, ys, self.player), 2)
        if self.teacher:
            entry["teacher"] = round(self.errors(xs, ys, self.teacher), 2)
        if advice is not None:
            entry["advice"] = round(advice, 1)
        if deviations is not None:
            entry["deviate"] = round(deviations, 2)
        measure = self.iteration % self.config["measure_every"] == 0
        if measure and not self.player:
            entry["match"] = self.measure()
        self.seconds += time.time() - start
        self.save(measure)
        return entry | {"seconds": round(self.seconds, 1),
                        "speed": round(self.config["rounds"] / (played - start)), "time": round(time.time())}


def run(name: str, minutes: float, create, step) -> None:
    """
    Führt einen Lauf aus: bis zum Zeitlimit, bis Strg+C oder bis step() nichts mehr liefert. Jeder Durchlauf landet in metrics.jsonl.

    :param name: Name des Laufs.
    :param minutes: Zeitlimit.
    :param create: Legt den Lauf an und gibt das Training zurück.
    :param step: Bekommt das Training, macht einen Durchlauf und gibt die Messwerte zurück, None = fertig.
    """
    path = Path(config.DATA_PATH, "training", name)
    if name == REFERENCE:
        raise SystemExit("Die Referenz bleibt, wie sie ist. Ein neuer Lauf kann mit ihr beginnen: --set start=" + name)
    running = path / "running"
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
        while time.time() < end and (entry := step(training)):
            with open(path / "metrics.jsonl", "a", encoding="utf-8") as file:
                file.write(json.dumps(entry) + "\n")
            print(entry, flush=True)
    except KeyboardInterrupt:
        print("Angehalten; der letzte vollständige Durchlauf ist gespeichert.")
    finally:
        finished.set()
        life.join()


def read_changes(parser: argparse.ArgumentParser, items: list) -> dict:
    """Liest Einstellungen der Form NAME=WERT."""
    changes = {}
    for name, value in (item.split("=", 1) for item in items):
        if name not in DEFAULTS:
            parser.error(f"Unbekannte Einstellung: {name}")
        changes[name] = value if isinstance(DEFAULTS[name], str) else json.loads(value)
    return changes


def main() -> None:
    """
    Trainiert durch Selbstspiel.
    """
    parser = argparse.ArgumentParser(description="Selbstspiel-Training")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--set", nargs="*", default=[], metavar="NAME=WERT", help="Einstellungen ändern, siehe DEFAULTS")
    parser.add_argument("--minutes", type=float, default=1e9, help="Zeitlimit für diesen Aufruf")
    parser.add_argument("--rounds", type=int, default=10 ** 12, help="aufhören, sobald der Lauf so viele Runden gespielt hat")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="Threads")
    args = parser.parse_args()
    changes = read_changes(parser, args.set)
    run(args.name, args.minutes, lambda: Training(args.name, changes, args.workers),
        lambda training: training.step() if training.rounds < args.rounds else None)


if __name__ == "__main__":
    main()
