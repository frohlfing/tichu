"""
Läuft auf den Nodes: holt Daten und Programm vom Server und rechnet dann einen Job nach dem anderen. Ein Job ist ein Trainingslauf.
Gestartet wird es von start.cmd (Windows) oder start.sh (Ubuntu). Alles liegt in einem Ordner; wer ihn löscht, hat nichts mehr davon auf dem Rechner.

Aufruf: python node.py <Adresse von api.php>
"""

import ctypes
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

VERSION = 5
"""Bei jeder Änderung an dieser Datei erhöhen, pack.py achtet darauf. Die Seite des Clusters zeigt sie je Rechner."""

ROOT = Path(__file__).resolve().parent
"""Ordner des Nodes."""

WAIT = 300
"""So viele Sekunden bis zur nächsten Nachfrage."""


SYNC = 600
"""So viele Sekunden liegen zwischen zwei Sicherungen auf dem Server."""

ALIVE = 60
"""So oft fragt ein rechnender Node nach, ob er weitermachen soll."""


CUDA_URL = "https://download-r2.pytorch.org/whl/cu130/torch-2.14.1%2Bcu130-cp313-cp313-win_amd64.whl"
CUDA_SIZE, CUDA_HASH = 1990610146, "f064c797bb497daf2b2b5e32b6d794abef087e3f24e758e6c6f8010bd2698319"
"""PyTorch für NVIDIA-Karten unter Windows, dieselbe Version wie in start.sh. Neuere brauchen unter Windows noch viele Zusatzpakete."""

CUDA_SPACE = 15 * 10 ** 9
"""So viel Platz in Bytes muss dafür frei sein, zum Laden und Auspacken."""

TEST_CUDA = "import sys; sys.path[:0] = sys.argv[1:]; import torch; print('GPU' if torch.ones(9, device='cuda').sum() == 9 else 'CPU')"
"""Rechnet eine Kleinigkeit auf der Grafikkarte; als Argument der Ordner, in dem PyTorch liegt, sonst das eingebaute."""


def machine_name() -> str:
    """Name dieses Rechners; der Zusatz unterscheidet zwei mit gleichem Namen."""
    file = ROOT / "machine.txt"
    if not file.exists():
        name = platform.node().lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
        name = re.sub(r"[^a-z0-9]+", "-", name).strip("-")[:30] or "node"
        file.write_text(f"{name}-{secrets.token_hex(2)}", encoding="utf-8")
    return file.read_text(encoding="utf-8")


def graphics_card() -> str:
    """Modell, Speicher und Treiber der NVIDIA-Grafikkarte, leer = keine gefunden."""
    try:
        result = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
                                capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return ""
    return " + ".join(result.stdout.split("\n")).strip(" +")[:200] if result.returncode == 0 else ""


def learning_device(*folder: Path) -> str:
    """Womit das Training lernt: GPU, wenn PyTorch auf der Grafikkarte rechnen kann, sonst CPU. folder: PyTorch in diesem Ordner prüfen."""
    result = subprocess.run([sys.executable, "-s", "-E", "-W", "ignore", "-c", TEST_CUDA, *folder], capture_output=True, text=True)
    return "GPU" if result.stdout.strip() == "GPU" else "CPU"


def install_cuda() -> None:
    """
    Tauscht unter Windows das PyTorch des Pakets einmalig gegen das für NVIDIA-Karten. Erst wenn es auf der Karte wirklich rechnet,
    kommt es an die Stelle des alten; sonst bleibt alles, wie es war, und das Training lernt auf dem Prozessor.
    """
    done, wheel, folder = ROOT / "cuda.done", ROOT / "cuda.zip", ROOT / "cuda"
    current = Path(sys.prefix, "Lib", "site-packages", "torch")
    if done.exists():
        return
    if shutil.disk_usage(ROOT).free < CUDA_SPACE:
        print("Für PyTorch mit Cuda ist zu wenig Platz frei, ich lerne auf dem Prozessor.", flush=True)
        return
    load(CUDA_URL, wheel, CUDA_SIZE, "PyTorch mit Cuda")
    if digest(wheel) != CUDA_HASH:
        wheel.unlink()
        raise OSError("PyTorch mit Cuda kam beschädigt an")
    shutil.rmtree(folder, ignore_errors=True)
    print("Packe aus ...", flush=True)
    with zipfile.ZipFile(wheel) as file:
        file.extractall(folder)
    works = learning_device(folder) == "GPU"
    if works:
        old = current.with_name("torch-cpu")
        shutil.rmtree(old, ignore_errors=True)
        current.rename(old)
        try:
            (folder / "torch").rename(current)
        except OSError:
            old.rename(current)
            raise
        shutil.rmtree(old, ignore_errors=True)
    print("PyTorch nutzt jetzt die Grafikkarte." if works else "PyTorch kann diese Grafikkarte nicht nutzen, ich lerne auf dem Prozessor.", flush=True)
    done.write_text("GPU" if works else "CPU")
    wheel.unlink()
    shutil.rmtree(folder, ignore_errors=True)


def ask(url: str, start: int = 0, body: bytes | None = None):
    """Öffnet eine Adresse, ab dem Byte start; mit body wird gesendet."""
    # Fremde Server erfahren nicht, wofür es ist
    headers = {"User-Agent": "Python" if url == CUDA_URL else f"tichu-node/{VERSION}",
               "Content-Type": "application/octet-stream"}
    if start:
        headers["Range"] = f"bytes={start}-"
    return urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=60)


def digest(path: Path) -> str:
    """Prüfsumme einer Datei."""
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def load(url: str, path: Path, total: int, title: str) -> None:
    """Lädt eine Datei; nach einem Abbruch geht es an derselben Stelle weiter."""
    while (size := path.stat().st_size if path.exists() else 0) < total:
        with ask(url, size) as response, open(path, "ab") as file:
            while part := response.read(1 << 20):
                file.write(part)
                print(f"\r{title}: {file.tell() / 1e6:.0f} von {total / 1e6:.0f} MB", end="", flush=True)
        print()


def fetch(url: str, name: str, about: dict) -> None:
    """
    Lädt einen Teil des Pakets und packt ihn aus, falls er neu ist. Nach einem Abbruch geht es an derselben Stelle weiter.

    :param name: Datei im Paket.
    :param about: Größe und Prüfsumme laut Server.
    """
    done, path = ROOT / f"{name}.done", ROOT / f"{name}.{about['hash'][:8]}"
    if done.exists() and done.read_text() == about["hash"]:
        return
    load(f"{url}?file={name}", path, about["size"], name)
    if digest(path) != about["hash"]:
        path.unlink()
        raise OSError(f"{name} kam beschädigt an")
    with zipfile.ZipFile(path) as file:
        file.extractall(ROOT)
    path.unlink()
    # numba merkt nicht, wenn sich ein importiertes Modul geändert hat
    for cache in (ROOT / "ai").rglob("__pycache__"):
        shutil.rmtree(cache)
    done.write_text(about["hash"])


def rounds_done(path: Path) -> int:
    """Gespielte Runden eines Trainingslaufs auf diesem Rechner."""
    file = path / "metrics.jsonl"
    lines = file.read_text(encoding="utf-8").splitlines() if file.exists() and (path / "state.pt").exists() else []
    return json.loads(lines[-1])["rounds"] if lines else 0


def download(url: str, job: dict, path: Path) -> None:
    """Holt den Stand eines Trainingslaufs, den ein anderer Rechner angefangen hat."""
    print(f"{job['name']}: übernehme den Stand vom Server", flush=True)
    for name in job["files"]:
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        with ask(f"{url}?job={job['name']}&name={name}") as response:
            (path / name).write_bytes(response.read())


def upload(url: str, name: str, machine: str, path: Path, sent: dict) -> None:
    """
    Lädt die geänderten Dateien eines Trainingslaufs hoch.

    :param sent: Änderungszeit der schon hochgeladenen Dateien; wird ergänzt.
    """
    # Der Stand zuletzt: Bricht es vorher ab, passt auf dem Server noch alles zusammen
    files = [*sorted((path / "nets").glob("*.pt")), path / "config.json", path / "metrics.jsonl", path / "state.pt"]
    for file in files:
        if file.exists() and sent.get(file) != (changed := file.stat().st_mtime):
            ask(f"{url}?job={name}&machine={machine}&name={file.relative_to(path).as_posix()}", body=file.read_bytes()).close()
            sent[file] = changed


def compute(url: str, job: dict, about: dict, machine: str) -> None:
    """
    Rechnet einen Job und lädt den Stand alle SYNC Sekunden hoch. Ohne Verbindung rechnet er weiter und versucht es später wieder.

    :param job: Stand laut Server.
    :param about: Eintrag in der Liste der Jobs, siehe pack.py.
    """
    name, path, sent = job["name"], ROOT / "data" / "training" / job["name"], {}
    if job["rounds"] > rounds_done(path):
        download(url, job, path)
    settings = [f"{key}={value if isinstance(value, str) else json.dumps(value)}" for key, value in dict(about["set"]).items()]
    synced = time.time()
    print(f"Rechne {name}. Anhalten: Fenster schließen. Fortsetzen: die Startdatei öffnen.", flush=True)
    training = subprocess.Popen([sys.executable, "-s", "-E", "-X", "utf8", ROOT / "ai" / "training" / about.get("script", "train.py"), name,
                                 "--rounds", str(about["rounds"]), *about.get("args", []), "--set", *settings])
    try:
        while (code := training.poll()) is None:
            try:
                training.wait(ALIVE)
            except subprocess.TimeoutExpired:
                pass
            try:
                ask(f"{url}?job={name}&machine={machine}&alive", body=b"").close()
                if time.time() - synced > SYNC:
                    upload(url, name, machine, path, sent)
                    synced = time.time()
            except urllib.error.HTTPError as error:
                if error.code in (404, 409):
                    print("Der Server hat diesen Job zurückgezogen oder neu vergeben.", flush=True)
                    return
                print(f"Hochladen abgelehnt ({error.code}), ich rechne weiter.", flush=True)
            except OSError as error:
                print(f"Keine Verbindung ({error}), ich rechne weiter.", flush=True)
    finally:
        if training.poll() is None:
            training.terminate()
            training.wait()
    if code:
        raise OSError("Das Training ist abgebrochen")
    upload(url, name, machine, path, sent)
    ask(f"{url}?job={name}&machine={machine}&done", body=b"").close()
    print(f"{name} ist fertig.", flush=True)


def update(url: str, about: dict) -> None:
    """
    Erneuert dieses Programm, falls es auf dem Server ein neueres gibt, und startet es an dieser Stelle neu.

    :param about: Größe und Prüfsumme laut Server.
    """
    file = Path(__file__).resolve()
    if digest(file) == about["hash"]:
        return
    with ask(f"{url}?file=node.py") as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != about["hash"]:
        raise OSError("node.py kam beschädigt an")
    file.write_bytes(data)
    print("Neue Version geladen, ich starte neu.", flush=True)
    # Der alte Prozess wartet nur noch, so bleibt es ein Fenster
    raise SystemExit(subprocess.call([sys.executable, "-s", "-E", "-X", "utf8", file, url]))


def main() -> None:
    """
    Holt sich einen Job nach dem anderen und rechnet ihn.
    """
    url, machine, card = sys.argv[1], machine_name(), graphics_card()
    if os.name == "nt" and card:
        try:
            install_cuda()
        except OSError as error:
            print(f"PyTorch mit Cuda: {error}. Beim nächsten Start versuche ich es wieder, bis dahin lerne ich auf dem Prozessor.", flush=True)
    device = learning_device()
    print(f"Tichu-Node Version {VERSION}, {machine}, Grafikkarte: {card or 'keine von NVIDIA'}, lernt mit {device}", flush=True)
    if os.name == "nt":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # Der Rechner soll nicht einschlafen, der Bildschirm darf aus
    while True:
        try:
            with ask(url) as response:
                package = json.load(response)
            update(url, package["files"]["node.py"])
            for name in ("data.zip", "run.zip"):
                fetch(url, name, package["files"][name])
            with ask(f"{url}?claim&machine={machine}", body=json.dumps({"gpu": card, "device": device}).encode()) as response:
                job = json.load(response)
            if job:
                compute(url, job, next(about for about in package["jobs"] if about["name"] == job["name"]), machine)
            else:
                print(f"{time.strftime('%H:%M')} Kein Job frei, ich warte.", flush=True)
                time.sleep(WAIT)
        except urllib.error.HTTPError as error:
            print(f"Server antwortet mit {error.code}, neuer Versuch gleich.", flush=True)
            time.sleep(30)
        except OSError as error:
            print(f"{error}. Neuer Versuch gleich.", flush=True)
            time.sleep(30)


if __name__ == "__main__":
    main()
