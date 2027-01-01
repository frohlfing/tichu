"""
Kriterien für das Spielverhalten: Prüfregeln für Spielsituationen, in denen Menschen meist dasselbe tun. Für jedes steht
hier, wann es zutrifft und welche Möglichkeiten üblich sind. criteria.py zählt damit, wie oft ein Netz oder ein Mensch etwas Unübliches tut.
"""

import numpy as np
from numba import njit

from lib import engine as e

GRANDS, SCHUPFS, TICHUS, MOVES, WISHES, DRAGONS, BOMBS, MORE_MOVES, MORE_SCHUPFS, MORE_TICHUS, LAST_SCHUPFS = 0, 3, 7, 11, 21, 22, 24, 26, 27, 34, 35
"""
Nummer des ersten Kriteriums je Art der Entscheidung. Die Nummern stehen in den Einstellungen der Läufe (cases in train.py),
deshalb kommen neue Kriterien immer ans Ende.
"""

TEXTS = (
    # großes Tichu
    ("Großes Tichu mit höchstens einer Topkarte (Drache, Phönix, Asse) in acht Karten", "nicht ansagen"),
    ("Kein großes Tichu trotz mindestens drei Topkarten in acht Karten", "ansagen"),
    ("Großes Tichu, obwohl der Partner es schon angesagt hat", "nicht ansagen"),
    # Schupfen
    ("Partner hat großes Tichu und bekommt keine Topkarte, obwohl eine da ist", "Topkarte geben"),
    ("Partner bekommt eine Karte unter 10", "10 oder höher geben"),
    ("Gegner bekommt eine Karte über 10", "10 oder niedriger geben"),
    ("Gegner bekommt den Hund", "Hund behalten oder dem Partner geben"),
    # kleines Tichu, entschieden mit den ersten ausgespielten Karten
    ("Kleines Tichu, obwohl der Partner schon angesagt hat", "nicht ansagen"),
    ("Kleines Tichu, obwohl ein Gegner schon angesagt hat", "nicht ansagen"),
    ("Kleines Tichu mit höchstens einer Topkarte", "nicht ansagen"),
    ("Kein kleines Tichu trotz mindestens vier Topkarten", "ansagen"),
    # Zug
    ("Übersticht den Partner, der Tichu angesagt hat", "passen"),
    ("Übersticht den Partner mit Ass, Drache oder Bombe", "passen oder niedriger stechen"),
    ("Partner hat Tichu, der Hund bleibt aber auf der Hand", "Hund spielen"),
    ("Gegner mit Tichu und höchstens drei Karten hat den Stich und wird nicht überstochen", "überstechen"),
    ("Spielt eine Einzelkarte unter dem Ass aus, obwohl ein Gegner nur noch eine Karte hat", "Kombination ausspielen"),
    ("Könnte fertig werden und tut es nicht", "fertig werden"),
    ("Zerreißt seine letzte Bombe", "Bombe behalten"),
    ("Lässt einem Gegner einen Stich mit mindestens 20 Punkten, obwohl es stechen könnte", "überstechen"),
    ("Spielt den Drachen auf eine Karte bis 10", "etwas anderes"),
    ("Spielt den Phönix einzeln auf eine Karte bis 10", "etwas anderes"),
    # Wunsch, Drache, Bombe außer der Reihe
    ("Wünscht sich einen Rang, den es selbst noch hat", "anderer Rang"),
    ("Schenkt den Drachen-Stich dem Gegner, der Tichu angesagt hat", "dem anderen Gegner geben"),
    ("Schenkt den Drachen-Stich dem Gegner mit weniger Karten", "dem mit mehr Karten geben"),
    ("Wirft eine Bombe auf den Stich des Partners", "keine Bombe"),
    ("Wirft eine Bombe auf unter 10 Punkte, ohne dass ein Gegner Tichu oder nur wenige Karten hat", "keine Bombe"),
    # weitere für den Zug, aus den automatisch gefundenen Abweichungen (lib/deviations.py)
    ("Wird auf einer Einzelkarte des Partners bis 8 keine lose Karte bis 10 los, obwohl es könnte", "lose Karte ablegen"),
    # weitere für das Schupfen, wenn jemand großes Tichu angesagt hat
    ("Partner hat großes Tichu, ein Gegner bekommt den Hund", "Hund behalten"),
    ("Gegner hat großes Tichu und bekommt den Hund nicht", "ihm den Hund geben"),
    ("Hat selbst großes Tichu, der Partner bekommt den Hund nicht", "ihm den Hund geben"),
    ("Linker Gegner hat großes Tichu, der Partner bekommt Drache oder Phönix", "behalten"),
    ("Rechter Gegner hat großes Tichu, der Partner bekommt Drache oder Phönix", "behalten"),
    ("Hat selbst großes Tichu und gibt dem Partner Drache oder Phönix", "behalten"),
    ("Partner hat großes Tichu und bekommt weder Drache noch Phönix, obwohl einer da ist", "ihm einen davon geben"),
    # weiteres für das kleine Tichu, aus der erhaltenen Schupfkarte
    ("Kleines Tichu, obwohl der Partner den Hund geschupft hat", "nicht ansagen"),
    # weitere für das Schupfen, aus der Auswertung der Topspieler (docs/Literatur.md)
    ("Niemand hat großes Tichu, der Partner bekommt trotz mindestens drei Topkarten den Hund", "Hund behalten oder einem Gegner geben"),
    ("Nur der linke Gegner hat großes Tichu, der Partner bekommt den Mah Jong nicht", "ihm den Mah Jong geben"),
)
"""Je Kriterium: was unüblich ist, was üblich wäre."""

MOVE_NUMBERS = (*range(MOVES, WISHES), *range(MORE_MOVES, MORE_SCHUPFS))
"""Nummern der Kriterien für den Zug, Reihenfolge wie k in look_move()."""

SCHUPF_NUMBERS = (*range(SCHUPFS, TICHUS), *range(MORE_SCHUPFS, MORE_TICHUS), *range(LAST_SCHUPFS, len(TEXTS)))
"""Nummern der Kriterien für das Schupfen, Reihenfolge wie k in look_schupf()."""

TICHU_NUMBERS = (*range(TICHUS, MOVES), *range(MORE_TICHUS, LAST_SCHUPFS))
"""Nummern der Kriterien für das kleine Tichu, Reihenfolge wie k in look_tichu()."""

WATCHED = (30, 31, 35, 36)
"""
Nur beobachtet, zählt nicht als Schwäche: Menschen sind sich hier uneinig, und im Selbstspiel ist die Wahl des Netzes eher besser.
"""

NONE, USUAL, ODD = 0, 1, 2
"""Kriterium trifft nicht zu; trifft zu, übliche Wahl; trifft zu, unübliche Wahl."""


@njit(cache=True)
def top_cards(cards):
    """Zahl der Topkarten: Drache, Phönix, Asse."""
    return e.count_cards(cards & (e.RANK_MASKS[14] | e.DRAGON_CARD | e.PHOENIX))


@njit(cache=True)
def _announced(s, player):
    """Ob der Spieler Tichu angesagt hat und es noch schaffen kann."""
    return s[e.ANNOUNCED + player] > 0 and s[e.FINISHED] == 0


@njit(cache=True)
def look_grand(k, s, player, announce):
    """Großes Tichu: Kriterium k (ab GRANDS) bei dieser Wahl; vor der Ansage aufrufen."""
    top = top_cards(s[e.HANDS + player])
    if k == 0:
        return NONE if top > 1 else ODD if announce else USUAL
    if k == 1:
        return NONE if top < 3 else USUAL if announce else ODD
    return NONE if s[e.ANNOUNCED + (player + 2) % 4] != 2 else ODD if announce else USUAL


@njit(cache=True)
def _look_special(k, s, player, step, card):
    """Schupfen von Hund, Mah Jong, Drache und Phönix, für look_schupf(); card als Menge."""
    hand, high = s[e.HANDS + player], e.DRAGON_CARD | e.PHOENIX
    own, right, partner, left = [s[e.ANNOUNCED + (player + i) % 4] == 2 for i in range(4)]
    if k == 0:
        return NONE if step == 1 or not partner or not hand & e.DOG else ODD if card == e.DOG else USUAL
    if k == 1:
        announced = right if step == 0 else left
        return NONE if step == 1 or not announced or not hand & e.DOG else USUAL if card == e.DOG else ODD
    if step != 1:
        return NONE
    if k == 2:
        return NONE if not own or not hand & e.DOG else USUAL if card == e.DOG else ODD
    if k == 7:
        return NONE if own or right or partner or left or not hand & e.DOG or top_cards(hand) < 3 else ODD if card == e.DOG else USUAL
    if k == 8:
        return NONE if own or right or partner or not left or not hand & e.MAHJONG else USUAL if card == e.MAHJONG else ODD
    if k == 6:
        return NONE if not partner or not hand & high else USUAL if card & high else ODD
    announced = left if k == 3 else right if k == 4 else own
    return NONE if not announced or partner or not hand & high else ODD if card & high else USUAL


@njit(cache=True)
def look_schupf(k, s, player, step, card):
    """Schupfen: Kriterium SCHUPF_NUMBERS[k], wenn der Spieler die Karte abgibt; step: 0 = rechts, 1 = Partner, 2 = links."""
    rank, hand = e.CARD_RANKS[card], s[e.HANDS + player]
    grand = s[e.ANNOUNCED + (player + 2) % 4] == 2
    if k == 0:
        return NONE if step != 1 or not grand or not top_cards(hand) else USUAL if rank >= 14 else ODD
    if k == 1:
        return NONE if step != 1 or grand else USUAL if rank >= 10 else ODD
    if k > 3:
        return _look_special(k - 4, s, player, step, e.bit(card))
    if step == 1:
        return NONE
    if k == 2:
        return USUAL if rank <= 10 else ODD
    return NONE if not hand & e.DOG else ODD if card == 0 else USUAL


@njit(cache=True)
def look_tichu(k, s, player, announce):
    """Kleines Tichu: Kriterium TICHU_NUMBERS[k], wenn der Spieler mit 14 Karten zum ersten Mal Karten spielt."""
    top = top_cards(s[e.HANDS + player])
    if k == 0:
        return NONE if not _announced(s, (player + 2) % 4) else ODD if announce else USUAL
    if k == 1:
        opponent = _announced(s, (player + 1) % 4) or _announced(s, (player + 3) % 4)
        return NONE if not opponent else ODD if announce else USUAL
    if k == 2:
        return NONE if top > 1 else ODD if announce else USUAL
    if k == 3:
        return NONE if top < 4 or _announced(s, (player + 2) % 4) else USUAL if announce else ODD
    partner = (player + 2) % 4
    return NONE if s[e.ANNOUNCED + partner] or s[e.GIVEN + 3 * partner + 1] != 0 else ODD if announce else USUAL


@njit(cache=True)
def _has_loose(hand, above, up_to):
    """Ob ein Rang genau einmal auf der Hand ist, höher als above und höchstens up_to (Ränge doppelt gezählt)."""
    for rank in range(2, 15):
        if above < 2 * rank <= up_to and e.count_cards(hand & e.RANK_MASKS[rank]) == 1:
            return True
    return False


@njit(cache=True)
def look_move(k, s, player, cards, kind, rank):
    """Zug: Kriterium MOVE_NUMBERS[k], wenn der Spieler am Zug die Kombination spielt (cards = 0: passt)."""
    hand = s[e.HANDS + player]
    rest, lead = hand & ~cards, s[e.TYPE] == e.PASS
    owner, partner = s[e.OWNER], (player + 2) % 4
    by_partner = not lead and owner == partner
    by_opponent = not lead and (owner - player) % 2 == 1
    odd = False
    if k == 0:
        if not by_partner or not _announced(s, partner):
            return NONE
        odd = cards != 0
    elif k == 1:
        if not by_partner or _announced(s, partner):
            return NONE
        odd = cards != 0 and (kind == e.BOMB or cards == e.DRAGON_CARD or (kind == e.SINGLE and rank == 28))
    elif k == 2:
        if not lead or not _announced(s, partner) or not hand & e.DOG:
            return NONE
        odd = cards != e.DOG
    elif k == 3:
        if not by_opponent or not _announced(s, owner) or e.count_cards(s[e.HANDS + owner]) > 3:
            return NONE
        odd = cards == 0
    elif k == 4:
        left = min(e.count_cards(s[e.HANDS + (player + 1) % 4]) or 14, e.count_cards(s[e.HANDS + (player + 3) % 4]) or 14)
        if not lead or left != 1:
            return NONE
        odd = kind == e.SINGLE and rank < 28 and cards != e.DOG
    elif k == 5:
        if _announced(s, partner):
            return NONE  # Fertig werden würde ihm das Tichu verderben.
        odd = True  # üblich ist nur, was die Hand leert
    elif k == 6:
        if not e.has_bomb(hand):
            return NONE
        odd = kind != e.BOMB and not e.has_bomb(rest)
    elif k == 7:
        if not by_opponent or s[e.TRICK_POINTS] < 20:
            return NONE
        odd = cards == 0
    elif k < 10:
        if s[e.TYPE] != e.SINGLE or s[e.RANK] > 20 or by_partner:
            return NONE
        odd = cards == (e.DRAGON_CARD if k == 8 else e.PHOENIX)
    else:
        if (not by_partner or _announced(s, partner) or s[e.TYPE] != e.SINGLE or s[e.RANK] > 16
                or not _has_loose(hand, s[e.RANK], 20)):
            return NONE
        odd = cards == 0
    return ODD if odd and rest else USUAL


@njit(cache=True)
def look_wish(s, player, rank):
    """Wunsch: ob der Rang noch auf der eigenen Hand ist."""
    return ODD if s[e.HANDS + player] & e.RANK_MASKS[rank] else USUAL


@njit(cache=True)
def look_dragon(k, s, player, recipient):
    """Drache verschenken: Kriterium k (ab DRAGONS)."""
    other = (recipient + 2) % 4
    if k == 0:
        a, b = _announced(s, recipient), _announced(s, other)
        return NONE if a == b else ODD if a else USUAL
    a, b = e.count_cards(s[e.HANDS + recipient]), e.count_cards(s[e.HANDS + other])
    return NONE if a == b else ODD if a < b else USUAL


@njit(cache=True)
def look_bomb(k, s, player, cards):
    """Bombe außer der Reihe (cards = 0: keine): Kriterium k (ab BOMBS)."""
    by_partner = s[e.OWNER] == (player + 2) % 4
    if k == 0:
        if not by_partner:
            return NONE
    else:
        if (s[e.OWNER] - player) % 2 == 0 or s[e.TRICK_POINTS] >= 10:
            return NONE
        for i in (1, 3):
            other = (player + i) % 4
            if _announced(s, other) or 0 < e.count_cards(s[e.HANDS + other]) < 5:
                return NONE
    return ODD if cards and s[e.HANDS + player] & ~cards else USUAL


@njit(cache=True)
def count_moves(work, n, can_pass, s, player, index, seen):
    """
    Zählt für einen Zug alle Kriterien, bei denen es Übliches und Unübliches zur Wahl gab.

    :param index: Der gewählte Zug, Nummer in work[0], -1 = passen; work[5] sagt, was erlaubt ist.
    :param seen: Je Kriterium [traf zu, davon unüblich gewählt].
    :return: Bitmuster der Kriterien mit unüblicher Wahl (Bit k = MOVE_NUMBERS[k]).
    """
    out, marks, result = work[0], work[5], 0
    zero = np.int64(0)
    for k, number in enumerate(MOVE_NUMBERS):
        chosen = (look_move(k, s, player, zero, zero, zero) if index < 0 else
                  look_move(k, s, player, out[index, 0], out[index, 1], out[index, 3]))
        if chosen == NONE:
            continue
        other = can_pass and look_move(k, s, player, zero, zero, zero) not in (chosen, NONE)
        i = 0
        while not other and i < n:
            other = marks[i] and look_move(k, s, player, out[i, 0], out[i, 1], out[i, 3]) not in (chosen, NONE)
            i += 1
        if other:
            seen[number, 0] += 1
            if chosen == ODD:
                seen[number, 1] += 1
                result |= 1 << k
    return result


@njit(cache=True)
def note(seen, k, state):
    """Zählt ein Kriterium, das nur von der Wahl selbst abhängt."""
    seen[k, 0] += state != NONE
    seen[k, 1] += state == ODD
    return state == ODD
