"""
Schreibt das Netz eines Laufs für PHP: data/training/final/<Name am Tisch>.bin sind nur die Gewichte, .json nennt den Lauf und
die Größe der Schichten. Danach lässt es sich in den Optionen auswählen (net.php).

Aufruf: python ai/training/export.py <Name> [--table tichu-316k-v1]
        --table: Name am Tisch, sonst heißt das Netz dort wie der Lauf
"""

import argparse
import json
from pathlib import Path

import numpy as np
import torch

import config
from lib.net import engine_weights

TARGET = Path(config.DATA_PATH, "training", "final")
"""Ordner der Netze für PHP."""


def main() -> None:
    """
    Nimmt die gemittelten Gewichte des letzten Stands.
    """
    parser = argparse.ArgumentParser(description="Netz für PHP schreiben")
    parser.add_argument("name", help="Name des Laufs")
    parser.add_argument("--table", help="Name am Tisch")
    args = parser.parse_args()
    name = args.name
    state = torch.load(Path(config.DATA_PATH, "training", name, "state.pt"), weights_only=True)
    if "gru.weight_ih_l0" in state["average"]:
        parser.error("Netze mit Gedächtnis kann net.php noch nicht rechnen")
    weights = list(engine_weights(state["average"])[:4])
    # Eingänge am Ende, die das Netz nicht kennt, weglassen; die letzte Zeile sind die Schwellen
    used = max(i for i, row in enumerate(weights[0][:-1]) if row.any()) + 1
    weights[0] = np.concatenate([weights[0][:used], weights[0][-1:]])
    TARGET.mkdir(exist_ok=True)
    file = TARGET / f"{args.table or name}.bin"
    file.write_bytes(b"".join(np.ascontiguousarray(layer, "<f4").tobytes() for layer in weights))
    about = {"run": name, "rounds": int(state["progress"][1]), "layers": [list(layer.shape) for layer in weights]}
    file.with_suffix(".json").write_text(json.dumps(about) + "\n", encoding="utf-8", newline="\n")
    print(f"{file}: {file.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
