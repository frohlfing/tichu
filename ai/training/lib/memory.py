"""
Das Gedächtnis eines Netzes: eine GRU, die alle Züge der Runde nacheinander liest und sich dabei Notizen macht. Dieselbe Rechnung wie
torch.nn.GRU, aber mit Numba übersetzt: Beim Spielen geht es nicht ohne, beim Lernen ist es um ein Vielfaches schneller.

Gewichte stehen als [Eingang, 3 x Größe], hinten die drei Teile einer GRU: vergessen, behalten, neue Notiz.
"""

import numpy as np
import torch
from numba import get_num_threads, njit, prange

from lib import engine as e
from lib.features import INPUTS, MOVE

ONE = np.float32(1)


@njit(cache=True, fastmath=True)
def add_row(out, weights, row, factor):
    """Zählt eine Zeile Gewichte dazu."""
    for j in range(len(out)):
        out[j] += factor * weights[row, j]


@njit(cache=True, fastmath=True)
def _add_notes(out, memory, notes):
    """Zählt alle Zeilen dazu, jede mal ihre Notiz; immer acht auf einmal, das geht viel schneller als einzeln."""
    for k in range(0, len(notes), 8):
        a, b, c, d, i, f, g, h = (notes[k], notes[k + 1], notes[k + 2], notes[k + 3], notes[k + 4], notes[k + 5], notes[k + 6], notes[k + 7])
        r0, r1, r2, r3, r4, r5, r6, r7 = (memory[k], memory[k + 1], memory[k + 2], memory[k + 3], memory[k + 4], memory[k + 5],
                                          memory[k + 6], memory[k + 7])
        for j in range(len(out)):
            out[j] += a * r0[j] + b * r1[j] + c * r2[j] + d * r3[j] + i * r4[j] + f * r5[j] + g * r6[j] + h * r7[j]


@njit(cache=True, fastmath=True)
def _squash(x, factor):
    """
    Ersetzt jede Zahl durch 1 / (1 + exp(-factor * x)). Ohne np.exp(), damit der Prozessor mehrere auf einmal rechnet: exp(y) = exp(y / 32) hoch 32.
    """
    for k in range(len(x)):
        y = min(max(-factor * x[k], np.float32(-16)), np.float32(16)) * np.float32(1 / 32)
        y = ONE + y * (ONE + y * (np.float32(1 / 2) + y * (np.float32(1 / 6) + y * (np.float32(1 / 24) + y * (np.float32(1 / 120)
            + y * (np.float32(1 / 720) + y * np.float32(1 / 5040)))))))
        y *= y
        y *= y
        y *= y
        y *= y
        y *= y
        x[k] = ONE / (ONE + y)


@njit(cache=True)
def count_moves(x):
    """Zahl der Züge in einer Zeile Merkmale."""
    count = 0
    while count < e.MOVE_COUNT and x[INPUTS + 2 * count]:
        count += 1
    return count


@njit(cache=True)
def _write_move(x, i, places, values):
    """
    Zerlegt den i-ten Zug (0 = der neueste) in seine Merkmale, Reihenfolge wie in der Zugliste (lib/features.py).

    :param places: Nimmt die Nummern der Merkmale auf, values ihre Werte.
    :return: Zahl der Merkmale.
    """
    move, more = np.int64(x[INPUTS + 2 * i]), np.int64(x[INPUTS + 2 * i + 1])
    kind, rank, n = move >> 2 & 7, more >> 4, 1
    values[:] = 1
    places[0] = move & 3
    if kind != e.PASS:
        places[1], places[2], values[2] = 4 + kind, 13, np.float32(more & 15) / 14
        n = 3
        if move & 32:
            places[n] = 11
            n += 1
        if move & 64:
            places[n] = 12
            n += 1
        if rank:
            places[n] = 13 + rank
            n += 1
    return n


@njit(cache=True, fastmath=True)
def read_moves(x, inputs, input_bias, memory, memory_bias, notes, gates, sums, start=0):
    """
    Liest die Züge einer Zeile, der älteste zuerst.

    :param notes: Nimmt die Notizen nach jedem Zug auf [Züge + 1, Größe], Zeile 0 = leer.
    :param start: So viele der ältesten Züge sind schon gelesen, ihre Notizen stehen in notes.
    :param gates: Nimmt je Zug die drei Teile auf [Züge, 3 x Größe], ebenso sums den Beitrag der alten Notizen zur neuen [Züge, Größe].
    :return: Zahl der Züge.
    """
    count, size = count_moves(x), notes.shape[1]
    a, b = np.empty(3 * size, np.float32), np.empty(3 * size, np.float32)
    places, values = np.empty(6, np.int64), np.empty(6, np.float32)
    if not start:
        notes[0] = 0
    for t in range(start, count):
        a[:], b[:] = input_bias, memory_bias
        for i in range(_write_move(x, count - 1 - t, places, values)):
            add_row(a, inputs, places[i], values[i])
        _add_notes(b, memory, notes[t])
        reset, keep, new = gates[t, :size], gates[t, size:2 * size], gates[t, 2 * size:]
        sums[t] = b[2 * size:]
        gates[t, :2 * size] = a[:2 * size] + b[:2 * size]
        _squash(gates[t, :2 * size], ONE)
        new[:] = a[2 * size:] + reset * sums[t]
        _squash(new, np.float32(2))
        for k in range(size):
            new[k] = np.float32(2) * new[k] - ONE  # tanh
            notes[t + 1, k] = (ONE - keep[k]) * new[k] + keep[k] * notes[t, k]
    return count


@njit(cache=True, fastmath=True)
def _learn_moves(x, count, memory, notes, gates, sums, wanted, grads):
    """
    Der Rückweg zu read_moves(), vom neuesten Zug zum ältesten.

    :param wanted: Ableitung des Fehlers nach den Notizen [Züge + 1, Größe].
    :param grads: Nimmt die Ableitungen nach den Gewichten auf: Eingaben, ihre Schwellen, Gedächtnis, seine Schwellen.
    """
    size = notes.shape[1]
    d, a, b = np.zeros(size, np.float32), np.empty(3 * size, np.float32), np.empty(3 * size, np.float32)
    places, values = np.empty(6, np.int64), np.empty(6, np.float32)
    for t in range(count - 1, -1, -1):
        for k in range(size):
            reset, keep, new = gates[t, k], gates[t, size + k], gates[t, 2 * size + k]
            error = d[k] + wanted[t + 1, k]
            a[2 * size + k] = error * (ONE - keep) * (ONE - new * new)
            a[size + k] = b[size + k] = error * (notes[t, k] - new) * keep * (ONE - keep)
            a[k] = b[k] = a[2 * size + k] * sums[t, k] * reset * (ONE - reset)
            b[2 * size + k] = a[2 * size + k] * reset
            d[k] = error * keep
        for i in range(_write_move(x, count - 1 - t, places, values)):
            add_row(grads[0][places[i]], a.reshape(1, -1), 0, values[i])
        for k in range(size):
            total, row, out, note = np.float32(0), memory[k], grads[2][k], notes[t, k]
            for j in range(3 * size):
                total += row[j] * b[j]
                out[j] += note * b[j]
            d[k] += total
        grads[1][:] += a
        grads[3][:] += b


@njit(cache=True, parallel=True)
def _forward(xs, weights, notes, gates, sums, parts):
    """read_moves() für viele Zeilen."""
    for part in prange(parts):
        for i in range(part, len(xs), parts):
            read_moves(xs[i], *weights, notes[i], gates[i], sums[i])


@njit(cache=True, parallel=True)
def _backward(xs, memory, notes, gates, sums, wanted, parts):
    """_learn_moves() für viele Zeilen; gibt die Ableitungen je Teil zurück."""
    size = notes.shape[2]
    a, b = np.zeros((parts, MOVE, 3 * size), np.float32), np.zeros((parts, 3 * size), np.float32)
    c, d = np.zeros((parts, size, 3 * size), np.float32), np.zeros((parts, 3 * size), np.float32)
    for part in prange(parts):
        for i in range(part, len(xs), parts):
            _learn_moves(xs[i], count_moves(xs[i]), memory, notes[i], gates[i], sums[i], wanted[i], (a[part], b[part], c[part], d[part]))
    return a, b, c, d


class ReadMoves(torch.autograd.Function):
    """Notizen nach jedem Zug für viele Zeilen, mit Ableitung für das Lernen."""

    @staticmethod
    def forward(ctx, xs, inputs, input_bias, memory, memory_bias):
        """
        :param xs: Merkmale [Zeilen, FEATURES].
        :return: Notizen [Zeilen, Züge + 1, Größe], Platz 0 = vor dem ersten Zug.
        """
        xs, size = xs.numpy(), len(memory)
        weights = tuple(np.ascontiguousarray(w.detach().numpy()) for w in (inputs, input_bias, memory, memory_bias))
        count = int((xs[:, INPUTS::2] > 0).sum(1).max()) if len(xs) else 0
        notes = np.zeros((len(xs), count + 1, size), np.float32)
        gates, sums = np.empty((len(xs), count, 3 * size), np.float32), np.empty((len(xs), count, size), np.float32)
        _forward(xs, weights, notes, gates, sums, get_num_threads())
        ctx.kept = xs, weights[2], notes, gates, sums
        return torch.from_numpy(notes)

    @staticmethod
    def backward(ctx, wanted):
        """Ableitungen nach den vier Gewichten."""
        parts = _backward(*ctx.kept, np.ascontiguousarray(wanted.numpy()), get_num_threads())
        return None, *(torch.from_numpy(part.sum(0)) for part in parts)
