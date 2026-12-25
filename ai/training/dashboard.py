"""
Diagrammseite zum Training: zeigt die Läufe aus data/training/ live und startet oder hält sie an. Nur von diesem Rechner
aus erreichbar.

Aufruf: python ai/training/dashboard.py [--port 8088]
"""

import argparse
import json
import re
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import config

HERE = Path(__file__).parent
"""Ordner der Trainingsskripte."""

RUNS = Path(config.DATA_PATH, "training")
"""Ordner aller Läufe."""

LOG = Path(config.DATA_PATH, "..", "docs", "KI-Protokoll.md")
"""Entscheidungen zum Nachlesen."""

processes: dict = {}
"""Von hier gestartete Läufe: Name => Prozess."""


def run_path(name: str) -> Path | None:
    """Ordner eines Laufs oder None, wenn der Name nicht erlaubt ist."""
    return RUNS / name if re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", name) else None


def is_running(path: Path) -> bool:
    """Ob an dem Lauf gerade gerechnet wird: gerade hier gestartet oder ein frisches Lebenszeichen von train.py."""
    process = processes.get(path.name)
    if process and process.poll() is None:
        return True
    try:
        return time.time() - (path / "running").stat().st_mtime < 10
    except FileNotFoundError:
        return False


def list_runs() -> list:
    """Alle Läufe, der zuletzt benutzte zuerst."""
    files = sorted(RUNS.glob("*/config.json"), key=lambda f: -(f.parent / "metrics.jsonl").stat().st_mtime
                   if (f.parent / "metrics.jsonl").exists() else 0)
    return [{"name": f.parent.name, "running": is_running(f.parent),
             "stopping": is_running(f.parent) and (f.parent / "stop").exists(),
             "config": json.loads(f.read_text(encoding="utf-8"))} for f in files]


def read_metrics(path: Path, skip: int) -> list:
    """
    Messwerte eines Laufs.

    :param skip: So viele Zeilen kennt die Seite schon.
    """
    file = path / "metrics.jsonl"
    lines = file.read_text(encoding="utf-8").splitlines(keepends=True) if file.exists() else []
    return [json.loads(line) for line in lines[skip:] if line.endswith("\n")]


class Handler(BaseHTTPRequestHandler):
    """Beantwortet die Anfragen der Seite."""

    def reply(self, status: int, body: bytes, kind: str = "application/json") -> None:
        """Schickt eine Antwort."""
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def is_local(self) -> bool:
        """Lehnt Anfragen ab, die eine fremde Webseite über einen eigenen Namen hierher leitet."""
        return (self.headers.get("Host") or "").split(":")[0] in ("localhost", "127.0.0.1")

    def do_GET(self) -> None:
        """/ = Seite, /api/runs = Läufe, /api/progress = Versionen und Protokoll, /KI-....svg = Vergleich der KIs,
        /api/metrics/<Name>/<bekannte Zeilen> = Messwerte."""
        if not self.is_local():
            return self.reply(403, b"{}")
        if self.path == "/":
            return self.reply(200, (HERE / "dashboard" / "index.html").read_bytes(), "text/html")
        if self.path == "/api/runs":
            return self.reply(200, json.dumps(list_runs()).encode())
        if self.path == "/api/progress":
            versions = RUNS / "versions.json"
            return self.reply(200, json.dumps({
                "versions": json.loads(versions.read_text(encoding="utf-8")) if versions.exists() else [],
                "log": LOG.read_text(encoding="utf-8")}).encode())
        if self.path in ("/KI-Vergleich.svg", "/KI-Schaetzung.svg"):
            file = LOG.with_name(self.path[1:])
            return self.reply(200, file.read_bytes(), "image/svg+xml") if file.exists() else self.reply(404, b"{}")
        match = re.fullmatch(r"/api/metrics/([^/]+)/(\d+)", self.path)
        path = run_path(match[1]) if match else None
        if path:
            return self.reply(200, json.dumps(read_metrics(path, int(match[2]))).encode())
        self.reply(404, b"{}")

    def do_POST(self) -> None:
        """/api/start/<Name> und /api/stop/<Name>. Den eigenen Header kann eine fremde Webseite nicht mitschicken."""
        match = re.fullmatch(r"/api/(start|stop)/([^/]+)", self.path)
        path = run_path(match[2]) if match else None
        if not self.is_local() or self.headers.get("X-Dashboard") != "1" or not path:
            return self.reply(403, b"{}")
        if match[1] == "stop" and is_running(path):
            (path / "stop").touch()
        elif match[1] == "start" and not is_running(path):
            path.mkdir(parents=True, exist_ok=True)
            with open(path / "log.txt", "w", encoding="utf-8") as log:
                processes[path.name] = subprocess.Popen([sys.executable, "-X", "utf8", str(HERE / "train.py"),
                                                         path.name], stdout=log, stderr=log)
        self.reply(200, b"{}")

    def log_message(self, *args) -> None:
        """Keine Zeile je Anfrage."""


def main() -> None:
    """
    Startet die Seite.
    """
    parser = argparse.ArgumentParser(description="Diagrammseite zum Training")
    parser.add_argument("--port", type=int, default=8088)
    args = parser.parse_args()
    RUNS.mkdir(parents=True, exist_ok=True)
    print(f"Diagramme: http://localhost:{args.port}/  (Ende mit Strg+C; laufende Trainings rechnen weiter)", flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
