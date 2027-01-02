"""
Kartenschätzer: benotet für jede Karte, die ein Spieler nicht sieht, wie gut sie zu jedem der drei anderen passt. Nach diesen Noten lassen
sich die verdeckten Karten für Probespiele verteilen, statt rein zufällig.
"""

import numpy as np
import torch
from numba import njit

from lib import engine as e
from lib.features import FEATURES, INPUTS, SCALES, write_features
from lib.montecarlo import deal, redeal, step

SWAPS = 20
"""Tauschversuche je Karte beim Verteilen."""


class GuessNet(torch.nn.Module):
    """Merkmale eines Spielers -> Noten [56 Karten, 3 Plätze]: rechts, Partner, links."""

    def __init__(self, inputs: int, sizes: tuple):
        """
        Legt das Netz an.

        :param inputs: So viele Merkmale sieht es, siehe lib/features.py.
        :param sizes: Größe der beiden inneren Schichten.
        """
        super().__init__()
        self.inputs = inputs
        ends = [inputs, *sizes, 56 * 3]
        self.layers = torch.nn.ModuleList(torch.nn.Linear(a, b) for a, b in zip(ends, ends[1:]))
        self.register_buffer("scales", torch.from_numpy(SCALES[:inputs].copy()))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Noten je Zeile, Karte und Platz."""
        x = x[:, :self.inputs].float() * self.scales
        for layer in self.layers[:-1]:
            x = torch.relu(layer(x))
        return self.layers[-1](x).view(-1, 56, 3)


def guess_weights(net: GuessNet) -> tuple:
    """Gewichte für die Engine: je Schicht [Eingänge + 1, Ausgänge], die letzte Zeile ist der feste Anteil."""
    weights = []
    for i, layer in enumerate(net.layers):
        weight = layer.weight.detach().cpu().numpy() * (net.scales.cpu().numpy() if i == 0 else 1)
        weights.append(np.ascontiguousarray(np.vstack([weight.T, layer.bias.detach().cpu().numpy()[None]]).astype(np.float32)))
    return tuple(weights)


@njit(cache=True)
def find_unseen(s, player):
    """Karten, deren Platz ein Spieler nicht kennt: weder gespielt noch auf seiner Hand noch von ihm geschupft."""
    unseen = e.ALL_CARDS & ~s[e.HANDS + player]
    for p in range(4):
        unseen &= ~s[e.PLAYED_BY + p]
    for i in range(3):
        unseen &= ~e.bit(s[e.GIVEN + 3 * player + i])
    return unseen


@njit(cache=True, fastmath=True)
def guess(s, player, weights, x):
    """Noten [56, 3] in einem Spielstand; x nimmt die Merkmale auf."""
    zero = np.int64(0)
    write_features(x, s, player, zero, zero, zero, zero)
    values = weights[0][-1].copy()
    for i in range(len(weights[0]) - 1):
        if x[i]:
            for k in range(len(values)):
                values[k] += np.float32(x[i]) * weights[0][i, k]
    for layer in (weights[1], weights[2]):
        result = layer[-1].copy()
        for i in range(len(layer) - 1):
            if values[i] > 0:
                for k in range(len(result)):
                    result[k] += values[i] * layer[i, k]
        values = result
    return values.reshape(56, 3)


@njit(cache=True)
def redeal_by(s, player, notes):
    """
    Verteilt die verdeckten Karten wie redeal() und tauscht dann, bis die Verteilung den Noten folgt (Metropolis-Verfahren). Was sicher
    ist, bleibt: Kartenzahlen, eigene Schupfkarten und wer einen gewünschten Rang nicht hat.
    """
    world, unseen = redeal(s, player), find_unseen(s, player)
    cards, places, n = np.empty(56, np.int64), np.empty(56, np.int64), 0
    for card in range(56):
        if unseen & e.bit(card):
            cards[n] = card
            for i in range(3):
                if world[e.HANDS + (player + 1 + i) % 4] & e.bit(card):
                    places[n] = i
            n += 1
    for _ in range(SWAPS * n if n > 1 else 0):
        i, j = np.random.randint(0, n), np.random.randint(0, n)
        a, b, from_a, from_b = cards[i], cards[j], places[i], places[j]
        if from_a == from_b:
            continue
        change = notes[a, from_b] + notes[b, from_a] - notes[a, from_a] - notes[b, from_b]
        if change < 0 and np.random.random() >= np.exp(change):
            continue
        p, q = (player + 1 + from_a) % 4, (player + 1 + from_b) % 4
        if (s[e.WITHOUT + p] and e.CARD_RANKS[b] == s[e.WITHOUT + p]) or (s[e.WITHOUT + q] and e.CARD_RANKS[a] == s[e.WITHOUT + q]):
            continue
        world[e.HANDS + p] ^= e.bit(a) | e.bit(b)
        world[e.HANDS + q] ^= e.bit(a) | e.bit(b)
        places[i], places[j] = from_b, from_a
    return world


@njit(cache=True, nogil=True)
def collect_views(rounds, seed, nets, share):
    """
    Sammelt Spielsituationen aus dem Selbstspiel.

    :param nets: Netz 0 spielt auf allen Plätzen.
    :param share: Anteil der Züge.
    :return: Merkmale je Situation und je Karte, wer sie hat: 1 rechts, 2 Partner, 3 links, 0 = bekannt.
    """
    np.random.seed(seed)
    work, s, zero = e.new_workspace(), np.zeros(e.SIZE, np.int64), np.int64(0)
    x, best_x = np.empty(FEATURES, np.uint8), np.empty(FEATURES, np.uint8)
    size, n = int(rounds * 90 * share) + 50, 0
    xs, owners = np.empty((size, INPUTS), np.uint8), np.zeros((size, 56), np.uint8)
    for _ in range(rounds):
        deal(s, np.random.permutation(56), nets[0], x)
        while s[e.PHASE] != e.OVER:
            if s[e.PHASE] == e.PLAY and n < size and np.random.random() < share:
                player = s[e.TURN]
                write_features(x, s, player, zero, zero, zero, zero)
                xs[n], unseen = x[:INPUTS], find_unseen(s, player)
                for card in range(56):
                    for i in range(3):
                        if unseen & s[e.HANDS + (player + 1 + i) % 4] & e.bit(card):
                            owners[n, card] = i + 1
                n += 1
            step(work, s, nets[0], x, best_x)
    return xs[:n], owners[:n]


@njit(cache=True, nogil=True)
def view_states(states):
    """
    Sieht gespeicherte Spielstände aus Sicht des Spielers am Zug, siehe replay() in lib/human.py.

    :return: wie collect_views().
    """
    n, zero, x = len(states), np.int64(0), np.empty(FEATURES, np.uint8)
    xs, owners = np.empty((n, INPUTS), np.uint8), np.zeros((n, 56), np.uint8)
    for k in range(n):
        s = states[k, :e.SIZE].copy()
        player = s[e.TURN]
        write_features(x, s, player, zero, zero, zero, zero)
        xs[k], unseen = x[:INPUTS], find_unseen(s, player)
        for card in range(56):
            for i in range(3):
                if unseen & s[e.HANDS + (player + 1 + i) % 4] & e.bit(card):
                    owners[k, card] = i + 1
    return xs, owners


def compare_pairs(notes: torch.Tensor, owners: torch.Tensor, shifts: int) -> tuple:
    """
    Vergleicht die echte Verteilung mit solchen, in denen zwei Karten verschiedener Spieler vertauscht sind.

    :param notes: Noten des Netzes.
    :param owners: Wer die Karten hat, siehe collect_views().
    :param shifts: So viele zufällige Abstände zwischen den Karten eines Paares, 55 = alle Paare.
    :return: Fehler (0,693 = geraten) und Anteil der Paare, bei denen die echte Verteilung die besseren Noten hat.
    """
    places = (owners.long() - 1).clamp(min=0)
    own = notes.gather(2, places[:, :, None])[:, :, 0]
    loss = hits = count = 0
    for shift in (torch.randperm(55)[:shifts] + 1).tolist():
        other, moved = places.roll(shift, 1), owners.roll(shift, 1)
        gain = own + own.roll(shift, 1) - notes.gather(2, other[:, :, None])[:, :, 0] - notes.roll(shift, 1).gather(2, places[:, :, None])[:, :, 0]
        valid = ((owners > 0) & (moved > 0) & (owners != moved)).float()
        loss = loss + (torch.nn.functional.softplus(-gain) * valid).sum()
        hits, count = hits + ((gain > 0).float() * valid).sum(), count + valid.sum()
    return loss / count, hits / count
