"""
Schreibt das Netz eines Laufs für PHP: public/api/lib/netweights.php. Danach spielt die KI am Tisch damit (net.php).

Aufruf: python ai/training/export.py <Name>
"""

import argparse
from pathlib import Path

import torch

import config
from lib.net import engine_weights

TARGET = Path(config.DATA_PATH, "..", "public", "api", "lib", "netweights.php").resolve()
"""Datei für PHP."""


def main() -> None:
    """
    Nimmt die gemittelten Gewichte des letzten Stands.
    """
    parser = argparse.ArgumentParser(description="Netz für PHP schreiben")
    parser.add_argument("name", help="Name des Laufs")
    name = parser.parse_args().name
    state = torch.load(Path(config.DATA_PATH, "training", name, "state.pt"), weights_only=True)
    layers = [",\n".join("[" + ",".join(f"{weight:.5g}" if weight else "0.0" for weight in row) + "]"
                         for row in layer.tolist()) for layer in engine_weights(state["average"])]
    text = f"<?php\n\n// Erzeugt von ai/training/export.py: Lauf {name}, {state['progress'][1]} Runden\nreturn [[\n"
    TARGET.write_text(text + "\n], [\n".join(layers) + "\n]];\n", encoding="utf-8", newline="\n")
    print(f"{TARGET}: {TARGET.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
