"""
heuristik-agent: spielt nach festen Regeln und schätzt grob, ob eine Kombination überstochen wird.

Entscheidet genauso wie der Agent in PHP (public/api/lib/agent.php und chances.php), geprüft mit test_engine.py. Er bleibt
unverändert, denn er ist im Training der feste Maßstab und heißt dort kurz H1.
"""

import numpy as np
from numba import njit

from lib.engine import (ALL_CARDS, ANNOUNCED, BOMB, CARDS, CARD_RANKS, DOG, DRAGON, DRAGON_CARD, FINISHED, FULLHOUSE,
                        GIVEN, HANDS, LENGTH, MAHJONG, OWNER, PAIR, PASS, PHASE, PHOENIX, PLAY, PLAYED_BY, RANK,
                        RANK_MASKS, SCHUPF, SINGLE, STAIR, STREET, TAKE, TRICK_POINTS, TRIPLE, TURN, TYPE, bit,
                        build_combinations, count_cards, has_bomb, is_playable, is_round_decided, mark_playable,
                        pick_card)

MAX_PARTITIONS = 2000
"""So viele Zerlegungen der Hand werden höchstens angesehen."""

MANY_POINTS = 40
"""Ab so vielen Punkten lohnt sich der Stich besonders."""


@njit(cache=True)
def _count_runs(plain, extra, has_extra, length, is_street, result):
    """Zahl der Folgen einer Länge je höchstem Rang (count_runs() in PHP)."""
    for top in range(length, 15):
        without, with_phoenix = 1, 0
        for rank in range(top, top - length, -1):
            allowed = has_extra and (not is_street or top == 14 or rank > top - length + 1)
            with_phoenix = with_phoenix * plain[rank] + (without * extra[rank] if allowed else 0)
            without *= plain[rank]
        result[top] = without + with_phoenix


@njit(cache=True)
def count_combinations(cards):
    """
    Zahl der Kombinationen, die sich mit den Karten bilden lassen.

    :return: Array [Typ, Länge, Rang].
    """
    result = np.zeros((7, 15, 17), np.int64)
    singles = result[SINGLE, 1]
    for r in range(17):
        singles[r] = count_cards(cards & RANK_MASKS[r])
    phoenix = singles[16]
    normal, pairs, triples = np.zeros(15, np.int64), np.zeros(15, np.int64), np.zeros(15, np.int64)
    for r in range(2, 15):
        k = singles[r]
        normal[r], pairs[r], triples[r] = k, k * (k - 1) // 2, 4 if k == 4 else 1 if k == 3 else 0
        result[PAIR, 2, r] = pairs[r] + (k if phoenix else 0)
        result[TRIPLE, 3, r] = triples[r] + (pairs[r] if phoenix else 0)
        result[BOMB, 4, r] = k == 4
    sum_pairs, sum_normal, lower = pairs.sum(), normal.sum(), 0
    for r in range(2, 15):
        result[FULLHOUSE, 5, r] = triples[r] * (sum_pairs - pairs[r])
        if phoenix:
            result[FULLHOUSE, 5, r] += triples[r] * (sum_normal - normal[r]) + pairs[r] * lower
            lower += pairs[r]
    for suit in range(4):
        run = 0
        for r in range(2, 15):
            run = run + 1 if cards & bit(2 + 4 * (r - 2) + suit) else 0
            for length in range(5, run + 1):
                result[BOMB, length, r] += 1
    for k in range(2, 8):
        _count_runs(pairs, normal, phoenix > 0, k, False, result[STAIR, 2 * k])
    ones = np.ones(15, np.int64)
    ones[:2] = 0
    normal[1] = singles[1]
    for k in range(5, 15):
        _count_runs(normal, ones, phoenix > 0, k, True, result[STREET, k])
    return result


@njit(cache=True)
def add_chances(work, n, s, player):
    """Schätzwerte [lo, hi] je Kombination in work[4]; siehe chances.php."""
    out, values = work[0], work[4]
    played = s[PLAYED_BY] | s[PLAYED_BY + 1] | s[PLAYED_BY + 2] | s[PLAYED_BY + 3]
    hidden = ALL_CARDS & ~played & ~s[HANDS + player]
    size = count_cards(hidden)
    holding = np.zeros(15)
    for p in range(4):
        if p != player:
            count, chance = count_cards(s[HANDS + p]), 1.0
            for k in range(1, min(count, 14) + 1):
                chance *= (count - k + 1) / (size - k + 1)
                holding[k] += chance
    possible = count_combinations(hidden)
    trick_rank = s[RANK] // 2 if s[TYPE] != PASS else 0

    total = np.zeros((7, 15), np.int64)
    held_all, all_all, held_bombs, bombs = 0.0, 0, 0.0, 0
    for kind in (SINGLE, PAIR, TRIPLE, STAIR, FULLHOUSE, STREET, BOMB):
        part = 0.0
        for length in range(1, 15):
            total[kind, length] = possible[kind, length].sum()
            part += total[kind, length] * holding[length]
            all_all += total[kind, length]
        held_all += part
        if kind == BOMB:
            held_bombs, bombs = part, total[kind].sum()

    for i in range(n):
        cards, kind, length, rank = out[i, 0], out[i, 1], out[i, 2], out[i, 3] // 2
        ranks, chance = possible[kind, length], holding[length]
        if kind == BOMB:
            whole = all_all
            hi = 0.0
            for other in range(length + 1, 15):
                hi += total[BOMB, other] * holding[other]
            hi = hi + ranks[rank + 1:].sum() * chance
            lo = held_all - hi - ranks[rank] * chance
        elif cards == DOG:
            whole = total[kind, length]
            lo, hi = 0.0, whole * chance
        elif cards == PHOENIX:
            higher = ranks[trick_rank + 1:15].sum()
            whole = total[kind, length] - ranks[0] + bombs + higher
            lo = ranks[1:15].sum() * chance
            hi = (higher + ranks[15]) * chance + held_bombs
        else:
            whole = total[kind, length] - ranks[0] + bombs
            lo = ranks[1:rank].sum() * chance
            hi = ranks[rank + 1:].sum() * chance
            if cards == DRAGON_CARD:
                lo, hi = lo + hi, 0.0
            hi += held_bombs
        values[i, 0] = lo / whole if whole else 0.0
        values[i, 1] = hi / whole if whole else 0.0


@njit(cache=True)
def _quality(work, chosen, length):
    """Güte einer Partition (partition_quality() in PHP)."""
    values, marks = work[4], work[5]
    sum_lo, sum_hi, max_hi, min_lo, playable = 0.0, 0.0, -1.0, 2.0, False
    for k in range(length):
        i = chosen[k]
        sum_lo += values[i, 0]
        sum_hi += values[i, 1]
        max_hi = max(max_hi, values[i, 1])
        if marks[i]:
            playable, min_lo = True, min(min_lo, values[i, 0])
    count_lo, count_hi = length, length - 1
    if playable:
        sum_lo -= min_lo
        count_lo -= 1
    sum_hi -= max_hi
    return (sum_lo / count_lo if count_lo else 1.0) - (sum_hi / count_hi if count_hi else 0.0)


@njit(cache=True)
def search_partitions(work, n, rated, best):
    """
    Geht die ersten MAX_PARTITIONS Zerlegungen der Hand durch und sucht die kürzeste.

    :param rated: Nur Zerlegungen mit einer spielbaren Kombination, bei gleicher Länge zählt die Güte.
    :param best: Nimmt die Nummern der Kombinationen der besten Zerlegung auf.
    :return: Länge der besten Zerlegung, 0 = keine passende.
    """
    out, candidates, marks = work[0], work[3], work[5]
    sizes, positions, chosen = np.zeros(16, np.int64), np.zeros(16, np.int64), np.zeros(16, np.int64)
    best_length, best_quality, found, depth = 0, 0.0, 0, 0
    for i in range(n):
        candidates[0, i] = i
    sizes[0] = n
    while depth >= 0:
        if positions[depth] >= sizes[depth]:
            depth -= 1
            continue
        if found >= MAX_PARTITIONS:
            break
        index = candidates[depth, positions[depth]]
        chosen[depth] = index
        cards, count = out[index, 0], 0
        for k in range(positions[depth] + 1, sizes[depth]):
            other = candidates[depth, k]
            if not cards & out[other, 0]:
                candidates[depth + 1, count] = other
                count += 1
        # Nach einer Einzelkarte kommen nur noch Einzelkarten; ohne sie bliebe die Hand unvollständig.
        positions[depth] = sizes[depth] if out[index, 1] == SINGLE else positions[depth] + 1
        if count:
            depth += 1
            sizes[depth], positions[depth] = count, 0
            continue
        found += 1
        length = depth + 1
        if best_length and length > best_length:
            continue
        quality = 0.0
        if rated:
            usable = False
            for k in range(length):
                usable |= marks[chosen[k]]
            if not usable:
                continue
            quality = _quality(work, chosen, length)
        if not best_length or length < best_length or quality > best_quality:
            best_length, best_quality = length, quality
            best[:length] = chosen[:length]
    return best_length


@njit(cache=True)
def first_chance(work, s, player):
    """Chance, als Erster fertig zu werden, vor der ersten eigenen Karte (first_chance() in PHP)."""
    hand = s[HANDS + player]
    n = build_combinations(work, hand)
    length = search_partitions(work, n, False, np.zeros(16, np.int64))
    kings, aces = count_cards(hand & RANK_MASKS[13]), count_cards(hand & RANK_MASKS[14])
    dog, mahjong = hand & DOG != 0, hand & MAHJONG != 0
    dragon, phoenix = hand & DRAGON_CARD != 0, hand & PHOENIX != 0
    bomb = work[0][0, 1] == BOMB
    if s[PHASE] == SCHUPF:
        x = (-1.263 - 0.046 * length - 0.114 * dog - 0.162 * mahjong + 0.127 * kings + 0.25 * aces + 0.676 * dragon
             + 0.804 * phoenix + 0.751 * bomb)
    else:
        x = (0.808 - 0.539 * length - 0.705 * dog - 0.206 * mahjong + 0.2 * kings + 0.397 * aces + 1.418 * dragon
             + 0.525 * phoenix + 0.394 * bomb + (0.463 if s[TYPE] == PASS else 0.0))
    return 1 / (1 + np.exp(-x))


@njit(cache=True)
def decide_grand(work, s, player):
    """Großes Tichu?"""
    return s[ANNOUNCED:ANNOUNCED + 4].sum() == 0 and first_chance(work, s, player) >= 0.5


@njit(cache=True)
def decide_tichu(work, s, player):
    """Kleines Tichu, wenn der Spieler am Zug ist?"""
    return (s[FINISHED] == 0 and count_cards(s[HANDS + player]) == 14 and s[ANNOUNCED:ANNOUNCED + 4].sum() == 0
            and first_chance(work, s, player) >= 0.6)


@njit(cache=True)
def _up_to(cards, rank):
    """Karten bis zu einem Rang, ersatzweise bis zum niedrigsten vorhandenen."""
    result = np.int64(0)
    for r in range(17):
        if r <= rank or not result:
            result |= cards & RANK_MASKS[r]
    return result


@njit(cache=True)
def _from(cards, rank):
    """Karten ab einem Rang, ersatzweise ab dem höchsten vorhandenen."""
    result = np.int64(0)
    for r in range(16, -1, -1):
        if r >= rank or not result:
            result |= cards & RANK_MASKS[r]
    return result


@njit(cache=True)
def schupf_candidates(work, s, player, offset, chosen):
    """Karten, die zum Schupfen infrage kommen (schupf_candidates() in PHP)."""
    hand = s[HANDS + player]
    own, partner = s[ANNOUNCED + player], s[ANNOUNCED + (player + 2) % 4]
    rest = hand & ~chosen
    normal = rest & ~(DOG | MAHJONG | DRAGON_CARD | PHOENIX)
    top = PHOENIX if hand & PHOENIX else DRAGON_CARD if hand & DRAGON_CARD else np.int64(0)
    for s_ in range(3, -1, -1):
        if not top and hand & bit(50 + s_):
            top = bit(50 + s_)
    if offset == 2 and own == partner:
        candidates = hand
    elif offset == 2 and partner > own:
        candidates = top if top else _from(normal, 11)
    else:
        gets_dog = offset == 2 or (not partner and (offset == 3 or s[ANNOUNCED + (player + offset) % 4] > 0))
        candidates = DOG if gets_dog and rest & DOG else _up_to(normal, 10)
    n = build_combinations(work, hand)
    out = work[0]
    for i in range(n):
        size = count_cards(candidates)
        if size == 1 or (out[i, 1] == SINGLE and out[i, 3] < 30):
            break
        if size > out[i, 2]:
            candidates &= ~out[i, 0]
    return candidates


@njit(cache=True)
def highest_card(cards):
    """Die höchste Karte (Nummer) einer Menge."""
    for card in range(55, -1, -1):
        if cards & bit(card):
            return card
    return -1


@njit(cache=True)
def decide_schupf(work, s, player):
    """Karten zum Schupfen [an rechts, an Partner, an links]."""
    partner = highest_card(schupf_candidates(work, s, player, 2, np.int64(0)))
    right = pick_card(schupf_candidates(work, s, player, 1, bit(partner)))
    left = pick_card(schupf_candidates(work, s, player, 3, bit(partner) | bit(right)))
    return right, partner, left


@njit(cache=True)
def has_highest_tichu(s, player):
    """Ob der Spieler als Einziger am höchsten angesagt hat und noch niemand fertig ist."""
    if s[FINISHED]:
        return False
    for p in range(4):
        if p != player and s[ANNOUNCED + p] >= s[ANNOUNCED + player]:
            return False
    return True


@njit(cache=True)
def is_bomb_worth_it(s, player, can_finish):
    """Ob sich eine Bombe lohnt (is_bomb_worth_it() in PHP)."""
    if can_finish:
        return not has_highest_tichu(s, (player + 2) % 4)
    if s[TYPE] == PASS:
        return False
    is_opponent = (s[OWNER] - player) % 2 != 0
    goes_to_opponent = is_opponent != (s[CARDS] == DRAGON_CARD)
    return ((goes_to_opponent and s[TRICK_POINTS] >= MANY_POINTS)
            or (is_opponent and s[TURN] != player and count_cards(s[HANDS + s[OWNER]]) < 6))


@njit(cache=True)
def decide_bomb(work, s, player):
    """
    Bombe außer der Reihe.

    :return: Karten, Länge, Rang; Karten 0 = keine.
    """
    nothing = (np.int64(0), np.int64(0), np.int64(0))
    hand = s[HANDS + player]
    if s[TYPE] == PASS or s[PHASE] not in (PLAY, TAKE, DRAGON) or is_round_decided(s) or not has_bomb(hand):
        return nothing
    n = build_combinations(work, hand)
    bombs = work[0][:n].copy()
    for i in range(n):
        if bombs[i, 1] != BOMB:
            break
        if not is_playable(s, bombs[i, 0], BOMB, bombs[i, 2], bombs[i, 3]):
            continue
        rest = hand & ~bombs[i, 0]
        can_finish = not rest
        if rest:
            size = count_cards(rest)
            for k in range(build_combinations(work, rest)):
                can_finish |= work[0][k, 2] == size
        if is_bomb_worth_it(s, player, can_finish):
            return bombs[i, 0], bombs[i, 2], bombs[i, 3]
    return nothing


OPEN = -2
"""Ergebnis von simple_play(), wenn die Kombinationen erst bewertet werden müssen."""


@njit(cache=True)
def simple_play(work, s, player):
    """
    Züge, für die man die Chancen nicht braucht: einzige Möglichkeit, letzte Kombination, Partner lassen, Hund.

    :return: Zahl der Kombinationen in work[0], ob gepasst werden darf, und die Nummer der gewählten Kombination (-1 = passen,
             OPEN = noch offen).
    """
    n = build_combinations(work, s[HANDS + player])
    out, marks = work[0], work[5]
    count, can_pass = mark_playable(work, n, s)
    if count + can_pass == 1:
        return n, can_pass, -1 if can_pass else np.argmax(marks[:n])
    size = count_cards(s[HANDS + player])
    partner, right = (player + 2) % 4, (player + 1) % 4
    right_can_finish = s[TYPE] != PASS and count_cards(s[HANDS + right]) == s[LENGTH]
    for i in range(n):
        if marks[i] and out[i, 2] == size:
            return n, can_pass, -1 if has_highest_tichu(s, partner) and not right_can_finish and can_pass else i
    if (can_pass and s[OWNER] == partner and s[HANDS + partner] and not right_can_finish
            and not has_highest_tichu(s, player)):
        return n, can_pass, -1
    for i in range(n):
        if marks[i] and out[i, 0] == DOG:
            return n, can_pass, i
    return n, can_pass, OPEN


@njit(cache=True)
def rated_play(work, n, can_pass, s, player):
    """
    Zug nach den Werten [lo, hi] je Kombination in work[4]: Zerlegt die Hand und spielt daraus, was man sonst schlecht loswird.

    :return: Nummer der Kombination in work[0], -1 = passen.
    """
    out, values, marks = work[0], work[4], work[5]
    partition = np.zeros(16, np.int64)
    length = search_partitions(work, n, True, partition)
    if not length:
        # Alle passenden lagen jenseits von MAX_PARTITIONS: je Zug eine Zerlegung, der Rest sind Einzelkarten.
        trial, best_quality = np.zeros(16, np.int64), 0.0
        for i in range(n):
            if marks[i]:
                trial[0], k = i, 1
                for j in range(n):
                    if out[j, 1] == SINGLE and not out[j, 0] & out[i, 0]:
                        trial[k] = j
                        k += 1
                quality = _quality(work, trial, k)
                if not length or k < length or (k == length and quality > best_quality):
                    length, best_quality = k, quality
                    partition[:] = trial

    choices, m = np.zeros(16, np.int64), 0
    for k in range(length):
        if marks[partition[k]]:
            choices[m] = partition[k]
            m += 1
    for i in range(n):
        if out[i, 1] != BOMB:
            break
        if marks[i] and is_bomb_worth_it(s, player, length <= 2):
            return i
        others = 0
        for k in range(m):
            others += not out[choices[k], 0] & out[i, 0]
        if others:
            kept = 0
            for k in range(m):
                if not out[choices[k], 0] & out[i, 0]:
                    choices[kept] = choices[k]
                    kept += 1
            m = kept
        elif can_pass:
            return -1

    weight = max(0.0, min(1.0, s[TRICK_POINTS] / MANY_POINTS))
    best, best_value = -1, 0.0
    for k in range(m):
        i = choices[k]
        w = -weight if out[i, 0] == DRAGON_CARD else weight
        value = -(values[i, 0] * (1 - w) + values[i, 1] * w)
        if best < 0 or value > best_value:
            best, best_value = i, value
    return best


@njit(cache=True)
def play(work, s, player):
    """
    Wählt den Zug.

    :return: Nummer der Kombination in work[0], -1 = passen.
    """
    n, can_pass, index = simple_play(work, s, player)
    if index != OPEN:
        return index
    add_chances(work, n, s, player)
    return rated_play(work, n, can_pass, s, player)


@njit(cache=True)
def wish_candidates(s, player):
    """Ränge für den Wunsch als Bitmuster (Bit = Rang)."""
    to_right, to_partner = s[GIVEN + 3 * player], s[GIVEN + 3 * player + 1]
    ranks = 0
    if s[TYPE] == STREET:
        for r in range(max(11, s[RANK] // 2 + 1), 15):
            ranks |= 1 << r
    else:
        known = s[HANDS + player] | bit(to_partner)
        for p in range(4):
            known |= s[PLAYED_BY + p]
        for r in range(2, 15):
            if not known & RANK_MASKS[r]:
                ranks |= 1 << r
    if not ranks:
        ranks = (1 << 15) - 4
    favorite = 1 << CARD_RANKS[to_right]
    return favorite if ranks & favorite else ranks


@njit(cache=True)
def decide_wish(s, player):
    """Wunsch."""
    ranks = wish_candidates(s, player)
    while True:
        r = np.random.randint(2, 15)
        if ranks >> r & 1:
            return r


@njit(cache=True)
def decide_dragon(s, player):
    """Gegner, der den Stich mit dem Drachen bekommt."""
    right, left = (player + 1) % 4, (player + 3) % 4
    a, b = count_cards(s[HANDS + right]), count_cards(s[HANDS + left])
    if a == b:
        return right if np.random.randint(0, 2) else left
    return right if a > b else left
