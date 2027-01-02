"""
Baut das Paket für die Nodes nach data/cluster/. Der Ordner kommt danach auf den Webspace, von dort verteilt ihn public/dev/cluster/api.php.

program.zip  Python samt numpy, numba und torch dieses Rechners; damit muss auf den Nodes nichts installiert sein (Windows, 64 Bit)
             Unter Ubuntu richtet start.sh Python selbst ein.
data.zip     Partien der Brettspielwelt (ohne Spielernamen) und die Tabelle der Gewinnchancen
run.zip      Trainingsskripte, Ausgangsnetze, Menschenkenner und Referenz
node.py      Programm der Nodes. Gibt es hier ein neueres, erneuert es sich nach dem laufenden Job selbst.

Die Jobs stehen in data/cluster/jobs.json, wer frei ist, nimmt den ersten offenen:
    [{"name": "nnet-426k-v1a", "rounds": 1500000, "set": {"start": "nnet-316k-v3-avg", "rate": 0.0003}}, ...]
set enthält die Einstellungen von train.py. script und args rufen ein anderes Skript auf, etwa cluster_test.py. Neue Jobs hinten anhängen, das Skript aufrufen und run.zip und package.json hochladen.

Aufruf: python ai/training/pack.py <Adresse von api.php> [--program] [--data]
        --program und --data bauen diese Teile neu, sonst nur, wenn sie fehlen.
"""

import argparse
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import torch

import config
from node import digest
from measure import REFERENCE
from train import DEFAULTS

SOURCE = Path(__file__).parent
"""Die Trainingsskripte."""

TRAINING, TARGET = Path(config.DATA_PATH, "training"), Path(config.DATA_PATH, "cluster")
"""Läufe; Ordner mit dem Paket."""

SKIP = {"__pycache__", "test", "tests", "Doc", "tcl", "include", "libs", "Scripts", "site-packages", "idlelib", "tkinter", "ensurepip", "pip"}
"""Ordner, die zum Rechnen niemand braucht."""


def add_folder(target: zipfile.ZipFile, folder: Path, name: str, skip: set) -> None:
    """Packt einen Ordner ein; name ist sein Pfad im Paket."""
    for path in sorted(folder.iterdir()):
        if path.is_dir():
            if path.name not in skip:
                add_folder(target, path, f"{name}/{path.name}", skip)
        elif path.suffix not in (".lib", ".pdb", ".pyc"):
            target.write(path, f"{name}/{path.name}")


def pack_program(target: zipfile.ZipFile) -> None:
    """Python mit allen Paketen und der Laufzeit von Visual C++, die torch braucht."""
    add_folder(target, Path(sys.base_prefix), "python", SKIP)
    packages = Path(sys.prefix, "Lib", "site-packages")
    # Die Pakete behalten ihre Unterordner, torch und numpy laden auch solche mit "test" im Namen
    add_folder(target, packages, "python/Lib/site-packages", {"__pycache__", "include", "pip"})
    for path in Path("C:/Windows/System32").glob("msvcp140*.dll"):
        if not path.stem.endswith(("d", "clr0400")) or path.stem == "msvcp140_atomic_wait":
            target.write(path, f"python/{path.name}")
    target.write(SOURCE / "node.py", "node.py")


def pack_data(target: zipfile.ZipFile) -> None:
    """Dateien, die jeder Lauf braucht."""
    for name in ("bsw-sample-v3.npz", "win_chances.npz"):
        target.write(TRAINING / name, f"data/training/{name}", zipfile.ZIP_STORED)


def pack_run(target: zipfile.ZipFile, nets: set, others: set) -> None:
    """
    Skripte und Netze; von den Netzen nur, was zum Rechnen nötig ist.

    :param others: Mitspieler aus der Einstellung others: Lauf und Runden, None = letzter Stand.
    """
    for folder in ("", "lib/", "agents/"):
        for path in sorted((SOURCE / folder).glob("*.py")):
            target.write(path, f"ai/training/{folder}{path.name}")
    for name in sorted(nets):
        state = torch.load(TRAINING / name / "state.pt", weights_only=True)
        data = io.BytesIO()
        torch.save({"average": state["average"], "progress": state["progress"]}, data)
        target.writestr(f"data/training/{name}/state.pt", data.getvalue())
        target.write(TRAINING / name / "config.json", f"data/training/{name}/config.json")


    for name in sorted({name for name, rounds in others if rounds is not None}):
        folder, entries = TRAINING / name, []
        for line in (folder / "metrics.jsonl").read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            if (name, entry["rounds"]) in others:
                entries.append({"iteration": entry["iteration"], "rounds": entry["rounds"]})
                target.write(folder / "nets" / f"{entry['iteration']:06}.pt", f"data/training/{name}/nets/{entry['iteration']:06}.pt")
        target.writestr(f"data/training/{name}/metrics.jsonl", "".join(json.dumps(entry) + "\n" for entry in entries))
        if name not in nets:
            target.write(folder / "config.json", f"data/training/{name}/config.json")


def read_jobs(parser: argparse.ArgumentParser) -> list:
    """Liest die Jobs und prüft sie, damit sie nicht erst auf den Nodes scheitern."""
    jobs = json.loads((TARGET / "jobs.json").read_text(encoding="utf-8"))
    if len({job["name"] for job in jobs}) < len(jobs):
        parser.error("Ein Name kommt doppelt vor")
    for job in jobs:
        if not re.fullmatch(r"[a-z0-9-]+", job["name"]):
            parser.error(f"Ungültiger Name: {job['name']}")
        if not (SOURCE / job.get("script", "train.py")).exists():
            parser.error(f"{job['name']}: {job['script']} gibt es nicht")
        if unknown := set(job["set"]) - set(DEFAULTS):
            parser.error(f"{job['name']}: unbekannte Einstellung {', '.join(unknown)}")
        for net in used_nets(job):
            if not (TRAINING / net / "state.pt").exists():
                parser.error(f"{job['name']}: {net} gibt es noch nicht")
    return jobs


def used_nets(job: dict) -> set:
    """Netze, die ein Job braucht."""
    return {REFERENCE} | {job["set"][key] for key in ("start", "judge", "player", "teacher") if job["set"].get(key)} | {name for name, rounds in used_others(job) if rounds is None}


def used_others(job: dict) -> set:
    """Mitspieler, die ein Job braucht: Lauf und Runden."""
    return {(name, rounds) for _, name, rounds in job["set"].get("others", [])}


def check_version(parser: argparse.ArgumentParser) -> None:
    """Achtet darauf, dass ein geändertes node.py auch eine neue Nummer hat."""
    old, new = TARGET / "node.py", SOURCE / "node.py"
    if old.exists() and old.read_bytes() != new.read_bytes():
        numbers = [re.search(r"^VERSION = (\d+)", file.read_text(encoding="utf-8"), re.M) for file in (old, new)]
        if numbers[0] and int(numbers[1][1]) <= int(numbers[0][1]):
            parser.error("node.py ist geändert, bitte dort VERSION erhöhen")


def is_current(path: Path) -> bool:
    """Ob program.zip das heutige node.py enthält."""
    with zipfile.ZipFile(path) as file:
        return file.read("node.py") == (SOURCE / "node.py").read_bytes()


def main() -> None:
    """
    Baut die drei Teile, package.json und die Startdateien.
    """
    parser = argparse.ArgumentParser(description="Paket für die Nodes bauen")
    parser.add_argument("url", help="Adresse von api.php")
    parser.add_argument("--program", action="store_true", help="program.zip neu bauen")
    parser.add_argument("--data", action="store_true", help="data.zip neu bauen")
    args = parser.parse_args()
    jobs = read_jobs(parser)
    program = TARGET / "program.zip"
    parts = {"program.zip": (args.program or program.exists() and not is_current(program), pack_program),
             "data.zip": (args.data, pack_data),
             "run.zip": (True, lambda target: pack_run(target, set().union(*map(used_nets, jobs)), set().union(*map(used_others, jobs))))}
    files = {}
    for name, (again, pack) in parts.items():
        path = TARGET / name
        if again or not path.exists():
            temporary = path.with_suffix(".tmp")
            with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as target:
                pack(target)
            temporary.replace(path)
        files[name] = {"size": path.stat().st_size, "hash": digest(path)}
        print(f"{name}: {files[name]['size'] / 1e6:.0f} MB", flush=True)
    check_version(parser)
    shutil.copy(SOURCE / "node.py", TARGET)
    files["node.py"] = {"size": (TARGET / "node.py").stat().st_size, "hash": digest(TARGET / "node.py")}
    (TARGET / "package.json").write_text(json.dumps({"files": files, "jobs": jobs}, indent=1, ensure_ascii=False), encoding="utf-8")
    for name, end in (("start.cmd", "\r\n"), ("start.sh", "\n")):
        start = (SOURCE / name).read_text(encoding="utf-8").replace("@URL@", args.url)
        (TARGET / name).write_text(start, encoding="utf-8", newline=end)


if __name__ == "__main__":
    main()
