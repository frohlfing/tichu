"""
Mitspieler für die Endbewertung (arena.py): menschliche Typen und Computerspieler.

Die menschlichen Typen sind der Menschenkenner mit einer Eigenart: ein fester Zuschlag auf eine Wahl, zum Beispiel auf die Ansage
eines Tichus. Er steckt in den Gewichten, deshalb spielen sie wie jedes andere Netz. Die Zuschläge sind so eingestellt, dass die
Gewohnheit so selten oder so oft vorkommt wie bei jedem zwanzigsten Menschen der Brettspielwelt (docs/NNet.md, Endbewertung).
"""

import numpy as np

from lib.features import INPUTS

SMALL, GRAND = 355, 356
"""Merkmale der eigenen Ansagen (lib/features.py)."""

RIGHT, PARTNER, LEFT = 291, 308, 325
"""Merkmale der abgegebenen Karten, dahinter je Rang: 0 = Hund, 14 = Ass, 15 = Drache, 16 = Phönix."""

DOG, TOP = 0, (14, 15, 16)


def _cards(places: tuple, ranks: tuple, bonus: float) -> dict:
    """Derselbe Zuschlag für mehrere abgegebene Karten."""
    return {place + rank: bonus for place in places for rank in ranks}


AVERAGE = {SMALL: -0.11, GRAND: -0.03} | _cards((PARTNER,), TOP, -0.05)
"""Der Menschenkenner spielt wie gute Menschen; so sagt er an und schupft er wie der Durchschnitt aller Spieler."""

HUMANS = {name: AVERAGE | bonus for name, bonus in {
    "Durchschnitt": {},
    "Draufgänger": {SMALL: 0.09, GRAND: 0.15},
    "Vorsichtiger": {SMALL: -0.29, GRAND: -0.25},
    "Großzügiger": _cards((PARTNER,), TOP, 0.0),
    "Geiziger": _cards((PARTNER,), TOP, -0.16),
    "Hund zum Gegner": _cards((RIGHT, LEFT), (DOG,), 2.0) | _cards((PARTNER,), (DOG,), -0.07),
    "Hund behalten": _cards((RIGHT, PARTNER, LEFT), (DOG,), -0.36),
    "Anfänger": {},
}.items()}
"""Menschliche Typen: Zuschlag je Merkmal in 100 Punkten."""

COMPUTERS = ("heuristik-v2", "zero-selfplay-144k-v1", "behavior-selfplay-144k-v2", "behavior-selfplay-279k-v2", "nnet-290k-v1e")
"""Computerspieler: Agenten aus measure.py und ältere Netze."""

SHARES = ((tuple(HUMANS), 0.80), (COMPUTERS, 0.20))
"""Wie oft eine Gruppe am Tisch sitzt; innerhalb der Gruppe ist jeder gleich wahrscheinlich."""

MISTAKES = 0.3
"""So stark sind die Gewichte des Anfängers verfälscht; das kostet ihn rund 18 Punkte je Runde."""


def add_bonus(net: tuple, bonus: dict) -> tuple:
    """
    Baut Zuschläge in ein Netz ein: Ein zusätzlicher Knoten je Schicht reicht ihre Summe unverändert bis zum Ausgang durch.

    :param net: Gewichte wie von to_weights() in agents/net_agent.py.
    :param bonus: Zuschlag je Merkmal, das nur 0 oder 1 sein kann.
    """
    row = np.zeros(INPUTS + 1, np.float32)
    for feature, value in bonus.items():
        row[feature] = value
    # Der Knoten darf nie unter 0 fallen, sonst schneidet ihn ReLU ab.
    shift = np.float32(-np.minimum(row, 0).sum())
    row[-1] = shift
    layers = [np.hstack([net[0], row[:, None]])]
    for i, weights in enumerate(net[1:4], 1):
        last = i == 3
        wider = np.zeros((weights.shape[0] + 1, weights.shape[1] + (not last)), np.float32)
        wider[:weights.shape[0] - 1, :weights.shape[1]] = weights[:-1]
        wider[-1, :weights.shape[1]] = weights[-1]
        wider[-2, -1] = 1
        if last:
            wider[-1, -1] -= shift
        layers.append(wider)
    return (*(np.ascontiguousarray(layer) for layer in layers), *net[4:])


def blur(net: tuple, strength: float) -> tuple:
    """Verfälscht jedes Gewicht zufällig, aber immer gleich: So entstehen feste falsche Vorlieben."""
    generator = np.random.default_rng(1)
    return tuple(np.ascontiguousarray(w * (1 + strength * generator.standard_normal(w.shape, np.float32))) for w in net)


def character(net: tuple, name: str) -> tuple:
    """
    Macht aus dem Menschenkenner einen Mitspieler.

    :param net: Gewichte des Menschenkenners.
    :param name: Name aus HUMANS.
    """
    return add_bonus(blur(net, MISTAKES) if name == "Anfänger" else net, HUMANS[name])
