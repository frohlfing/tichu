"""
Das Netz in PyTorch: schätzt für die Lage nach einem Zug die Punktdifferenz am Rundenende.
"""

import numpy as np
import torch
from torch import nn

from agents.net_agent import to_weights
from lib.features import FEATURES, SCALES


class ValueNet(nn.Module):
    """Drei verdeckte Schichten mit ReLU, ein linearer Ausgang (Punkte / 100)."""

    def __init__(self, sizes: list):
        """
        :param sizes: Knoten der drei verdeckten Schichten.
        """
        super().__init__()
        all_sizes = [FEATURES, *sizes, 1]
        self.layers = nn.ModuleList(nn.Linear(a, b) for a, b in zip(all_sizes, all_sizes[1:]))
        self.register_buffer("scales", torch.from_numpy(SCALES), persistent=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        :param x: Merkmale als uint8 [Lagen, FEATURES].
        :return: Schätzung je Lage.
        """
        x = x.float() * self.scales
        for layer in self.layers[:-1]:
            x = torch.relu(layer(x))
        return self.layers[-1](x)[:, 0]


def engine_weights(state: dict) -> tuple:
    """
    Bringt gespeicherte Gewichte in die Form für lib/play.py.

    :param state: state_dict eines ValueNet.
    """
    count = len(state) // 2
    layers = [(state[f"layers.{i}.weight"].numpy(), state[f"layers.{i}.bias"].numpy()) for i in range(count)]
    # Netze aus der Zeit, als es weniger Merkmale gab
    missing = FEATURES - layers[0][0].shape[1]
    layers[0] = np.pad(layers[0][0], ((0, 0), (0, missing))), layers[0][1]
    return to_weights(layers)
