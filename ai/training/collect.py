"""
Holt die Ergebnisse des Clusters auf den eigenen Rechner nach data/training/, auch halbfertige. Danach zeigt sie die Berichtsseite.

Aufruf: python ai/training/collect.py <Adresse von api.php>
"""

import json
import sys
import urllib.request
from pathlib import Path

import config

TRAINING = Path(config.DATA_PATH, "training")
"""Ordner der Trainingsläufe."""


def ask(url: str) -> bytes:
    """Eine Anfrage an den Server."""
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def main() -> None:
    """
    Holt alle Dateien, ältere Stände (nets/) nur einmal.
    """
    url = sys.argv[1]
    for job in json.loads(ask(f"{url}?status")):
        path = TRAINING / job["name"]
        for name, size in job["files"].items():
            file = path / name
            if name.startswith("nets/") and file.exists() and file.stat().st_size == size:
                continue
            data = ask(f"{url}?job={job['name']}&name={name}")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        state = "fertig" if job["done"] else f"{job['rounds']} von {job['total']} Runden" if job["machine"] else "wartet"
        print(f"{job['name']}: {state} {job['machine']}")


if __name__ == "__main__":
    main()
