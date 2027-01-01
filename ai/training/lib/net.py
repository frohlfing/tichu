"""
Das Netz in PyTorch: schätzt für die Spielsituation nach einer Entscheidung, wie gut sie für das eigene Team ist.

Ein Netz mit Gedächtnis liest dazu alle Züge der Runde nacheinander mit einer GRU (lib/memory.py). Deren Notizen am Ende sind weitere Eingaben der ersten Schicht.
"""

import torch
from torch import nn

from agents.net_agent import to_weights, with_cache
from lib import engine as e
from lib.features import AT_MOVES, AT_NOTES, INPUTS, MOVE, OPEN, OPEN_CARDS, SCALES
from lib.memory import ReadMoves


class ValueNet(nn.Module):
    """Drei verdeckte Schichten mit ReLU, ein linearer Ausgang (siehe play_many() in lib/play.py)."""

    def __init__(self, sizes: list, inputs: int = INPUTS, notes: bool = True, gru: int = 0, sees_all: bool = False):
        """
        :param sizes: Knoten der drei verdeckten Schichten.
        :param inputs: So viele Merkmale kennt das Netz, von vorn gezählt.
        :param notes: Ob es den Notizzettel kennt. Sonst bleiben dessen Gewichte 0, die Plätze sind nur für die Engine da.
        :param gru: Größe des Gedächtnisses, 0 = keins.
        :param sees_all: Ob es die Karten der anderen sieht (Lehrer und Schummler).
        """
        super().__init__()
        all_sizes = [inputs + gru + OPEN_CARDS * sees_all, *sizes, 1]
        self.layers = nn.ModuleList(nn.Linear(a, b) for a, b in zip(all_sizes, all_sizes[1:]))
        scales = torch.from_numpy(SCALES[:inputs].copy())
        if not notes:
            scales[AT_NOTES:AT_MOVES] = 0
            self.layers[0].weight.data[:, AT_NOTES:AT_MOVES] = 0
        self.register_buffer("scales", scales, persistent=False)
        self.sees_all = sees_all
        self.gru = nn.GRU(MOVE, gru, batch_first=True) if gru else None

    def remember(self, x: torch.Tensor) -> torch.Tensor:
        """
        Liest die Züge der Runde und gibt die Notizen am Ende zurück. Auf der Grafikkarte rechnet die GRU von PyTorch, sonst lib/memory.py.

        :param x: Merkmale; gebraucht werden nur die Züge am Ende der Zeile.
        """
        log = x[:, INPUTS:OPEN].reshape(len(x), -1, 2)
        all_lengths = (log[..., 0] > 0).sum(1)
        # Ist der Verlauf der Anfang des Verlaufs in der Zeile davor, genügt es, den längeren zu lesen: bei den Möglichkeiten einer
        # Entscheidung und bei Entscheidungen desselben Spielers, die späteste zuerst
        fresh, newer = torch.ones(len(log), dtype=torch.bool, device=x.device), all_lengths[:-1] - all_lengths[1:]
        numbers = torch.arange(log.shape[1], device=x.device)
        place = numbers + newer.clamp(min=0)[:, None]
        before = log[:-1].gather(1, place.clamp(max=log.shape[1] - 1)[..., None].expand(-1, -1, 2))
        valid = numbers < all_lengths[1:, None]
        fresh[1:] = (newer < 0) | ((before != log[1:]).any(2) & valid).any(1)
        gru = self.gru
        if x.is_cuda:
            notes = gru(split_moves(log[fresh], all_lengths[fresh]))[0]
            return torch.nn.functional.pad(notes, (0, 0, 1, 0))[fresh.cumsum(0) - 1, all_lengths]
        notes = ReadMoves.apply(x[fresh], gru.weight_ih_l0.T, gru.bias_ih_l0, gru.weight_hh_l0.T, gru.bias_hh_l0)
        return notes[fresh.cumsum(0) - 1, all_lengths]

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        :param x: Merkmale als uint8 [Spielsituationen, FEATURES], auch wenn das Netz auf der Grafikkarte liegt.
        :return: Schätzung je Spielsituation.
        """
        x = x.to(self.scales.device)
        notes = [self.remember(x)] if self.gru else []
        cards = [x[:, OPEN:].float()] if self.sees_all else []
        x = torch.cat([x[:, :len(self.scales)].float() * self.scales, *notes, *cards], 1)
        for layer in self.layers[:-1]:
            x = torch.relu(layer(x))
        return self.layers[-1](x)[:, 0]


def split_moves(log: torch.Tensor, lengths: torch.Tensor) -> torch.Tensor:
    """
    Zerlegt Züge in ihre Merkmale wie _write_move() in lib/memory.py, der älteste zuerst.

    :param log: Züge am Ende einer Zeile Merkmale [Zeilen, Züge, 2], der neueste zuerst.
    :param lengths: Zahl der Züge je Zeile; dahinter steht in der Ausgabe Unsinn, den niemand liest.
    """
    place = (lengths[:, None] - 1 - torch.arange(int(lengths.max()), device=log.device)).clamp(min=0)
    move, more = log.gather(1, place[..., None].expand(-1, -1, 2)).long().unbind(2)
    kind, rank = move >> 2 & 7, more >> 4
    played = kind != e.PASS
    x = torch.zeros(*move.shape, MOVE, device=log.device)
    x.scatter_(2, (move & 3)[..., None], 1.0)
    x.scatter_add_(2, (4 + kind)[..., None], played[..., None].float())
    x[..., 11] = (played & (move & 32 > 0)).float()
    x[..., 12] = (played & (move & 64 > 0)).float()
    x[..., 13] = played * (more & 15) / 14
    return x.scatter_add_(2, (13 + rank)[..., None], (played & (rank > 0))[..., None].float())


def widen(state: dict, inputs: int) -> dict:
    """
    Gibt einem gespeicherten Netz weitere Eingaben. Sie beginnen mit Gewicht 0, das Netz rechnet also zunächst wie vorher.

    :param state: state_dict eines ValueNet.
    :param inputs: Neue Zahl der Eingaben.
    """
    weights = state["layers.0.weight"]
    return state | {"layers.0.weight": torch.nn.functional.pad(weights, (0, inputs - weights.shape[1]))}


def engine_weights(state: dict, sees_all: bool = False) -> tuple:
    """
    Bringt gespeicherte Gewichte in die Form für lib/play.py.

    :param state: state_dict eines ValueNet.
    :param sees_all: Ob dieses Netz die Karten der anderen sieht.
    """
    state = {key: value.cpu() for key, value in state.items()}
    cards = None
    if sees_all:
        weights = state["layers.0.weight"]
        state, cards = state | {"layers.0.weight": weights[:, :-OPEN_CARDS]}, weights[:, -OPEN_CARDS:].numpy()
    gru = [state[f"gru.{kind}_l0"].numpy() for kind in ("weight_ih", "bias_ih", "weight_hh", "bias_hh")] if "gru.weight_ih_l0" in state else []
    if gru:
        weights = state["layers.0.weight"]
        size = len(gru[2][0])
        state, gru = state | {"layers.0.weight": weights[:, :-size]}, [*gru, weights[:, -size:].numpy()]
    state, count = widen(state, INPUTS), sum(key.startswith("layers.") for key in state) // 2
    layers = [(state[f"layers.{i}.weight"].numpy(), state[f"layers.{i}.bias"].numpy()) for i in range(count)]
    return to_weights(layers, gru, cards)


def own_nets(*nets) -> tuple:
    """Dieselben Netze für einen Thread: Jedes mit Gedächtnis bekommt Platz, um sich die laufende Runde zu merken."""
    return tuple(with_cache(net) for net in nets)
