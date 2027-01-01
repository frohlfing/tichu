"""
Spielregeln für das Training, mit Numba in Maschinencode übersetzt.

Nachbau von public/api/lib/{combinations,game}.php mit derselben Reihenfolge der Kombinationen (geprüft mit test_engine.py).
Wie die Agenten entscheiden, steht in agents/.

Karten sind die Nummern 0 bis 55 in der Reihenfolge von CARD_RANKS (Hund, Mah Jong, S2, B2, ... RA, Drache, Phönix).
Kartenmengen sind Bitmuster (int64). Ränge von Kombinationen sind verdoppelt, weil der Phönix einen halben mehr zählt.

Der Spielstand ist ein int64-Array mit den Feldern unten.
"""

import numpy as np
from numba import njit

# Phasen
SCHUPF, PLAY, WISH, TAKE, DRAGON, OVER = range(6)
# Typen in der Reihenfolge der Kombinationen
BOMB, STREET, FULLHOUSE, STAIR, TRIPLE, PAIR, SINGLE, PASS = range(8)

# Felder des Spielstands; bei mehreren Einträgen steht hier der erste
PHASE, TURN, HANDS, STOCK, ANNOUNCED = 0, 1, 2, 6, 10
GIVEN = 14                                   # 4 x 3 Karten [an rechts, an Partner, an links], -1 = noch nicht
OWNER, TYPE, LENGTH, RANK, CARDS = 26, 27, 28, 29, 30   # oberste Kombination im Stich, TYPE = PASS ohne Stich
TRICK_POINTS, WISHED, POINTS = 31, 32, 33
FINISHED, ORDER = 37, 38                     # Zahl der fertigen Spieler, dann die ersten drei
PLAYED_BY, PASSED = 41, 45                   # gespielte Karten je Spieler; hat auf die oberste Kombination gepasst
SCORE = 49                                   # Ergebnis der Runde: Team 0, Team 1
LOWEST = 51                                  # 4 x 8 Ränge (nicht verdoppelt): das Niedrigste, worauf jeder gepasst hat, 0 = nichts;
                                             # Einzelkarte vom Partner, vom Gegner, Paar vom Partner, vom Gegner, Drilling, Straße, Treppe, Full House
WITHOUT = 83                                 # je Spieler der gewünschte Rang, wenn er ihn nicht haben kann, sonst 0
MOVES, MOVE_COUNT = 87, 100                  # die Züge der Runde, der neueste zuerst, siehe _log_move(); 0 = keiner
TOTAL = 187                                  # Stand der Partie vor der Runde: Team 0, Team 1
SIZE = 189

CARD_RANKS = np.array([0, 1] + [r for r in range(2, 15) for _ in range(4)] + [15, 16], np.int64)
CARD_POINTS = np.array([{5: 5, 10: 10, 13: 10, 15: 25, 16: -25}.get(int(r), 0) for r in CARD_RANKS], np.int64)
DOG, MAHJONG, DRAGON_CARD, PHOENIX = (np.int64(1) << np.int64(i) for i in (0, 1, 54, 55))
ALL_CARDS = np.int64((1 << 56) - 1)
RANK_MASKS = np.array([sum(1 << i for i in range(56) if CARD_RANKS[i] == r) for r in range(17)], np.int64)
SUIT_MASKS = np.array([sum(1 << i for i in range(2 + s, 54, 4)) for s in range(4)], np.int64)

MAX_COMBINATIONS = 8192


@njit(cache=True, inline="always")
def bit(card):
    """Bitmuster einer Karte."""
    return np.int64(1) << np.int64(card)


@njit(cache=True)
def count_cards(cards):
    """Zahl der Karten einer Menge."""
    x = cards - ((cards >> 1) & 0x5555555555555555)
    x = (x & 0x3333333333333333) + ((x >> 2) & 0x3333333333333333)
    x = (x + (x >> 4)) & 0x0F0F0F0F0F0F0F0F
    x += x >> 8
    x += x >> 16
    x += x >> 32
    return x & 0x7F


@njit(cache=True)
def card_points(cards):
    """Punkte der Karten."""
    result = 0
    for r, points in ((5, 5), (10, 10), (13, 10)):
        result += points * count_cards(cards & RANK_MASKS[r])
    if cards & DRAGON_CARD:
        result += 25
    if cards & PHOENIX:
        result -= 25
    return result


@njit(cache=True)
def has_bomb(hand):
    """Ob eine Bombe auf der Hand ist (Vorprüfung, spart das Bilden der Kombinationen)."""
    for r in range(2, 15):
        if hand & RANK_MASKS[r] == RANK_MASKS[r]:
            return True
    for s in range(4):
        x = (hand & SUIT_MASKS[s]) >> s
        if x & (x >> 4) & (x >> 8) & (x >> 12) & (x >> 16):
            return True
    return False


@njit(cache=True)
def best_flush(cards):
    """Längste, bei gleicher Länge höchste Farbbombe als 16 x Länge + höchster Rang; 0 = keine."""
    best = 0
    for s in range(4):
        run = 0
        for r in range(2, 15):
            run = run + 1 if cards & bit(2 + 4 * (r - 2) + s) else 0
            if run >= 5:
                best = max(best, 16 * run + r)
    return best


@njit(cache=True)
def new_workspace():
    """Speicher für build_combinations() und die Partitionen; einer je Thread, wird wiederverwendet."""
    return (np.empty((MAX_COMBINATIONS, 4), np.int64), np.empty((4, MAX_COMBINATIONS), np.int64),
            np.empty((MAX_COMBINATIONS, 3), np.int64), np.empty((16, MAX_COMBINATIONS), np.int64),
            np.empty((MAX_COMBINATIONS, 2), np.float64), np.empty(MAX_COMBINATIONS, np.bool_))


@njit(cache=True)
def _runs(work, n, plain, plain_n, extra, extra_n, minimum, is_street):
    """Hängt Straßen (samt Farbbomben, vorneweg) oder Treppen an; siehe build_runs() in PHP."""
    out, buffers, found, _, _, _ = work
    size = 1 if is_street else 2
    counts = np.zeros((2, 15, 15), np.int64)
    m = 0
    for top in range(14, minimum - 1, -1):
        now, now_ph, nxt, nxt_ph = buffers[0], buffers[1], buffers[2], buffers[3]
        now[0] = 0
        a, b = 1, 0
        for rank in range(top, 0, -1):
            c = 0
            for i in range(b):
                for k in range(plain_n[rank]):
                    nxt_ph[c] = now_ph[i] | plain[rank, k]
                    c += 1
            inner = c
            for i in range(a):
                for k in range(extra_n[rank]):
                    nxt_ph[c] = now[i] | extra[rank, k]
                    c += 1
            d = 0
            for i in range(a):
                for k in range(plain_n[rank]):
                    nxt[d] = now[i] | plain[rank, k]
                    d += 1
            now, nxt, now_ph, nxt_ph = nxt, now, nxt_ph, now_ph
            a, b = d, c
            if not a and not b:
                break
            length = top - rank + 1
            if length >= minimum:
                # Straße mit dem Phönix ganz unten: Er gehört nach vorn, außer vorn liegt schon das As.
                end = inner if is_street and top < 14 else b
                for i in range(a + end):
                    cards = now[i] if i < a else now_ph[i - a]
                    kind = 1
                    if is_street:
                        for s in range(4):
                            if cards & SUIT_MASKS[s] == cards:
                                kind = 0
                    found[m, 0], found[m, 1], found[m, 2] = cards, length, top * 2 + kind
                    counts[kind, length, top] += 1
                    m += 1
    # Einsortieren: Farbbomben zuerst, dann die längsten, dann die ranghöchsten
    position = n
    for kind in range(2):
        for length in range(14, 0, -1):
            for top in range(14, 0, -1):
                step = counts[kind, length, top]
                counts[kind, length, top] = position
                position += step
    for i in range(m):
        kind, top, length = found[i, 2] & 1, found[i, 2] >> 1, found[i, 1]
        p = counts[kind, length, top]
        counts[kind, length, top] += 1
        out[p, 0] = found[i, 0]
        out[p, 1] = (STREET if kind else BOMB) if is_street else STAIR
        out[p, 2] = length * size
        out[p, 3] = 2 * top
    return position


@njit(cache=True)
def build_combinations(work, hand):
    """
    Bildet alle Kombinationen der Hand in work[0]: Zeilen [Karten, Typ, Länge, Rang x 2], Reihenfolge wie in PHP.

    :return: Anzahl.
    """
    out = work[0]
    has_phoenix = hand & PHOENIX != 0
    singles, pairs, triples = np.zeros((15, 4), np.int64), np.zeros((15, 6), np.int64), np.zeros((15, 4), np.int64)
    ph_singles, ph_pairs = np.zeros((15, 1), np.int64), np.zeros((15, 4), np.int64)
    n1, n2, n3 = np.zeros(15, np.int64), np.zeros(15, np.int64), np.zeros(15, np.int64)
    p1, p2 = np.zeros(15, np.int64), np.zeros(15, np.int64)
    if hand & MAHJONG:
        singles[1, 0], n1[1] = MAHJONG, 1
    for rank in range(2, 15):
        for s in range(3, -1, -1):
            card = bit(2 + 4 * (rank - 2) + s)
            if hand & card:
                singles[rank, n1[rank]] = card
                n1[rank] += 1
        k = n1[rank]
        for i in range(k):
            for j in range(i + 1, k):
                pairs[rank, n2[rank]] = singles[rank, i] | singles[rank, j]
                n2[rank] += 1
                for h in range(j + 1, k):
                    triples[rank, n3[rank]] = singles[rank, i] | singles[rank, j] | singles[rank, h]
                    n3[rank] += 1
        if has_phoenix:
            ph_singles[rank, 0], p1[rank] = PHOENIX, 1
            for i in range(k):
                ph_pairs[rank, i] = singles[rank, i] | PHOENIX
            p2[rank] = k

    # Straßen (mit Farbbomben vorneweg), danach die Vierer dazwischenschieben
    end = _runs(work, 0, singles, n1, ph_singles, p1, 5, True)
    flushes = 0
    while flushes < end and out[flushes, 1] == BOMB:
        flushes += 1
    fours = 0
    for rank in range(2, 15):
        fours += n1[rank] == 4
    if fours:
        for i in range(end - 1, flushes - 1, -1):
            out[i + fours] = out[i]
        n = flushes
        for rank in range(14, 1, -1):
            if n1[rank] == 4:
                out[n, 0], out[n, 1], out[n, 2], out[n, 3] = RANK_MASKS[rank], BOMB, 4, 2 * rank
                n += 1
    n = end + fours

    for rank in range(14, 1, -1):
        if not n2[rank]:
            continue
        for low in range(14, 1, -1):
            if rank == low or not n1[low]:
                continue
            for group in range(3):
                if group == 2 and not (has_phoenix and rank > low):
                    continue
                for i in range(n3[rank] if group < 2 else n2[rank]):
                    three = triples[rank, i] if group < 2 else pairs[rank, i] | PHOENIX
                    for j in range(p2[low] if group == 1 else n2[low]):
                        out[n, 0] = three | (ph_pairs[low, j] if group == 1 else pairs[low, j])
                        out[n, 1], out[n, 2], out[n, 3] = FULLHOUSE, 5, 2 * rank
                        n += 1

    n = _runs(work, n, pairs, n2, ph_pairs, p2, 2, False)

    for kind in (TRIPLE, PAIR):
        for rank in range(14, 1, -1):
            plain, count = (triples, n3[rank]) if kind == TRIPLE else (pairs, n2[rank])
            for i in range(count):
                out[n, 0], out[n, 1], out[n, 2], out[n, 3] = plain[rank, i], kind, 7 - kind, 2 * rank
                n += 1
            if has_phoenix:
                for i in range(n2[rank] if kind == TRIPLE else n1[rank]):
                    cards = (pairs[rank, i] if kind == TRIPLE else singles[rank, i]) | PHOENIX
                    out[n, 0], out[n, 1], out[n, 2], out[n, 3] = cards, kind, 7 - kind, 2 * rank
                    n += 1
    for card in range(55, -1, -1):
        if hand & bit(card):
            out[n, 0], out[n, 1], out[n, 2], out[n, 3] = bit(card), SINGLE, 1, 2 * CARD_RANKS[card]
            n += 1
    return n


@njit(cache=True)
def played_rank(s, cards, rank):
    """Rang (x 2) beim Ausspielen: Der einzelne Phönix zählt einen halben mehr als der Stich."""
    if cards == PHOENIX:
        return s[RANK] + 1 if s[TYPE] != PASS else 3
    return rank


@njit(cache=True)
def is_playable(s, cards, kind, length, rank):
    """Ob die Kombination den Stich schlägt, ohne Rücksicht auf den Wunsch."""
    if s[TYPE] == PASS:
        return True
    if cards == PHOENIX and s[CARDS] == DRAGON_CARD:
        return False
    if kind != s[TYPE]:
        return kind == BOMB
    if length != s[LENGTH]:
        return kind == BOMB and length > s[LENGTH]
    return played_rank(s, cards, rank) > s[RANK]


@njit(cache=True)
def mark_playable(work, n, s):
    """
    Vermerkt in work[5], welche Kombinationen der Spieler am Zug spielen darf.

    :return: Anzahl der spielbaren, und ob gepasst werden darf.
    """
    out, marks = work[0], work[5]
    wish = RANK_MASKS[s[WISHED]] if s[WISHED] else np.int64(0)
    count, fulfills = 0, False
    for i in range(n):
        marks[i] = is_playable(s, out[i, 0], out[i, 1], out[i, 2], out[i, 3])
        count += marks[i]
        fulfills |= marks[i] and out[i, 0] & wish != 0
    if fulfills:
        count = 0
        for i in range(n):
            marks[i] = marks[i] and (out[i, 1] == BOMB or out[i, 0] & wish != 0)
            count += marks[i]
        return count, False
    return count, s[TYPE] != PASS


# --- Spielablauf ------------------------------------------------------------------------------------------------------

@njit(cache=True)
def start_round(s, deck):
    """Teilt aus: je Spieler 14 Karten hintereinander, die ersten acht sofort. Der Stand der Partie bleibt."""
    s[:TOTAL] = 0
    s[TURN] = -1
    s[GIVEN:GIVEN + 12] = -1
    s[TYPE] = PASS
    s[ORDER:ORDER + 3] = -1
    for i in range(56):
        s[(HANDS if i % 14 < 8 else STOCK) + i // 14] |= bit(deck[i])


@njit(cache=True)
def decide_grand(s, player, announce):
    """Großes Tichu oder nicht; danach gibt es die restlichen Karten."""
    if announce:
        s[ANNOUNCED + player] = 2
    s[HANDS + player] |= s[STOCK + player]
    s[STOCK + player] = 0


@njit(cache=True)
def give_cards(s, player, right, partner, left):
    """Schupfen; haben alle abgegeben, wird getauscht, und der Mah Jong beginnt."""
    for i, card in enumerate((right, partner, left)):
        s[GIVEN + 3 * player + i] = card
        s[HANDS + player] &= ~bit(card)
    for p in range(4):
        if s[GIVEN + 3 * p] < 0:
            return
    for p in range(4):
        for i in range(3):
            s[HANDS + (p + 1 + i) % 4] |= bit(s[GIVEN + 3 * p + i])
    s[PHASE] = PLAY
    for p in range(4):
        if s[HANDS + p] & MAHJONG:
            s[TURN] = p


@njit(cache=True)
def is_double_victory(s):
    """Ob beide Spieler eines Teams als Erste fertig wurden."""
    return s[FINISHED] == 2 and (s[ORDER] + 2) % 4 == s[ORDER + 1]


@njit(cache=True)
def is_round_decided(s):
    """Ob die Runde gelaufen ist."""
    return s[FINISHED] == 3 or is_double_victory(s)


@njit(cache=True)
def _clear_trick(s):
    s[TYPE], s[LENGTH], s[RANK], s[CARDS], s[TRICK_POINTS] = PASS, 0, 0, 0, 0
    s[PASSED:PASSED + 4] = 0


@njit(cache=True)
def _lead_from(s, player):
    while not s[HANDS + player]:
        player = (player + 1) % 4
    s[TURN], s[PHASE] = player, PLAY


@njit(cache=True)
def _next_turn(s):
    turn = (s[TURN] + 1) % 4
    while not s[HANDS + turn] and turn != s[OWNER]:
        turn = (turn + 1) % 4
    s[TURN] = turn
    s[PHASE] = PLAY if turn != s[OWNER] else DRAGON if s[CARDS] == DRAGON_CARD else TAKE


@njit(cache=True)
def take_trick(s, recipient):
    """Räumt den Stich ab; danach Anspiel oder Wertung."""
    s[POINTS + recipient] += s[TRICK_POINTS]
    _clear_trick(s)
    if is_round_decided(s):
        _finish_round(s)
    else:
        _lead_from(s, s[OWNER])


@njit(cache=True)
def _finish_round(s):
    winner = s[ORDER]
    if is_double_victory(s):
        s[POINTS:POINTS + 4] = 0
        s[POINTS + winner] = 200
    else:
        loser = 0
        while not s[HANDS + loser]:
            loser += 1
        s[POINTS + (loser + 1) % 4] += card_points(s[HANDS + loser])
        points = s[POINTS + loser]
        s[POINTS + loser] = 0
        s[POINTS + winner] += points
    for p in range(4):
        s[POINTS + p] += (100 if p == winner else -100) * s[ANNOUNCED + p]
    s[SCORE] = s[POINTS] + s[POINTS + 2]
    s[SCORE + 1] = s[POINTS + 1] + s[POINTS + 3]
    s[PHASE], s[TURN] = OVER, -1


@njit(cache=True)
def _take_notes(s, player, cards, kind):
    """Hält fest, was der Zug für alle sichtbar verrät, bevor er gespielt wird: worauf jemand passt und welchen Rang er nicht hat."""
    top, wish = s[TYPE], s[WISHED]
    # Mit einer einzelnen Karte des gewünschten Rangs hätte er den Wunsch erfüllen müssen; eine Bombe darf er immer werfen.
    if (wish and not cards & RANK_MASKS[wish] and not (cards and kind == BOMB) and player == s[TURN] and s[PHASE] == PLAY
            and (top == PASS or top == SINGLE and 2 * wish > s[RANK])):
        s[WITHOUT + player] = wish
    if cards or top == BOMB or s[CARDS] == DRAGON_CARD:
        return
    rival = (s[OWNER] - player) % 2
    field = LOWEST + 8 * player + (rival if top == SINGLE else 2 + rival if top == PAIR else 4 if top == TRIPLE
                                   else 5 if top == STREET else 6 if top == STAIR else 7)
    if not s[field] or s[RANK] // 2 < s[field]:
        s[field] = s[RANK] // 2


@njit(cache=True)
def _log_move(s, player, cards, kind, length, rank):
    """
    Schreibt den Zug vorn in die Liste der Züge, bevor er gespielt wird. Eine Zahl je Zug, von hinten: Spieler (2 Bits), Typ (3, PASS = gepasst),
    ob er den Stich eröffnet, ob der Phönix dabei ist, Länge (4), Rang (5, nicht verdoppelt), zuletzt eine 1.
    """
    for i in range(MOVES + MOVE_COUNT - 1, MOVES, -1):
        s[i] = s[i - 1]
    if cards:
        s[MOVES] = (player | kind << 2 | (s[TYPE] == PASS) << 5 | (cards & PHOENIX != 0) << 6 | length << 7
                    | played_rank(s, cards, rank) // 2 << 11 | 1 << 16)
    else:
        s[MOVES] = player | PASS << 2 | 1 << 16


@njit(cache=True)
def play_cards(s, player, cards, kind, length, rank):
    """Spielt eine erlaubte Kombination (rank wie aus build_combinations()) oder passt mit cards = 0."""
    _take_notes(s, player, cards, kind)
    _log_move(s, player, cards, kind, length, rank)
    if not cards:
        s[PASSED + player] = 1
        _next_turn(s)
        return
    rank = played_rank(s, cards, rank)
    s[OWNER], s[TYPE], s[LENGTH], s[RANK], s[CARDS] = player, kind, length, rank, cards
    s[TRICK_POINTS] += card_points(cards)
    s[PASSED:PASSED + 4] = 0
    s[TURN] = player
    s[HANDS + player] &= ~cards
    s[PLAYED_BY + player] |= cards
    if not s[HANDS + player]:
        s[ORDER + s[FINISHED]] = player
        s[FINISHED] += 1
    if s[WISHED] and cards & RANK_MASKS[s[WISHED]]:
        s[WISHED] = 0
    if is_round_decided(s):
        if cards == DRAGON_CARD and not is_double_victory(s):
            s[PHASE] = DRAGON
        else:
            take_trick(s, player)
    elif cards & MAHJONG:
        s[PHASE] = WISH
    elif cards == DOG:
        _clear_trick(s)
        _lead_from(s, (player + 2) % 4)
    else:
        _next_turn(s)


@njit(cache=True)
def make_wish(s, rank):
    """Wunsch nach dem Mah Jong."""
    s[WISHED] = rank
    _next_turn(s)


@njit(cache=True)
def pick_card(cards):
    """Zufällige Karte (Nummer) aus einer Menge."""
    skip = np.random.randint(0, count_cards(cards))
    for card in range(56):
        if cards & bit(card):
            if not skip:
                return card
            skip -= 1
    return -1
