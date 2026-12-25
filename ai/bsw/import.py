#!/usr/bin/env python

"""
Schreibt die mit download.py geladenen Tichu-Logdateien der "Brettspielwelt" in eine SQLite-Datenbank.

Ablauf je Partie: Logdatei lesen (parse_logfile), nach den Tichu-Regeln prüfen (validate_bswlog), speichern (TichuDatabase).
Zum Schluss werden Erfahrung und Gewinnrate aller Spieler berechnet.

Aufruf: python ai/bsw/import.py [--ym1 2007-01] [--ym2 2025-12] [--path <Zip-Archive>] [--database <Datei>]
"""

import argparse
import enum
import inspect
import os
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple
from zipfile import ZipFile

from tqdm import tqdm

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "bsw"
"""Hier liegen die Zip-Archive und die Datenbank."""


# ------------------------------------------------------
# Karten
# ------------------------------------------------------

class CardSuit(enum.IntEnum):
    """
    Kartenfarben.
    """
    SPECIAL = 0  #  Sonderkarte (Hund, Mahjong, Drache, Phönix)
    SWORD = 1  # Schwarz/Schwert
    PAGODA = 2 # Blau/Pagode
    JADE = 3  # Grün/Jade
    STAR = 4  # Rot/Stern


Card = Tuple[int, CardSuit]  # Wert, Farbe
"""Type-Alias für eine Karte"""

Cards = List[Card]
"""Type-Alias für mehrere Karten"""

# Sonderkarten
CARD_DOG = (0, CardSuit.SPECIAL)   # Hund
CARD_MAH = (1, CardSuit.SPECIAL)   # Mahjong
CARD_DRA = (15, CardSuit.SPECIAL)  # Drache
CARD_PHO = (16, CardSuit.SPECIAL)  # Phönix

deck = (  # const
    (0, CardSuit.SPECIAL),  # Hund
    (1, CardSuit.SPECIAL),  # Mahjong
    (2, CardSuit.SWORD), (2, CardSuit.PAGODA), (2, CardSuit.JADE), (2, CardSuit.STAR),  # 2
    (3, CardSuit.SWORD), (3, CardSuit.PAGODA), (3, CardSuit.JADE), (3, CardSuit.STAR),  # 3
    (4, CardSuit.SWORD), (4, CardSuit.PAGODA), (4, CardSuit.JADE), (4, CardSuit.STAR),  # 4
    (5, CardSuit.SWORD), (5, CardSuit.PAGODA), (5, CardSuit.JADE), (5, CardSuit.STAR),  # 5
    (6, CardSuit.SWORD), (6, CardSuit.PAGODA), (6, CardSuit.JADE), (6, CardSuit.STAR),  # 6
    (7, CardSuit.SWORD), (7, CardSuit.PAGODA), (7, CardSuit.JADE), (7, CardSuit.STAR),  # 7
    (8, CardSuit.SWORD), (8, CardSuit.PAGODA), (8, CardSuit.JADE), (8, CardSuit.STAR),  # 8
    (9, CardSuit.SWORD), (9, CardSuit.PAGODA), (9, CardSuit.JADE), (9, CardSuit.STAR),  # 9
    (10, CardSuit.SWORD), (10, CardSuit.PAGODA), (10, CardSuit.JADE), (10, CardSuit.STAR),  # 10
    (11, CardSuit.SWORD), (11, CardSuit.PAGODA), (11, CardSuit.JADE), (11, CardSuit.STAR),  # Bube
    (12, CardSuit.SWORD), (12, CardSuit.PAGODA), (12, CardSuit.JADE), (12, CardSuit.STAR),  # Dame
    (13, CardSuit.SWORD), (13, CardSuit.PAGODA), (13, CardSuit.JADE), (13, CardSuit.STAR),  # König
    (14, CardSuit.SWORD), (14, CardSuit.PAGODA), (14, CardSuit.JADE), (14, CardSuit.STAR),  # As
    (15, CardSuit.SPECIAL),  # Drache
    (16, CardSuit.SPECIAL),  # Phönix
)
"""
Kartendeck (56 Karten)

- Werte:  0 = Hund, 1 = Mahjong, 2 bis 10, 11 = Bube, 12 = Dame, 13 = König, 14 = As, 15 = Drache, 16 = Phönix
- Farben: 0 = Sonderkarte, 1 = Schwarz/Schwert, 2 = Blau/Pagode, 3 = Grün/Jade, 4 = Rot/Stern
"""

_card_labels = (
    # sw   bl    gr    rt
    "Hu",                    # Hund
    "Ma",                    # MahJong
    "S2", "B2", "G2", "R2",  # 2
    "S3", "B3", "G3", "R3",  # 3
    "S4", "B4", "G4", "R4",  # 4
    "S5", "B5", "G5", "R5",  # 5
    "S6", "B6", "G6", "R6",  # 6
    "S7", "B7", "G7", "R7",  # 7
    "S8", "B8", "G8", "R8",  # 8
    "S9", "B9", "G9", "R9",  # 9
    "SZ", "BZ", "GZ", "RZ",  # 10
    "SB", "BB", "GB", "RB",  # Bube
    "SD", "BD", "GD", "RD",  # Dame
    "SK", "BK", "GK", "RK",  # König
    "SA", "BA", "GA", "RA",  # As
    "Dr",                    # Drache
    "Ph",                    # Phönix
)
"""Kartenlabel"""

_card_points = (
    0,    # Hund
    0,    # MahJong
    0,    # 2
    0,    # 3
    0,    # 4
    5,    # 5 → 5 Punkte
    0,    # 6
    0,    # 7
    0,    # 8
    0,    # 9
    10,   # Zehn → 10 Punkte
    0,    # Bube
    0,    # Dame
    10,   # Könige → 10 Punkte
    0,    # As
    25,   # Drache → 25 Punkte
    -25,  # Phönix → 25 Minuspunkte
)
"""Zuordnung von Kartenwert zu Punkten."""


def validate_cards(labels: str) -> bool:
    """
    Validiert die Karten im String.

    :param labels: Die Kartenlabels, z.B. "R6 B5 G4"
    :return: True, wenn alle Karten bekannt sind, sonst False.
    """
    return all(label in _card_labels for label in labels.split(" ")) if labels else True


def parse_card(label: str) -> Card:
   """
   Parst die Karte aus dem String.

   :param label: Das Label der Karte, z.B. "R6".
   :return: Die geparste Karte (mit Wert und Farbe).
   """
   return deck[_card_labels.index(label)]


def stringify_card(card: Card) -> str:
    """
    Formatiert die Karte als lesbaren String.

    :param card: Die Karte (Wert und Farbe), z.B. (8,3).
    :return: Das Label der Karte.
    """
    return _card_labels[deck.index(card)]


def is_wish_in(wish: int, cards: Cards) -> bool:
    """
    Ermittelt, ob der gewünschte Kartenwert unter den Karten ist.

    :param wish: Der gewünschte Kartenwert.
    :param cards: Die zu prüfenden Karten.
    :return: True, wenn der Kartenwert unter den Karten ist.
    """
    assert 2 <= wish <= 14
    for card in cards:
        if card[0] == wish:
            return True
    return False


def sum_card_points(cards: Cards) -> int:
    """
    Zählt die Punkte der übergebenen Karten.

    :param cards: Die zu zählenden Karten.
    :return: Die Punkte der Karten.
    """
    return sum([_card_points[card[0]] for card in cards])


# ------------------------------------------------------
# Kombinationen
# ------------------------------------------------------

class CombinationType(enum.IntEnum):
    """
    Enum für Kombinationstypen.
    """
    PASS = 0  # Passen
    SINGLE = 1  # Einzelkarte
    PAIR = 2  # Paar
    TRIPLE = 3  # Drilling
    STAIR = 4  # Treppe
    FULLHOUSE = 5  # Fullhouse
    STREET = 6  # Straße
    BOMB = 7  # Vierer-Bombe oder Farbbombe


Combination = Tuple[CombinationType, int, int]  # (Typ, Länge, Rang)
"""
Type-Alias für eine Kombination.
"""


def get_trick_combination(cards: Cards, trick_rank: int) -> Combination:
    """
    Ermittelt die neue Kombination des Stiches, wenn er durch die gegebenen Karten gestochen wird.

    Es wird vorausgesetzt, dass `cards` eine gültige Kombination darstellt.

    Der Phönix wird der Kombination entsprechend eingereiht.

    :param cards: Die ausgespielten Karten; werden absteigend sortiert (mutable!).
    :param trick_rank: Bisheriger Rang des Stichs (0, wenn keine Karten ausgelegt sind).
    :return: Die neue Kombination des Stichs (Typ, Länge, Rang).
    """
    n = len(cards)
    if n == 0:
        return CombinationType.PASS, 0, 0

    # Karten absteigend sortieren
    cards.sort(reverse=True)  # Der Phönix ist jetzt, falls vorhanden, die erste Karte von links!

    # Typ ermitteln
    if n == 1:
        t = CombinationType.SINGLE
    elif n == 2:
        t = CombinationType.PAIR
    elif n == 3:
        t = CombinationType.TRIPLE
    elif n == 4 and cards[1][0] == cards[2][0] == cards[3][0]:  # Treppe ausschließen: 2., 3. und 4. Karte gleichwertig
        t = CombinationType.BOMB  # 4er-Bombe
    elif n == 5 and (cards[1][0] == cards[2][0] or cards[2][0] == cards[3][0]):  # Straße ausschließen
        t = CombinationType.FULLHOUSE  # 22211 22111 *2211 *2221 *2111
    elif cards[1][0] == cards[2][0] or cards[2][0] == cards[3][0]:  # Straße ausschließen
        t = CombinationType.STAIR  # Treppe: 332211 *32211 *33211 *33221
    elif len([card for card in cards if card[1] == cards[0][1]]) == n:  # Einfarbig?
        t = CombinationType.BOMB  # Farbbombe
    else:
        t = CombinationType.STREET

    # Rang ermitteln
    if t == CombinationType.SINGLE:
        if cards[0] == CARD_PHO:
            assert 0 <= trick_rank <= 15
            v = trick_rank if trick_rank else 1  # ist um 0.5 größer als der Stich (ich runde ab, da egal)
        else:
            v = cards[0][0]
    elif t == CombinationType.FULLHOUSE:
        v = cards[2][0]  # die 3. Karte gehört auf jeden Fall zum Drilling
    elif t == CombinationType.STREET or (t == CombinationType.BOMB and n > 4):
        if cards[0] == CARD_PHO:
            if cards[1][0] == 14:
                v = 14  # Phönix muss irgendwo anders eingereiht werden
            else:
                v = cards[1][0] + 1  # ich nehme erstmal an, dass der Phönix vorn eingereiht werden kann
                for i in range(2, n):
                    if v > cards[i][0] + i:
                        # der Phönix füllt eine Lücke
                        v -= 1
                        break
        else:
            v = cards[0][0]
    else:
        v = cards[1][0]

    # Phönix einsortieren
    if cards[0] == CARD_PHO:
        if t == CombinationType.PAIR:  # Phönix ans Ende verschieben
            cards[0] = cards[1]; cards[1] = CARD_PHO
        elif t == CombinationType.TRIPLE:  # Phönix ans Ende verschieben
            cards[0] = cards[1]; cards[1] = cards[2]; cards[2] = CARD_PHO
        elif t == CombinationType.STAIR:  # Phönix in die Lücke verschieben *11233
            for i in range(1, n, 2):
                if i + 1 == n or cards[i][0] != cards[i + 1][0]:
                    # Lücke gefunden
                    for j in range(0, i):
                        cards[j] = cards[j + 1]
                    cards[i] = CARD_PHO
                    break
        elif t == CombinationType.FULLHOUSE:  # Phönix ans Ende des Drillings bzw. Pärchens verschieben
            if cards[1][0] == cards[2][0] == cards[3][0]:  # Drilling vorne komplett → Phönix ans Ende verschieben
                cards[0] = cards[1]; cards[1] = cards[2]; cards[2] = cards[3]; cards[3] = cards[4]; cards[4] = CARD_PHO
            elif cards[2][0] == cards[3][0] == cards[4][0]:  # Drilling hinten komplett → Phönix an die 2. Stelle verschieben
                cards[0] = cards[1]; cards[1] = CARD_PHO
            else:  # kein Drilling komplett → Phönix in die Mitte verschieben
                cards[0] = cards[1]; cards[1] = cards[2]; cards[2] = CARD_PHO
        elif t == CombinationType.STREET:  # Phönix in die Lücke verschieben
            w = cards[1][0] + 1  # ich nehme erstmal an, dass der Phönix vorn bleiben kann
            for i in range(2, n):
                if w > cards[i][0] + i:
                    # Lücke gefunden
                    for j in range(0, i - 1):
                        cards[j] = cards[j + 1]
                    cards[i - 1] = CARD_PHO
                    break
            if cards[0] == CARD_PHO and cards[1][0] == 14:  # keine Lücke gefunden - aber wegen Ass muss Phönix ans Ende
                for j in range(0, n - 1):
                    cards[j] = cards[j + 1]
                cards[n - 1] = CARD_PHO

    return t, n, v


def build_combinations(hand: Cards) -> List[Tuple[Cards, Combination]]:
    """
    Ermittelt die Kombinationsmöglichkeiten der Handkarten (die besten zuerst).

    :param hand: Die Handkarten; werden absteigend sortiert (mutable!).
    :return: Kombinationsmöglichkeiten [(Karten, (Typ, Länge, Rang)), ...].
    """
    # Handkarten absteigend sortieren
    hand.sort(reverse=True)

    has_phoenix = CARD_PHO in hand
    arr = [[], [], [], [], [], [], [], []]  # pro Typ ein Array
    n = len(hand)

    # Einzelkarten, Paare, Drillinge, 4er-Bomben
    for i1 in range(0, n):
        card1 = hand[i1]
        arr[CombinationType.SINGLE].append([card1])
        if card1[1] == CardSuit.SPECIAL:
            continue
        if has_phoenix:
            arr[CombinationType.PAIR].append([card1, CARD_PHO])
        # Paare suchen...
        for i2 in range(i1 + 1, n):
            card2 = hand[i2]
            if card1[0] != card2[0]:
                break
            arr[CombinationType.PAIR].append([card1, card2])
            if has_phoenix:
                arr[CombinationType.TRIPLE].append([card1, card2, CARD_PHO])
            # Drillinge suchen...
            for i3 in range(i2 + 1, n):
                card3 = hand[i3]
                if card1[0] != card3[0]:
                    break
                arr[CombinationType.TRIPLE].append([card1, card2, card3])
                # 4er-Bomben suchen...
                if i3 + 1 < n:
                    card4 = hand[i3 + 1]
                    if card1[0] == card4[0]:
                        arr[CombinationType.BOMB].append([card1, card2, card3, card4])

    # Treppen
    temp = arr[CombinationType.PAIR].copy()
    m = len(temp)
    i = 0
    while i < m:
        v = temp[i][-2][0]  # Rang der vorletzten Karte in der Treppe
        for pair in arr[CombinationType.PAIR]:
            if pair[1] == CARD_PHO and CARD_PHO in temp[i]:
                continue
            if v - 1 == pair[0][0]:
                new_stair = temp[i] + pair
                arr[CombinationType.STAIR].append(new_stair)
                temp.append(new_stair)
                m += 1
        i += 1

    # Fullhouse
    for triple in arr[CombinationType.TRIPLE]:
        for pair in arr[CombinationType.PAIR]:
            if triple[0][0] == pair[0][0]:
                # Ausnahmeregel: Der Drilling darf nicht vom gleichen Rang sein wie das Paar (wäre mit Phönix möglich).
                continue
            if triple[2] == CARD_PHO and triple[0][0] < pair[0][0]:
                # Man würde immer den Phönix zum höherwertigen Pärchen sortieren.
                continue
            if not set(triple).intersection(pair):
                # Schnittmenge ist leer
                arr[CombinationType.FULLHOUSE].append(triple + pair)

    # Straßen
    for i1 in range(0, n - 1):
        if hand[i1][1] == CardSuit.SPECIAL or (i1 > 0 and hand[i1 - 1][0] == hand[i1][0]):
            continue  # Sonderkarte oder vorherige Karte gleichwertig
        v1 = hand[i1][0]
        if v1 < (4 if has_phoenix else 5):
            break  # eine Straße hat mindestens den Rang 5
        temp = [[hand[i1]]]
        for i2 in range(i1 + 1, n):
            if hand[i2] == CARD_DOG:
                break  # Hund
            v2 = hand[i2][0]
            if v1 == v2:
                # gleicher Kartenwert; die letzte Karte in der Straße kann ausgetauscht werden
                temp2 = []
                for cards in temp:
                    cards2 = cards[0:-1] + [hand[i2]]
                    if cards2 not in temp2:
                        temp2.append(cards2)
                temp += temp2
            elif v1 == v2 + 1:
                # keine Lücke zwischen den Karten
                for cards in temp:
                    cards.append(hand[i2])
                v1 = v2
            elif v1 == v2 + 2 and has_phoenix and CARD_PHO not in temp[0]:
                # ein Phönix kann die Lücke schließen
                for cards in temp:
                    cards.append(CARD_PHO)
                    cards.append(hand[i2])
                v1 = v2
            else:
                # zu große Lücke zwischen den Karten, um daraus eine Straße zu machen
                break

        m = len(temp[0])
        for cards in temp:
            for k in range(4, m + 1):
                if cards[k - 1] == CARD_PHO:
                    continue
                available_phoenix = has_phoenix and CARD_PHO not in cards[0:k]
                # Straße bzw. Bombe übernehmen
                if k >= 5:
                    is_bomb = True
                    for card in cards[1:k]:
                        if card[1] != cards[0][1]:
                            is_bomb = False
                            break
                    arr[CombinationType.BOMB if is_bomb else CombinationType.STREET].append(cards[0:k])
                    # jede Karte ab der 2. bis zur vorletzten mit dem Phönix ersetzen
                    if available_phoenix:
                        for i in range(1, k - 1):
                            arr[CombinationType.STREET].append(cards[0:i] + [CARD_PHO] + cards[i + 1:k])
                # Straße mit Phönix verlängern
                if k >= 4 and available_phoenix:
                    if cards[0][0] < 14:
                        arr[CombinationType.STREET].append([CARD_PHO] + cards[0:k])
                    elif cards[k - 1][0] > 2:
                        arr[CombinationType.STREET].append(cards[0:k] + [CARD_PHO])

    # Kombinationen auflisten (zuerst die besten)
    result = []
    for t in range(7, 0, -1):  # Typ t = 7 (BOMB) .. 1 (SINGLE)
        for cards in arr[t]:
            # Rang ermitteln
            if t == CombinationType.STREET and cards[0] == CARD_PHO:
                v = cards[1][0] + 1  # Phönix == Rang der zweiten Karte + 1
            else:
                v = cards[0][0]  # Rang der Kombination = Wert der ersten Karte
            # Kombination speichern
            result.append((cards, (CombinationType(t), len(cards), v)))

    return result


def build_action_space(combis: List[Tuple[Cards, Combination]], trick_combination: tuple, wish_value: int) -> List[Tuple[Cards, Combination]]:
    """
    Ermittelt spielbare Kartenkombinationen.

    :param combis: Kombinationsmöglichkeiten der Hand, ([(Karten, (Typ, Länge, Rang)), ...]).
    :param trick_combination: Typ, Länge, Rang des aktuellen Stichs ((0,0,0) falls kein Stich liegt).
    :param wish_value: Wunsch (2 bis 14, -1 == noch kein Mahjong gespielt, 0 == ohne Wunsch oder bereits erfüllt).
    :return: ([], (0,0,0)) für Passen sofern möglich + spielbare Kombinationsmöglichkeiten.
    """
    assert 0 <= trick_combination[0] <= 7
    assert 0 <= trick_combination[1] <= 14
    assert 0 <= trick_combination[2] <= 15
    result = []
    if trick_combination not in ((CombinationType.PASS, 0, 0), (CombinationType.SINGLE, 1, 0)):  # trickCombination[2] > 0  # Rang > 0?
        # Stich liegt und es ist kein Hund
        result.append(([], (CombinationType.PASS, 0, 0)))  # Passen ist eine Option
        t, n, v = trick_combination
        for combi in combis:
            t2, n2, v2 = combi[1]
            if combi[1] == (CombinationType.SINGLE, 1, 16):  # Phönix als Einzelkarte
                if trick_combination == (CombinationType.SINGLE, 1, 15):
                    continue  # Phönix auf Drache ist nicht erlaubt
                v2 = v + 0.5 if v > 0 else 1.5
            if (t == CombinationType.BOMB and t2 == t and (n2 > n or (n2 == n and v2 > v))) or \
               (t != CombinationType.BOMB and (t2 == CombinationType.BOMB or (t2 == t and n2 == n and v2 > v))):
                result.append(combi)
    else:
        # Anspiel! Freie Auswahl (bis auf passen).
        # result = combis.copy()  so, wenn combis eine Liste wäre
        result = combis

    # Falls ein Wunsch offen ist, muss der Spieler diesen erfüllen, wenn er kann (oder Bombe werfen).
    if wish_value > 0:
        assert 2 <= wish_value <= 14
        mandatory = []
        found_wish = False
        for combi in result:
            if is_wish_in(wish_value, combi[0]):
                found_wish = True
                mandatory.append(combi)
            elif combi[1][0] == CombinationType.BOMB:
                mandatory.append(combi)
        if found_wish:
            # Der Spieler kann und muss den Wunsch erfüllen (oder Bombe werfen).
            result = mandatory

    return result


# ------------------------------------------------------
# Logdateien lesen
# ------------------------------------------------------

def logfiles(path: str, y1: int, m1: int, y2: int, m2: int, read: bool = True) -> Generator[Tuple[int, int, int, str]]:
    """
    Liefert die heruntergeladenen Logdateien des Zeitraums, je Jahr nach Partie sortiert.

    :param path: Das Verzeichnis, in dem die Zip-Archive liegen.
    :param y1: ab Jahr
    :param m1: ab Monat
    :param y2: bis Jahr (einschließlich)
    :param m2: bis Monat (einschließlich)
    :param read: False liefert statt des Inhalts einen leeren Text (zum Zählen).
    :return: Ein Generator, der die Game-ID, Jahr, Monat und Inhalt der *.tch-Datei liefert.
    """
    for zip_name in sorted(os.listdir(path)):
        if not re.fullmatch(r"\d{4}\.zip", zip_name) or not y1 <= int(zip_name[:4]) <= y2:
            continue
        year = int(zip_name[:4])
        with ZipFile(os.path.join(path, zip_name)) as zf:
            files = [name.split("/") for name in zf.namelist() if name.endswith(".tch")]  # z.B. "202507/2410688.tch"
            for folder, file in sorted(files, key=lambda parts: int(parts[1][:-4])):
                month = int(folder[4:])
                if (y1, m1) <= (year, month) <= (y2, m2):
                    yield int(file[:-4]), year, month, zf.read(f"{folder}/{file}").decode() if read else ""


class BSWParserError(Exception):
    """
    Ein Fehler, der beim Parsen einer Logdatei aufgetreten ist.
    """
    def __init__(self, message: str, game_id: int, year: int, month: int, line_index: int, *args):
        """
        :param message: Fehlermeldung.
        :param game_id: ID der Partie.
        :param year: Jahr der Logdatei.
        :param month: Monat der Logdatei.
        :param line_index: Zeilenindex der Logdatei.
        """
        super().__init__(message, *args)
        self.message = message
        self.game_id = game_id
        self.year = year
        self.month = month
        self.line_index = line_index

    def __str__(self):
        return f"{self.message} - {self.year:04d}{self.month:02d}/{self.game_id}.tch, Zeile {self.line_index + 1}"


@dataclass
class BSWLogEntry:
    """
    Datencontainer für eine geparste Runde aus der Logdatei.

    :ivar game_id: ID der Partie.
    :ivar round_index: Index der Runde innerhalb der Partie.
    :ivar line_index: Zeilenindex der Logdatei, in der die Runde beginnt.
    :ivar content: Abschnitt aus der Logdatei mit dieser Runde.
    :ivar player_names: Die Namen der 4 Spieler dieser Runde.
    :ivar grand_tichu_hands: Die ersten 8 Handkarten der vier Spieler zu Beginn der Runde.
    :ivar start_hands: Die 14 Handkarten der Spieler vor dem Schupfen.
    :ivar schupf_hands: Abgegebene Tauschkarten der Spieler (an rechten Gegner, Partner, linken Gegner).
    :ivar tichu_positions: Position in der Historie, an der Tichu angesagt wurde (-3 == kein Tichu, -2 == großes Tichu, -1 == Ansage vor oder während des Schupfens).
    :ivar bomb_owners: Gibt für jeden Spieler an, ob eine Bombe auf der Hand ist.
    :ivar wish_value: Der gewünschte Kartenwert (2 bis 14, -1 == kein Eintrag).
    :ivar dragon_recipient: Index des Spielers, der den Drachen bekommen hat (-1 == kein Eintrag).
    :ivar score: Rundenergebnis (Team20, Team31)
    :ivar history: Spielzüge. Jeder Spielzug ist ein Tuple: Spieler-Index + gespielte Karten.
    :ivar year: Jahr der Logdatei.
    :ivar month: Monat der Logdatei.

    """
    game_id: int = -1
    round_index: int = -1
    line_index: int = -1
    content: str = ""
    player_names: List[str] = field(default_factory=lambda: ["", "", "", ""])
    grand_tichu_hands: List[str] = field(default_factory=lambda: ["", "", "", ""])
    start_hands: List[str] = field(default_factory=lambda: ["", "", "", ""])
    schupf_hands: List[str] = field(default_factory=lambda: ["", "", "", ""])
    tichu_positions: List[int] = field(default_factory=lambda: [-3, -3, -3, -3])
    bomb_owners: List[bool] = field(default_factory=lambda: [False, False, False, False])
    wish_value: int = 0
    dragon_recipient: int = -1
    score: Tuple[int, int] = (0, 0)
    history: List[Tuple[int, str]] = field(default_factory=list)
    year: int = -1
    month: int = -1


# Type-Alias für die geparsten Daten einer Logdatei (einer Partie)
BSWLog = List[BSWLogEntry]


def parse_logfile(game_id: int, year: int, month: int, content: str) -> Optional[BSWLog]:
    """
    Parst eine Tichu-Logdatei vom Spiele-Portal "Brettspielwelt".

    Zurückgegeben wird eine Liste mit den Rundendaten der Partie.
    Wurde die letzte Runde abgebrochen, wird sie ignoriert.

    :param game_id: ID der Partie.
    :param year: Jahr der Logdatei.
    :param month: Monat der Logdatei.
    :param content: Inhalt der Logdatei (eine Partie).
    :return: Die eingelesenen Rundendaten der Partie.
    :raises BSWParserError: Wenn die Logdatei syntaktisch unerwartet ist. Bekannte Fehler werden abgefangen.
    """
    bsw_log = []  # Liste der Rundendaten
    lines = content.splitlines()
    num_lines = len(lines)  # Anzahl Zeilen
    line_index = 0 # Zeilenindex
    while line_index < num_lines:
        # Datencontainer für eine Runde aus der Logdatei
        log_entry = BSWLogEntry(game_id=game_id, round_index=len(bsw_log), line_index=line_index, year=year, month=month)
        try:
            # Jede Runde beginnt mir der Zeile "---------------Gr.Tichukarten------------------"

            separator = "---------------Gr.Tichukarten------------------"
            line = lines[line_index].strip()
            if line != separator:
                raise BSWParserError(f"Separator 'Gr.Tichukarten' erwartet", game_id, year, month, line_index)
            line_index += 1

            # Es folgt die Aufzählung der 4 Spieler mit ihren ersten 8 Handkarten, z.B.:
            # (0)Smocker Dr BD R9 G8 B6 G5 G4 Hu
            # (1)charliexyz GD BB R10 S9 G9 S6 B5 S4
            # (2)Amb4lamps23 B10 B9 R8 B7 B4 S3 G3 S2
            # (3)Andreavorn GK SD RB G7 R7 G6 R4 G2

            # Nach der Trennzeile "---------------Startkarten------------------"
            # werden die Spieler nochmals genauso aufgeführt, diesmal aber mit 14 Handkarten.

            for k in [8, 14]:
                if k == 14:
                    separator = "---------------Startkarten------------------"
                    line = lines[line_index].strip()
                    if line != separator:
                        raise BSWParserError(f"Separator 'Startkarten' erwartet", game_id, year, month, line_index)
                    line_index += 1
                for player_index in range(4):
                    line = lines[line_index].strip()
                    # Index des Spielers prüfen
                    if line[:3] != f"({player_index})":
                        raise BSWParserError("Spieler-Index erwartet", game_id, year, month, line_index)
                    j = line.find(" ")
                    if j == -1:
                        raise BSWParserError("Leerzeichen erwartet", game_id, year, month, line_index)
                    name = line[3:j].strip()
                    card_str = line[j + 1:].replace("10", "Z")
                    # Name des Spielers und Handkarten übernehmen
                    if k == 8:
                        log_entry.player_names[player_index] = name
                        log_entry.grand_tichu_hands[player_index] = card_str
                    else:
                        log_entry.start_hands[player_index] = card_str
                    line_index += 1

            # Es folgen Zeilen mit "Grosses Tichu:", danach mit "Tichu:", sofern Tichu angesagt wurde, z.B.:
            # Tichu: (1)charliexyz

            for grand in [True, False]:
                while lines[line_index].strip().startswith("Grosses Tichu: " if grand else "Tichu: "):
                    line = lines[line_index].strip()
                    # Index des Spielers ermitteln
                    s = line[15:] if grand else line[7:]
                    if s[:3] not in ["(0)", "(1)", "(2)", "(3)"]:
                        raise BSWParserError("Spieler-Index erwartet", game_id, year, month, line_index)
                    player_index = int(s[1])
                    # Tichu-Ansage übernehmen
                    log_entry.tichu_positions[player_index] = -2 if grand else -1
                    line_index += 1

            # Es folgt die Zeile "Schupfen:".

            line = lines[line_index].strip()
            if line != "Schupfen:":
                if game_id <= 2215951 and line == "---------------Gr.Tichukarten------------------":
                    # Bugfix: Hier wird abrupt eine neue Runde gestartet.
                    # In 201202/1045639.tch trat dieser Fehler erstmalig in Zeile 734 auf.
                    # Zwischen 2014-08 (ab 1792439.tch) und 2018-09 (bis 2215951.tch) trat er insgesamt 34 mal auf, und
                    # zwar immer in der ersten Runde (Zeile 11). Der Fehler wurde wohl gefixt und wird nicht mehr erwartet.
                    return bsw_log
                raise BSWParserError("'Schupfen:' erwartet", game_id, year, month, line_index)
            line_index += 1

            # Jetzt werden die 4 Spieler mit den Tauschkarten aufgelistet, z.B.:
            # (0)Smocker gibt: charliexyz: Hu - Amb4lamps23: BD - Andreavorn: R9 -
            # (1)charliexyz gibt: Amb4lamps23: S4 - Andreavorn: GA - Smocker: B3 -
            # (2)Amb4lamps23 gibt: Andreavorn: B2 - Smocker: G3 - charliexyz: S2 -
            # (3)Andreavorn gibt: Smocker: R7 - charliexyz: RB - Amb4lamps23: G2 -

            for player_index in range(4):
                line = lines[line_index].strip()
                # Index des Spielers prüfen
                if line[:3] != f"({player_index})":
                    raise BSWParserError("Spieler-Index erwartet", game_id, year, month, line_index)
                j = line.find(" gibt: ")
                if j == -1:
                    raise BSWParserError("' gibt:' erwartet", game_id, year, month, line_index)
                # Anzahl der Tauschkarten prüfen
                s = line[j + 7:].rstrip(" -").split(" - ")
                j = len(s)
                if j != 3:
                    raise BSWParserError("Drei Tauschkarten erwartet", game_id, year, month, line_index)
                card_labels = ["", "", ""]
                # Tauschkarten ermitteln
                for k in range(0, 3):
                    _player_name, card_label = s[k].split(": ")
                    card_labels[k] = card_label.replace("10", "Z")
                # Tauschkarten übernehmen
                log_entry.schupf_hands[player_index] = " ".join(card_labels)
                line_index += 1

            # Nun werden die Spieler mit einer Bombe aufgelistet, z.B
            # BOMBE: (0)Smocker (2)Amb4lamps23 (3)Andreavorn

            if lines[line_index].strip().startswith("BOMBE: "):
                line = lines[line_index].strip()
                for s in line[7:].split(" "):
                    # Index des Spielers ermitteln
                    if s[:3] not in ["(0)", "(1)", "(2)", "(3)"]:
                        raise BSWParserError("Spieler-Index erwartet", game_id, year, month, line_index)
                    player_index = int(s[1])
                    # Bomben-Besitzer übernehmen
                    log_entry.bomb_owners[player_index] = True
                line_index += 1

            # Es folgt die Trennzeile "---------------Rundenverlauf------------------".

            separator = "---------------Rundenverlauf------------------"
            line = lines[line_index].strip()
            if line != separator:
                raise BSWParserError(f"Separator 'Rundenverlauf' erwartet", game_id, year, month, line_index)
            line_index += 1

            # Nun werden die Spielzüge gezeigt. Entweder ein Spieler spielt Karten oder er passt, z.B.:
            # (1)charliexyz passt.
            # (2)Amb4lamps23: R8 S8 B8 G8
            # Im Rundenverlauf können noch Zeilen stehen, die mit "Wunsch:", "Tichu: " oder "Drache an: " beginnen.
            # Die Runde endet mit der Zeile, die mit "Ergebnis: " beginnt.

            # Rundenverlauf
            while True:
                line = lines[line_index].strip()
                if line[:3] in ["(0)", "(1)", "(2)", "(3)"]:  # normaler Spielzug (z.B. "(1)charliexyz passt." oder "(2)Amb4lamps23: R8 S8 B8")
                    # Index des Spielers ermitteln
                    player_index = int(line[1])
                    j = line.find(" ")
                    if j == -1:
                        raise BSWParserError("Leerzeichen erwartet", game_id, year, month, line_index)
                    # Aktion auswerten (Karten gespielt oder gepasst?)
                    action = line[j + 1:].rstrip(".")  # 201205/1150668.tch endet in dieser Zeile, sodass der Punkt fehlt
                    card_str = action.replace("10", "Z") if action != "passt" else ""
                    # Spielzug übernehmen
                    log_entry.history.append((player_index, card_str))
                    line_index += 1

                elif line.startswith("Wunsch:"):  # Wunsch geäußert (z.B. "Wunsch:2")
                    # Wunsch ermitteln
                    wish = line[7:]
                    if wish not in ["2", "3", "4", "5", "6", "7", "8", "9", "10", "B", "D", "K", "A"]:  # 0 == "ohne Wunsch" wird nicht geloggt
                        raise BSWParserError("Kartenwert als Wunsch erwartet", game_id, year, month, line_index)
                    # Wunsch übernehmen
                    log_entry.wish_value = 14 if wish == "A" else 13 if wish == "K" else 12 if wish == "D" else 11 if wish == "B" else int(wish)
                    line_index += 1

                elif line.startswith("Tichu: "):  # Tichu angesagt (z.B. "Tichu: (3)Andreavorn")
                    # Index des Spielers ermitteln
                    s = line[7:]
                    if s[:3] not in ["(0)", "(1)", "(2)", "(3)"]:
                        raise BSWParserError("Spieler-Index erwartet", game_id, year, month, line_index)
                    player_index = int(s[1])
                    # Tichu-Ansage übernehmen
                    if log_entry.tichu_positions[player_index] == -3:  # es kommt vor, dass mehrmals direkt hintereinander Tichu angesagt wurde (Spieler zu hektisch geklickt?)
                        log_entry.tichu_positions[player_index] = len(log_entry.history)
                    line_index += 1

                elif line.startswith("Drache an: "):  # Drache verschenkt (z.B. "Drache an: (1)charliexyz")
                    # Index des Spielers ermitteln, der den Drachen bekommt
                    s = line[11:]
                    if s[:3] not in ["(0)", "(1)", "(2)", "(3)"]:
                        raise BSWParserError("Spieler-Index erwartet", game_id, year, month, line_index)
                    player_index = int(s[1])
                    # Empfänger des Drachens übernehmen
                    log_entry.dragon_recipient = player_index
                    line_index += 1

                elif line.startswith("Ergebnis: "):  # z.B. "Ergebnis: 40 - 60"
                    # Score ermitteln
                    values = line[10:].split(" - ")
                    if len(values) != 2:
                        raise BSWParserError("Zwei Werte getrennt mit ' - ' erwartet", game_id, year, month, line_index)
                    try:
                        score = int(values[0]), int(values[1])
                    except ValueError:
                        raise BSWParserError("Zwei Integer erwartet", game_id, year, month, line_index)
                    # Score übernehmen
                    log_entry.score = score
                    line_index += 1
                    break  # While-Schleife für Rundenverlauf verlassen

                else:
                    raise BSWParserError("Spielzug erwartet", game_id, year, month, line_index)

            # Rundenverlauf Ende

        except IndexError as e:
            if line_index >= num_lines:
                # Abruptes Ende der Logdatei, d.h., die Runde wurde nicht zu Ende gespielt.
                # Das ist normal und wird nicht als Fehler betrachtet.
                return bsw_log
            else: # Runde wurde zu Ende gespielt, der Fehler liegt woanders
                raise e

        # Runde ist beendet.

        # Ausschnitt der Logdatei für Debug-Zwecke übernehmen
        log_entry.content = "\n".join(lines[log_entry.line_index:line_index])

        # Runde in die Rückgabeliste hinzufügen
        bsw_log.append(log_entry)

        # Leerzeilen überspringen
        while line_index < num_lines and lines[line_index].strip() == "":
            line_index += 1

    return bsw_log


# ------------------------------------------------------
# Daten einer Partie
# ------------------------------------------------------

class ETLErrorCode(enum.IntEnum):
    """
    Fehlercodes für den ETL-Prozess: Extract, Transform, Load
    """
    NO_ERROR = 0
    """Kein Fehler"""

    # Karten

    INVALID_CARD_LABEL = 10
    """Unbekanntes Kartenlabel."""

    INVALID_CARD_COUNT = 11
    """Anzahl der Karten ist fehlerhaft."""

    DUPLICATE_CARD = 12
    """Karten mehrmals vorhanden."""

    CARD_NOT_IN_HAND = 13
    """Karte gehört nicht zu den Handkarten."""

    CARD_ALREADY_PLAYED = 14
    """Karte bereits gespielt."""

    # Spielzüge

    PASS_NOT_POSSIBLE = 20
    """Passen nicht möglich."""

    WISH_NOT_FOLLOWED = 21
    """Wunsch nicht beachtet."""

    COMBINATION_NOT_PLAYABLE = 22
    """Kombination nicht spielbar."""

    PLAYER_NOT_ON_TURN = 23
    """Der Spieler ist nicht am Zug."""

    HISTORY_TOO_SHORT = 24
    """Es fehlen Einträge in der Historie."""

    HISTORY_TOO_LONG = 25
    """Karten ausgespielt, obwohl die Runde vorbei ist (wurde korrigiert)."""

    # Drache verschenken

    DRAGON_NOT_GIVEN = 30
    """Drache hat den Stich nicht gewonnen, wurde aber nicht verschenkt."""

    DRAGON_GIVEN_TO_OWN_TEAM = 31
    """Drache an eigenes Team verschenkt."""

    DRAGON_GIVEN_WITHOUT_BEAT = 32
    """Drache verschenkt, aber niemand hat durch den Drachen ein Stich gewonnen."""

    # Wunsch

    WISH_WITHOUT_MAHJONG = 40
    """Wunsch geäußert, aber kein Mahjong gespielt."""

    # Tichu-Ansage

    ANNOUNCEMENT_NOT_POSSIBLE = 50
    """Tichu-Ansage an der geloggten Position nicht möglich (wurde korrigiert)."""

    # Rundenergebnis

    SCORE_NOT_POSSIBLE = 60
    """Rechenfehler! Geloggtes Rundenergebnis ist nicht möglich (wurde korrigiert)."""

    SCORE_MISMATCH = 61
    """Geloggtes Rundenergebnis stimmt nicht mit dem berechneten Ergebnis überein (wurde korrigiert)."""

    # Endergebnis

    GAME_NOT_FINISHED  = 70
    """Partie nicht zu Ende gespielt."""

    GAME_OVERPLAYED  = 71
    """Ein oder mehrere Runden gespielt, obwohl die Partie bereits entschieden war."""

    # Runden

    ROUND_FAILED = 80
    """Mindestens eine Runde ist fehlerhaft."""


def get_error_descriptions() -> Dict[int, str]:
    """
    Liest die Attribute und zugehörigen Kommentare von ETLErrorCode aus.

    :return: Ein Dictionary mit Error-Code und Beschreibung.
    """
    descriptions = {}
    source = inspect.getsource(ETLErrorCode)
    for item in ETLErrorCode:
        pattern = re.compile(rf'^\s*{item.name}\s*=\s*\d+\s*$\s*\n\s*"""\s*(.*?)\s*"""', re.MULTILINE)
        match = pattern.search(source)
        descriptions[item.value] = " ".join(match.group(1).strip().split()) if match else ""
    return descriptions


@dataclass
class PlayerEntity:
    """
    Entität für einen Spieler.

    :ivar id: ID des Spielers.
    :ivar name: Der eindeutige Name des Spielers.
    """
    id: int = 0  # wird beim Speichern generiert, wenn 0
    name: str = ""


@dataclass
class PlayerRoundEntity:
    """
    Entität für eine Zuordnung zwischen Spieler und Runde.

    :ivar id: Die ID der Zuordnung.
    :ivar round_id: ID der Runde.
    :ivar player_index: Der Index des Spielers innerhalb der Runde.
    :ivar player: Die Daten des Spielers.
    :ivar start_cards: Handkarten des Spielers vor dem Schupfen (zuerst die 8 Grand-Tichu-Karten, danach die restlichen).
    :ivar schupf_cards: Abgegebene Tauschkarten (an rechten Gegner, Partner, linken Gegner).
    :ivar has_bomb: Gibt an, ob der Spieler nach dem Schupfen mindestens eine Bombe auf der Hand hat.
    :ivar tichu_position: Position in der Historie, an der der Spieler Tichu ansagt (-3 == kein Tichu, -2 == großes Tichu, -1 == Ansage vor oder während des Schupfens).
    :ivar experience: Bisherige Erfahrung (Anzahl gespielter Partien) des Spielers vor dieser Partie.
    :ivar win_rate: Bisherige Gewinnrate des Spielers vor dieser Partie.
    :ivar is_tichu_suicidal: Gibt an, ob der Spieler Tichu ansagt, obwohl ein Mitspieler fertig ist.
    :ivar is_tichu_premature: Gibt an, ob der Spieler Tichu ansagt, ohne direkt danach Karten auszuspielen.
    """
    id: int = 0  # wird beim Speichern generiert, wenn 0
    round_id: int = 0  # wird beim Speichern generiert, wenn 0
    player_index: int = -1  # wird beim Speichern gesetzt
    player: PlayerEntity = field(default_factory=lambda: PlayerEntity())
    start_cards: Cards = field(default_factory=list)
    schupf_cards: Cards = field(default_factory=list)
    has_bomb: bool = False
    tichu_position: int = -3
    experience: int = 0  # wird durch den Aufruf von update_experience_and_win_rate aktualisiert
    win_rate: float = 0  # wird durch den Aufruf von update_experience_and_win_rate aktualisiert
    is_tichu_suicidal: bool = False  # wird beim Speichern berechnet
    is_tichu_premature: bool = False  # wird beim Speichern berechnet


@dataclass
class RoundEntity:
    """
    Entität für eine Runde.

    :ivar id: ID der Runde.
    :ivar game_id: ID der Partie.
    :ivar round_index: Index der Runde innerhalb der Partie.
    :ivar players: Die 4 Spieler dieser Runde.
    :ivar score_cum: Rundenergebnis (Team20, Team31) zu Beginn der Runde.
    :ivar wish_value: Der gewünschte Kartenwert (2 bis 14, -1 == kein Mahjong gespielt, 0 == ohne Wunsch).
    :ivar dragon_giver: Index des Spielers, der den Drachen verschenkt (-1 == Drache wird nicht verschenkt).
    :ivar dragon_recipient: Index des Spielers, der den Drachen bekommt (-1 == Drache wird nicht verschenkt).
    :ivar gift_relative_index: Wahl des Spielers, der den Drachen verschenkt (1 == rechte Gegner, 3 == linke Gegner, -1 == keine Wahl).
    :ivar is_phoenix_low: Gibt an, ob der Phönix in einer mehrdeutigen Kombination den niedrigeren Rang mimt.
    :ivar winner_index: Index des Spielers, der zuerst in der aktuellen Runde fertig wird (-1 == kein Spieler).
    :ivar winner_position: Position in der Historie, wo der erste Spieler fertig wird.
    :ivar loser_index: Index des Spielers, der in der aktuellen Runde als letztes übrig bleibt (-1 == kein Spieler).
    :ivar is_double_victory: Gibt an, ob die Runde durch einen Doppelsieg beendet wird.
    :ivar score: Rundenergebnis (Team20, Team31).
    :ivar score_diff: Punktedifferenz = Team20-Team31. Dies ist die Zielvariable des Values-Netzes.
    :ivar history: Spielzüge. Jeder Spielzug ist ein Tuple: Spieler-Index + Karten + Spieler-Index, der den Stich nach dem Zug kassiert (-1 == Stich nicht kassiert).
    :ivar error_code: ETL-Fehlercode.
    :ivar error_context: Im Fehlerfall der betroffene Abschnitt aus der Quelle, sonst None.
    """
    id: int = 0  # wird beim Speichern generiert, wenn 0
    game_id: int = 0  # wird beim Speichern generiert, wenn 0
    round_index: int = -1  # wird beim Speichern gesetzt
    players: List[PlayerRoundEntity] = field(default_factory=lambda: [PlayerRoundEntity(), PlayerRoundEntity(), PlayerRoundEntity(), PlayerRoundEntity()])
    score_cum: Tuple[int, int] = (0, 0)  # wird beim Speichern ermittelt
    wish_value: int = -1
    dragon_giver: int = -1
    dragon_recipient: int = -1
    gift_relative_index: int = -1  # wird beim Speichern ermittelt
    is_phoenix_low: bool = False
    winner_index: int = -1
    winner_position: int = -1
    loser_index: int = -1
    is_double_victory: bool = False
    score: Tuple[int, int] = (0, 0)
    score_diff: int = 0  # wird beim Speichern berechnet
    history: List[Tuple[int, Cards, int]] = field(default_factory=list)
    error_code: ETLErrorCode = ETLErrorCode.NO_ERROR
    error_context: Optional[str] = None


@dataclass
class GameEntity:
    """
    Entität für eine Partie.

    :ivar id: ID der Partie.
    :ivar rounds: Liste der Rundendaten dieser Partie.
    :ivar player_changed: True, wenn mindestens ein Spieler während der Partie wechselt.
    :ivar year: Jahr der Logdatei.
    :ivar month: Monat der Logdatei.
    :ivar error_code: ETL-Fehlercode (0 == kein Fehler).
    :ivar total_score: Endergebnis (Team20, Team31).
    :ivar winner_team: Das Gewinner-Team (20 == Team20, 31 == Team31, 0 == Unentschieden, -1 == Partie nicht beendet).
    :ivar num_rounds: Anzahl der gespielten Runden in dieser Partie.
    :ivar min_experience: Mindesterfahrung der Spieler dieser Partie (Anzahl der gespielten Partien bis zum Zeitpunkt dieser Partie).
    :ivar avg_tricks_per_round: Durchschnittliche Anzahl Stiche pro Runde.
    :ivar avg_turns_per_round: Durchschnittliche Anzahl Spielzüge pro Runde.
    """
    id: int = 0  # wird beim Speichern generiert, wenn 0
    rounds: List[RoundEntity] = field(default_factory=list)
    player_changed: bool = False  # wird beim Speichern ermittelt
    year: int = -1
    month: int = -1
    error_code: ETLErrorCode = ETLErrorCode.NO_ERROR
    # Aggregierte Daten (werden beim Speichern berechnet)
    total_score: Tuple[int, int] = (0, 0)
    winner_team: int = -1
    num_rounds: int = 0
    min_experience: int = 0
    avg_tricks_per_round: float = 0.0
    avg_turns_per_round: float = 0.0


# ------------------------------------------------------
# Partien nach den Regeln prüfen
# ------------------------------------------------------

def _can_score_be_ok(score: Tuple[int, int], announcements: List[int]) -> bool:
    """
    Prüft, ob der Score plausibel ist.

    :param score: Rundenergebnis (Team20, Team31)
    :param announcements: Tichu-Ansagen pro Spieler (0 == keine Ansage, 1 == einfaches Tichu, 2 == großes Tichu).
    :return: True, wenn der Score plausibel ist, sonst False.
    """
    # Punktzahl muss durch 5 teilbar sein.
    if score[0] % 5 != 0 or score[1] % 5 != 0:
        return False

    # Fälle durchspielen, wer zuerst fertig wurde
    sum_score = score[0] + score[1]
    for winner_index in range(4):
        bonus = sum([(100 if winner_index == i else -100) * announcements[i] for i in range(4)])
        if sum_score == bonus or sum_score == bonus + 200:  # normaler Sieg (die Karten ergeben in der Summe 0 Punkte) oder Doppelsieg
            return True
    return False


def _schupf(start_hands: List[List[str]], schupf_hands: List[List[str]]) -> List[List[str]]:
    """
    Ermittelt die Handkarten nach dem Schupfen.

    :param start_hands: Handkarten der vier Spieler vor dem Schupfen.
    :param schupf_hands: Die abgegebenen Tauschkarten der vier Spieler (an rechten Gegner, Partner, linken Gegner).
    :return: Die neuen Handkarten der vier Spieler nach dem Schupfen.
    """
    hands = []
    for player_index in range(4):  # Geber
        # Tauschkarten abgeben.
        start_card_labels = start_hands[player_index]
        given_card_labels = schupf_hands[player_index]
        remaining_card_labels = [label for label in start_card_labels if label not in given_card_labels]
        # Tauscharten aufnehmen.
        received_card_labels = [
            schupf_hands[(player_index + 1) % 4][2],
            schupf_hands[(player_index + 2) % 4][1],
            schupf_hands[(player_index + 3) % 4][0],
        ]
        hands.append(remaining_card_labels + received_card_labels)
    return hands


def validate_bswlog(bw_log: BSWLog) -> GameEntity:
    """
    Validiert die geparsten Runden einer Partie auf Plausibilität.

    Der erste zutreffende Fehler wird dokumentiert.

    :param bw_log: Die geparste Logdatei (eine Partie, muss mindestens eine Runde enthalten).
    :return: Die validierten Daten der Partie.
    """
    if len(bw_log) == 0:
        raise ValueError("Logdatei muss mindestens eine Runde enthalten.")

    r = bw_log[0]
    g = GameEntity(id=r.game_id, year=r.year, month=r.month)

    for log_entry in bw_log:
        error_code = ETLErrorCode.NO_ERROR

        # Karten aufsplitten
        grand_hands: List[List[str]] = []
        start_hands: List[List[str]] = []
        schupf_hands: List[List[str]] = []
        for player_index in range(4):
            grand_hands.append(log_entry.grand_tichu_hands[player_index].split(" "))
            start_hands.append(log_entry.start_hands[player_index].split(" "))
            schupf_hands.append(log_entry.schupf_hands[player_index].split(" "))

        # Handkarten prüfen
        for player_index in range(4):
            grand_card_labels = grand_hands[player_index]
            start_card_labels = start_hands[player_index]
            schupf_card_labels = schupf_hands[player_index]

            # Grand-Hand-Karten
            if not validate_cards(log_entry.grand_tichu_hands[player_index]):  # Kartenlabel
                error_code = ETLErrorCode.INVALID_CARD_LABEL
                break
            elif len(grand_card_labels) != 8:  # Anzahl
                error_code = ETLErrorCode.INVALID_CARD_COUNT
                break
            elif len(set(grand_card_labels)) != 8:  # Duplikate
                error_code = ETLErrorCode.DUPLICATE_CARD
                break
            elif any(label not in start_card_labels for label in grand_card_labels):  # sind Handkarten?
                error_code = ETLErrorCode.CARD_NOT_IN_HAND
                break

            # Startkarten
            elif not validate_cards(log_entry.start_hands[player_index]):  # Kartenlabel
                error_code = ETLErrorCode.INVALID_CARD_LABEL
                break
            elif len(start_card_labels) != 14:  # Anzahl
                error_code = ETLErrorCode.INVALID_CARD_COUNT
                break
            elif len(set(start_card_labels)) != 14:  # Duplikate
                error_code = ETLErrorCode.DUPLICATE_CARD
                break

            # Tauschkarten
            elif not validate_cards(log_entry.schupf_hands[player_index]):  # Kartenlabel
                error_code = ETLErrorCode.INVALID_CARD_LABEL
                break
            elif len(schupf_card_labels) != 3:  # Anzahl
                error_code = ETLErrorCode.INVALID_CARD_COUNT
                break
            elif len(set(schupf_card_labels)) != 3:  # Duplikate
                error_code = ETLErrorCode.DUPLICATE_CARD
                break
            elif any(label not in start_card_labels for label in schupf_card_labels):  # sind Handkarten?
                error_code = ETLErrorCode.CARD_NOT_IN_HAND
                break

        # Sind alle Karten verteilt und keine mehrfach vergeben?
        if error_code == ETLErrorCode.NO_ERROR:
            if len(set(start_hands[0] + start_hands[1] + start_hands[2] + start_hands[3])) != 56:
                error_code = ETLErrorCode.DUPLICATE_CARD

        # Handkarten nach dem Schupfen ermitteln
        hands = _schupf(start_hands, schupf_hands)
        num_hand_cards = [14, 14, 14, 14]

        # Kombinationsmöglichkeiten berechnen und die Bombenblätter markieren
        combinations = []
        has_bombs = []
        for player_index in range(4):
            card_labels = hands[player_index]
            combis = build_combinations([parse_card(label) for label in card_labels])
            combinations.append(combis)
            has_bombs.append(True if combis and combis[0][1][0] == CombinationType.BOMB else False)

        # Startspieler ermitteln
        current_turn_index = -1
        for player_index in range(4):
            if "Ma" in hands[player_index]:
                current_turn_index = player_index
                break

        # Historie bereinigen:
        # Leider wird nicht geloggt, wer den Stich kassiert. Stattdessen "passt" der Spieler in dem Moment des Kassierens :-(
        # Daher baue ich eine neue Historie auf, die festhält, wer den Stich kassiert, ohne überflüssiges Passen.
        history = []

        trick_owner_index = -1
        trick_combination = CombinationType.PASS, 0, 0
        trick_points = 0
        points = [0, 0, 0, 0]
        played_card_labels = []
        first_pos = [-1, -1, -1, -1]  # die erste Position in der Historie, in der der Spieler Karten ausspielt
        tichu_positions = [log_entry.tichu_positions[i] for i in range(4)]
        trick_alternative_rank = 0  # Alternativer Rang des Stiches bei einer mehrdeutigen Kombination (zw. 2 und 14)
        is_phoenix_low = False  # True, wenn der Phönix in der mehrdeutigen Kombination den niedrigeren Rang mimt
        wish_value = -1
        dragon_giver= -1  # Index des Spielers, der den Drachen verschenkt hat
        winner_index = -1
        winner_position = -1  # Position in der Historie, wo der erste Spieler fertig wurde
        loser_index = -1
        is_round_over = False
        is_double_victory = False
        history_too_long = False
        for player_index, card_str in log_entry.history:  # card_str ist z.B. "B2 S2 R2" für Karten ausgespielt oder "" für passen
            if is_round_over:
                # Runde ist vorbei, aber es gibt noch weitere Einträge in der Historie
                if card_str == "":
                    continue  # Passen am Ende der Runde ignoriere ich
                history_too_long = True
                break

            if card_str == "":
                # Falls alle Mitspieler zuvor gepasst haben, schaut der Spieler jetzt auf seinen eigenen Stich und kann diesen abräumen.
                if player_index == trick_owner_index and trick_combination != (CombinationType.SINGLE, 1, 0):  # der Hund bleibt liegen
                    # Stich kassieren
                    if trick_combination[2] == 15:  # der Drache hat den Stich gewonnen
                        dragon_giver = trick_owner_index
                        trick_collector_index = log_entry.dragon_recipient
                    else:
                        trick_collector_index = trick_owner_index
                    history[-1] = history[-1][0], history[-1][1], trick_collector_index
                    points[trick_collector_index] += trick_points
                    trick_points = 0
                    trick_combination = CombinationType.PASS, 0, 0
                    trick_owner_index = -1
                    # tichu_positions anpassen, da dieser Eintrag übersprungen wird
                    for i in range(4):
                        if tichu_positions[i] >= len(history):
                            tichu_positions[i] -= 1
                    continue # nächsten Eintrag in der Historie lesen

                # Spieler hat gepasst

                # Spielzug in die Historie schreiben
                history.append((player_index, [], -1))

                # Im Anspiel gepasst?
                if trick_owner_index == -1:
                    error_code = ETLErrorCode.PASS_NOT_POSSIBLE
                    break

                # Wunsch beachtet?
                if wish_value > 0:
                    action_space = build_action_space(combinations[player_index], trick_combination, wish_value)
                    if action_space[0][1][0] != CombinationType.PASS:  # Wunsch wurde nicht beachtet!
                        error_code = ETLErrorCode.WISH_NOT_FOLLOWED
                        break

                # Prüfen, ob der Spieler dran war
                if player_index != current_turn_index:
                    if error_code == ETLErrorCode.NO_ERROR:
                        error_code = ETLErrorCode.PLAYER_NOT_ON_TURN
                    break
            else:
                # Spieler hat Karten gespielt

                # Die erste Position für jeden Spieler merken
                if first_pos[player_index] == -1:
                    first_pos[player_index] = len(history)

                # Kartenlabel bekannt?
                card_labels = card_str.split(" ")
                if not validate_cards(card_str):
                    if error_code == ETLErrorCode.NO_ERROR:
                        error_code = ETLErrorCode.INVALID_CARD_LABEL
                    history.append((player_index, [], -1))
                    break

                # Spielzug in die Historie schreiben
                cards = [parse_card(label) for label in card_labels]
                history.append((player_index, cards, -1))

                # Karten prüfen
                if len(card_labels) != len(set(card_labels)):  # Duplikate?
                    if error_code == ETLErrorCode.NO_ERROR:
                        error_code = ETLErrorCode.DUPLICATE_CARD
                    break
                elif any(label not in hands[player_index] for label in card_labels):  # gehören die Karten zur Hand?
                    if error_code == ETLErrorCode.NO_ERROR:
                        error_code = ETLErrorCode.CARD_NOT_IN_HAND
                    break
                elif any(label in played_card_labels for label in card_labels):  # bereits gespielt?
                    if error_code == ETLErrorCode.NO_ERROR:
                        error_code = ETLErrorCode.CARD_ALREADY_PLAYED
                    break

                # Gespielte Karten merken
                played_card_labels += card_labels

                # Kombination prüfen
                combination = get_trick_combination(cards, trick_combination[2])
                action_space = build_action_space(combinations[player_index], trick_combination, wish_value)
                if not any(set(cards) == set(playable_cards) for playable_cards, _playable_combination in action_space):
                    if wish_value > 0 and is_wish_in(wish_value, action_space[0][0]):
                        if error_code == ETLErrorCode.NO_ERROR:
                            error_code = ETLErrorCode.WISH_NOT_FOLLOWED  # Wunsch wurde nicht beachtet
                        break
                    elif trick_alternative_rank and combination[0] == trick_combination[0] and combination[1] == trick_combination[1] and combination[2] > trick_alternative_rank:
                        # Der Rang des Stichs ist mehrdeutig. Meine Engine ordnet den Phönix automatisch dem höheren Rang zu.
                        # Offensichtlich hat der Spieler auf Brettspielwelt aber den kleineren Rang gewählt.
                        is_phoenix_low = True  # Phönix mimt den niedrigeren Rang
                    else:
                        if error_code == ETLErrorCode.NO_ERROR:
                            error_code = ETLErrorCode.COMBINATION_NOT_PLAYABLE
                        break

                # Wenn kein Anspiel ist, kann das Zugrecht durch eine Bombe erobert werden
                if trick_owner_index != -1 and combination[0] == CombinationType.BOMB:
                    current_turn_index = player_index

                # Prüfen, ob der Spieler dran war
                if player_index != current_turn_index:
                    if error_code == ETLErrorCode.NO_ERROR:
                        error_code = ETLErrorCode.PLAYER_NOT_ON_TURN
                    break

                # Handkarten aktualisieren
                hands[player_index] = [label for label in hands[player_index] if label not in card_labels]
                num_hand_cards[player_index] -= len(card_labels)
                combinations[player_index] = build_combinations([parse_card(label) for label in hands[player_index]])

                # Stich aktualisieren
                trick_points += sum_card_points(cards)
                trick_combination = combination
                trick_owner_index = player_index

                # Der Rang ist mehrdeutig, wenn beim Fullhouse der Phönix in der Mitte liegt oder bei der Straße am Ende.
                if combination[0] == CombinationType.FULLHOUSE and cards[2][0] == 16:
                    trick_alternative_rank = cards[4][0]  # Rang des Fullhouses, würde der Phönix zum rechten Pärchen gehören
                elif combination[0] == CombinationType.STREET and cards[0][0] == 16 and cards[-1][0] > 2:
                    trick_alternative_rank = cards[1][0]  # Rang der Straße, wäre der Phönix am Straßenanfang einsortiert
                else:
                    trick_alternative_rank = 0

                # Wunsch erfüllt?
                if wish_value > 0 and is_wish_in(wish_value, cards):
                    wish_value = 0

                # Runde vorbei?
                if num_hand_cards[player_index] == 0:
                    finished_players = num_hand_cards.count(0)
                    if finished_players == 1:
                        winner_index = player_index
                        winner_position = len(history) - 1
                    elif finished_players == 2:
                        if num_hand_cards[(player_index + 2) % 4] == 0:
                            is_double_victory = True
                            is_round_over = True
                    else:
                        is_round_over = True
                        for i in range(4):
                            if num_hand_cards[i] > 0:
                                loser_index = i
                                break
                    # Falls die Runde vorbei ist, zum nächsten Eintrag in der Historie springen.
                    # Dürfte es nicht mehr geben ud somit den Schleifendurchlauf beenden.
                    if is_round_over:
                        continue

                # Falls ein Mahjong ausgespielt wurde, kann der Spieler sich einen Kartenwert wünschen.
                if 'Ma' in card_labels:
                    wish_value = log_entry.wish_value

            # Nächsten Spieler ermitteln
            if trick_combination == (CombinationType.SINGLE, 1, 0) and trick_owner_index == current_turn_index:
                current_turn_index = (current_turn_index + 2) % 4
            else:
                current_turn_index = (current_turn_index + 1) % 4

            # Spieler ohne Handkarten überspringen (für diese gibt es keine Logeinträge)
            while num_hand_cards[current_turn_index] == 0:
                # Wenn der Spieler auf seinen eigenen Stich schaut, kassiert er ihn, selbst wenn er keine Handkarten mehr hat.
                if current_turn_index == trick_owner_index and trick_combination != (CombinationType.SINGLE, 1, 0):  # der Hund bleibt liegen
                    # Stich kassieren
                    if trick_combination[2] == 15:  # der Drache hat den Stich gewonnen
                        dragon_giver = trick_owner_index
                        trick_collector_index = log_entry.dragon_recipient
                    else:
                        trick_collector_index = trick_owner_index
                    history[-1] = history[-1][0], history[-1][1], trick_collector_index
                    points[trick_collector_index] += trick_points
                    trick_points = 0
                    trick_combination = CombinationType.PASS, 0, 0
                    trick_owner_index = -1
                current_turn_index = (current_turn_index + 1) % 4

        # Historie zu kurz oder zu lang?
        if not is_round_over:
            if error_code == ETLErrorCode.NO_ERROR:
                error_code = ETLErrorCode.HISTORY_TOO_SHORT
        elif history_too_long:
            if error_code == ETLErrorCode.NO_ERROR:
                error_code = ETLErrorCode.HISTORY_TOO_LONG

        # Runde ist beendet

        # letzten Stich kassieren
        if trick_combination[2] == 15:  # der Drache hat den Stich gewonnen
            dragon_giver = trick_owner_index
            trick_collector_index = log_entry.dragon_recipient
        else:
            trick_collector_index = trick_owner_index
        history[-1] = history[-1][0], history[-1][1], trick_collector_index
        points[trick_collector_index] += trick_points

        # Empfänger des Drachens prüfen
        if dragon_giver != -1 and log_entry.dragon_recipient == -1:
            # Drache hat Stich gewonnen, wurde aber nicht verschenkt
            cards = history[-1][1]
            if not (len(cards) == 1 and cards[0] == CARD_DRA and is_double_victory):  # Ausnahme: Drache im letzten Stich führt zum Doppelsieg (dann wird der Drache nicht verschenkt, weil egal)
                if error_code == ETLErrorCode.NO_ERROR:
                    error_code = ETLErrorCode.DRAGON_NOT_GIVEN
        elif dragon_giver != -1 and log_entry.dragon_recipient not in [(dragon_giver + 1) % 4, (dragon_giver + 3) % 4]:
            # Drache hat Stich gewonnen, wurde aber an das eigene Team verschenkt
            if error_code == ETLErrorCode.NO_ERROR:
                error_code = ETLErrorCode.DRAGON_GIVEN_TO_OWN_TEAM
        elif dragon_giver == -1 and log_entry.dragon_recipient != -1:
            # Drache hat keinen Stich gewonnen, wurde aber verschenkt
            if error_code == ETLErrorCode.NO_ERROR:
                error_code = ETLErrorCode.DRAGON_GIVEN_WITHOUT_BEAT

        # Falls der Mahjong gespielt wurde, aber kein Wunsch geäußert wurde (was legitim ist), 0 für "ohne Wunsch" eintragen.
        wish_value = log_entry.wish_value
        if wish_value == -1:
            if "Ma" in played_card_labels:
                log_entry.wish_value = 0
            else:
                error_code = ETLErrorCode.WISH_WITHOUT_MAHJONG

        # Position der Tichu-Ansage prüfen
        for player_index in range(4):
            if tichu_positions[player_index] > first_pos[player_index]:
                # Wenn die Ansage direkt nach dem ersen Zug erfolgt, lassen wir es gelten, ansonst ist es ein Fehler.
                if tichu_positions[player_index] - first_pos[player_index] > 1:
                    if error_code == ETLErrorCode.NO_ERROR:
                        error_code = ETLErrorCode.ANNOUNCEMENT_NOT_POSSIBLE
                # Position korrigieren
                tichu_positions[player_index] = first_pos[player_index]

        # Endwertung der Runde
        if is_double_victory:
            # Doppelsieg! Das Gewinnerteam kriegt 200 Punkte. Die Gegner nichts.
            points = [0, 0, 0, 0]
            points[winner_index] = 200
        elif loser_index >= 0:
            # a) Der letzte Spieler gibt seine Handkarten an das gegnerische Team.
            leftover_points = 100 - sum_card_points([parse_card(label) for label in played_card_labels])
            points[(loser_index + 1) % 4] += leftover_points
            # b) Der letzte Spieler übergibt seine Stiche an den Spieler, der zuerst fertig wurde.
            points[winner_index] += points[loser_index]
            points[loser_index] = 0
        else:
            # Rundenergebnis aufgrund Fehler im Spielverlauf nicht berechenbar
            points = [0, 0, 0, 0]

        # Bonus für Tichu-Ansage
        for player_index in range(4):
            if tichu_positions[player_index] != -3:
                bonus = 200 if tichu_positions[player_index] == -2 else 100
                points[player_index] += bonus if player_index == winner_index else -bonus

        # Rundenergebnis mit dem geloggten Eintrag vergleichen
        score = points[2] + points[0], points[3] + points[1]
        if score != log_entry.score:
            if error_code == ETLErrorCode.NO_ERROR:
                # Wer hat Tichu angesagt?
                announcements = [0, 0, 0, 0]
                for player_index in range(4):
                    if log_entry.tichu_positions[player_index] != -3:
                        announcements[player_index] = 2 if log_entry.tichu_positions[player_index] == -2 else 1
                if not _can_score_be_ok(log_entry.score, announcements):
                    error_code = ETLErrorCode.SCORE_NOT_POSSIBLE
                else:
                    error_code = ETLErrorCode.SCORE_MISMATCH

        # Spielerliste prüfen
        player_names = []
        for player_index in range(4):
            # Spielernamen generieren, wenn er nicht vorhanden ist (oder nur aus Leerzeichen besteht)
            name = log_entry.player_names[player_index]
            if name == "":
                name = f"Noname-{log_entry.game_id}"

            # Sicherstellen, dass der Name eindeutig ist.
            i = 1
            while name in player_names:
                i += 1
                name = f"{log_entry.player_names[player_index]} ({i})"
            player_names.append(name)

        # Startkarten so sortieren, dass erst die Grand-Tichu-Karten aufgelistet sind
        sorted_start_hands: List[Cards] = [[], [], [], []]
        if error_code != ETLErrorCode.INVALID_CARD_LABEL:
            for player_index in range(4):
                grand_card_labels = grand_hands[player_index]
                start_card_labels = start_hands[player_index]
                remaining_card_labels = [label for label in start_card_labels if label not in grand_card_labels]
                sorted_grand_cards = sorted([parse_card(label) for label in grand_card_labels], reverse=True)
                sorted_remaining_cards = sorted([parse_card(label) for label in remaining_card_labels], reverse=True)
                sorted_start_hands[player_index] = sorted_grand_cards + sorted_remaining_cards

        # Labels der Schupfkarten umwandeln
        given_schupf_hands: List[Cards] = [[], [], [], []]
        if error_code != ETLErrorCode.INVALID_CARD_LABEL:
            for player_index in range(4):
                schupf_card_labels = schupf_hands[player_index]
                given_schupf_hands[player_index] = [parse_card(label) for label in schupf_card_labels]

        players = []
        for player_index in range(4):
            players.append(PlayerRoundEntity(
                player_index=player_index,
                player=PlayerEntity(name=player_names[player_index]),
                start_cards=sorted_start_hands[player_index],
                schupf_cards=given_schupf_hands[player_index],
                has_bomb=has_bombs[player_index],
                tichu_position=tichu_positions[player_index],
            ))

        g.rounds.append(RoundEntity(
            game_id=log_entry.game_id,
            round_index=log_entry.round_index,
            players=players,
            wish_value=wish_value,
            dragon_giver=dragon_giver,
            dragon_recipient=log_entry.dragon_recipient,
            is_phoenix_low=is_phoenix_low,
            winner_index=winner_index,
            winner_position=winner_position,
            loser_index=loser_index,
            is_double_victory=is_double_victory,
            score=score,
            history=history,
            error_code=error_code,
            error_context=log_entry.content if error_code != ETLErrorCode.NO_ERROR else None,
        ))

    return g


# ------------------------------------------------------
# Datenbank
# ------------------------------------------------------

def serialize_cards(cards: Cards) -> str:
    """
    Serialisiert die Karten zu einem String.

    :param cards: Die Karten.
    :return: Kartenlabels ohne Leerzeichen.
    """
    return "".join([stringify_card(card) for card in cards])


def serialize_history(history: List[Tuple[int, Cards, int]]) -> str:
    """
    Serialisiert die Historie.

    :param history: Die Historie als Liste.
    :return: Historie als String, z.B "3:R6R3Ph|2|3:R6R3Ph;0|2;3".
    """
    turns = []
    for player_index, cards, trick_collector_index in history:
        turn = f"{player_index}"
        if cards:
            turn += f":{serialize_cards(cards)}"
        if trick_collector_index != -1:
            turn += f";{trick_collector_index}"
        turns.append(turn)
    return "|".join(turns)


class TichuDatabase:
    """
    Die SQLite-Datenbank mit den Partien.
    """

    def __init__(self, database: str):
        """
        Öffnet die Datenbank. Gibt es sie noch nicht, wird sie mit ihren Tabellen angelegt.

        :param database: Die SQLite-Datenbankdatei.
        """
        db_exists = os.path.exists(database)
        os.makedirs(os.path.dirname(os.path.abspath(database)), exist_ok=True)
        self._conn = sqlite3.connect(database)
        """Die Datenbankverbindung."""

        if not db_exists:
            self.create_tables()

    def commit(self):
        """
        Übernimmt alle ausstehenden Transaktionen.
        """
        self._conn.commit()

    def close(self):
        """
        Schließt die Datenbankverbindung.
        """
        self._conn.close()

    def create_tables(self):
        """
        Erstellt die Tabellen in der SQLite-Datenbank, falls sie nicht existieren.
        """
        cursor = self._conn.cursor()

        # Tabelle für Spieler

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS players (
                id                          INTEGER PRIMARY KEY AUTOINCREMENT,
                name                        TEXT    NOT NULL   -- Der eindeutige Name des Spielers
            );
        """)

        cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_players_name ON players (name);")

        # Zuordnungstabelle zwischen Spielern und Runden
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS players_rounds (
                id                          INTEGER PRIMARY KEY AUTOINCREMENT,
                round_id                    INTEGER NOT NULL,   -- ID der Runde
                player_index                INTEGER NOT NULL,   -- Index des Spielers innerhalb der Runde (0, 1, 2, 3)
                player_id                   INTEGER NOT NULL,   -- ID des Spielers
                start_cards                 TEXT    NOT NULL,   -- Handkarten vor dem Schupfen (ohne Leerzeichen)
                schupf_cards                TEXT    NOT NULL,   -- Abgegebene Tauschkarten (ohne Leerzeichen)
                has_bomb                    INTEGER NOT NULL,   -- 1 == Bombenblatt, 0 == keine Bombe auf der Hand
                tichu_position              INTEGER NOT NULL,   -- Tichu-Ansage-Position in der History (-3 == kein Tichu, -2 == großes Tichu, -1 == während des Schupfens)
                experience                  INTEGER NOT NULL DEFAULT 0,   -- Bisherige Erfahrung (Anzahl gespielter Partien) des Spielers vor dieser Partie
                win_rate                    REAL    NOT NULL DEFAULT 0,   -- Bisherige Gewinnrate des Spielers vor dieser Partie
                is_tichu_suicidal           INTEGER NOT NULL,   -- 1 == Tichu angesagt, obwohl ein Mitspieler fertig war, 0 == sonst
                is_tichu_premature          INTEGER NOT NULL,   -- 1 == Tichu angesagt, ohne direkt danach Karten auszuspielen, 0 == sonst
                FOREIGN KEY (round_id)      REFERENCES rounds(id),
                FOREIGN KEY (player_id)     REFERENCES players(id)
            );
        """)

        cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_players_rounds_round_id_player_index ON players_rounds (round_id, player_index);")
        cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_players_rounds_player_id_round_id ON players_rounds (player_id, round_id);")

        # Tabelle für Runden

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rounds (
                id                          INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id                     INTEGER NOT NULL,   -- ID der Partie
                round_index                 INTEGER NOT NULL,   -- Index der Runde innerhalb der Partie (0, 1, 2, ...)
                score_cum_20                INTEGER NOT NULL,   -- Rundenergebnis Team 20 zu Beginn der Runde
                score_cum_31                INTEGER NOT NULL,   -- Rundenergebnis Team 31 zu Beginn der Runde
                wish_value                  INTEGER NOT NULL,   -- Gewünschter Kartenwert (2–14, -1 = kein Mahjong gespielt, 0 = ohne Wunsch)
                dragon_giver                INTEGER NOT NULL,   -- Index des Spielers, der den Drachen verschenkt (-1 == Drache wurde nicht verschenkt)
                dragon_recipient            INTEGER NOT NULL,   -- Index des Spielers, der den Drachen bekommt (-1 == Drache wurde nicht verschenkt)
                gift_relative_index         INTEGER NOT NULL,   -- Wahl des Spielers, der den Drachen verschenkt (1 == rechter Gegner, 3 == linker Gegner, -1 = keine Wahl)
                is_phoenix_low              INTEGER NOT NULL,   -- 1 == Der Phönix mimt in der mehrdeutigen Kombination den niedrigeren Rang, 0 == Phönix mimt den höheren Rang (sofern er gespielt wird)
                winner_index                INTEGER NOT NULL,   -- Index des Spielers, der als Erster ausspielt (-1 = niemand)
                winner_position             INTEGER NOT NULL,   -- Position in der Historie, wo der erste Spieler fertig wird
                loser_index                 INTEGER NOT NULL,   -- Index des Spielers, der als Letzter übrig bleibt (-1 = niemand)
                is_double_victory           INTEGER NOT NULL,   -- 1 == Doppelsieg, 0 == normales Ende
                score_20                    INTEGER NOT NULL,   -- Rundenergebnis Team 20
                score_31                    INTEGER NOT NULL,   -- Rundenergebnis Team 31
                score_diff                  INTEGER NOT NULL,   -- Punktedifferenz = Team20-Team31. Dies ist die Zielvariable des Values-Netzes
                history                     TEXT    NOT NULL,   -- Spielzüge [(Spieler, Karten, Stichnehmer), …], z.B 3:R6R3Ph|2|3:R6R3Ph;0|2;3
                error_code                  INTEGER NOT NULL,   -- Fehlercode der Runde (0 == kein Fehler)
                error_context               TEXT,               -- Betroffener Abschnitt aus der Quelle (NULL, wenn kein Fehler)
                FOREIGN KEY (game_id)       REFERENCES games(id)
            );
        """)

        cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_rounds_game_id_round_index ON rounds (game_id, round_index);")

        # Tabelle für Partien

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS games (
                id                          INTEGER PRIMARY KEY AUTOINCREMENT,
                player_changed              BOOLEAN NOT NULL,   -- True, wenn mindestens ein Spieler wechselt
                log_year                    INTEGER NOT NULL,   -- Jahr der Logdatei
                log_month                   INTEGER NOT NULL,   -- Monat der Logdatei
                error_code                  INTEGER NOT NULL,   -- Fehlercode der Partie (0 == kein Fehler)
                -- Aggregierte Daten
                total_score_20              INTEGER NOT NULL,   -- Endergebnis Team 20
                total_score_31              INTEGER NOT NULL,   -- Endergebnis Team 31
                winner_team                 INTEGER NOT NULL,   -- Gewinner-Team (20 == Team 20, 31 == Team 31, 0 == Unentschieden, -1 == Partie nicht beendet)
                num_rounds                  INTEGER NOT NULL,   -- Anzahl der gespielten Runden
                min_experience              INTEGER NOT NULL DEFAULT 0,   -- Mindesterfahrung der Spieler dieser Partie (Anzahl der gespielten Partien bis zum Zeitpunkt dieser Partie)
                avg_tricks_per_round        REAL NOT NULL,      -- Durchschnittliche Anzahl Stiche pro Runde
                avg_turns_per_round         REAL NOT NULL       -- Durchschnittliche Anzahl Spielzüge pro Runde
            );
        """)

        # Mapping-Tabelle für Error-Codes

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS errors (
                code                        INTEGER PRIMARY KEY,
                name                        TEXT NOT NULL,
                description                 TEXT NOT NULL
            );
        """)

        self._create_error_codes()

        self.commit()

    def _create_error_codes(self):
        """
        Füllt die Mapping-Tabelle mit Fehlercodes.
        """
        descriptions = get_error_descriptions()
        cursor = self._conn.cursor()
        for code in ETLErrorCode:
            cursor.execute("SELECT code FROM errors WHERE code = ?", (code.value,))
            result = cursor.fetchone()
            if result:
                cursor.execute("UPDATE errors SET name=?, description=? WHERE code = ?", (code.name, descriptions[code], code.value))
            else:
                cursor.execute("INSERT INTO errors (code, name, description) VALUES (?, ?, ?)", (code.value, code.name, descriptions[code]))

    def create_indexes(self):
        """
        Erstellt Indizes für die Tabellen in der SQLite-Datenbank zur Beschleunigung typischer Abfragen.
        """
        cursor = self._conn.cursor()

        # players_rounds
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_players_rounds_win_rate ON players_rounds (win_rate);")

        # rounds
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_rounds_error_code ON rounds (error_code);")

        # games
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_games_error_player_experience ON games (error_code, player_changed, min_experience);")

        self.commit()

    def save_game(self, game: GameEntity):
        """
        Speichert eine Partie in der Datenbank.

        :param game: Die Daten der Partie (mutable). Die IDs werden aktualisiert.
        """
        if len(game.rounds) == 0:
            raise ValueError(f"Die Partie {game.id} hat keine Runden.")

        # Spieler dieser Partie speichern
        players: List[PlayerEntity] = []
        for round_index, r in enumerate(game.rounds):  # alle Runden durchlaufen...
            if len(r.players) != 4:
                raise ValueError(f"Die Runde {r.id} hat keine 4 Spieler.")
            for player_index, pr in enumerate(r.players):  # alle Spieler dieser Runde durchlaufen...
                if round_index == 0:
                    # initiale Runde
                    pr.player.id = self._save("players", {"name": pr.player.name}, {})
                    players.append(pr.player)
                elif pr.player.name != players[player_index].name:
                    # es gab einen Spielerwechsel
                    pr.player.id = self._save("players", {"name": pr.player.name}, {})
                    players[player_index] = pr.player
                    game.player_changed = True
                else:
                    # derselbe Spieler wie in der vorherigen Runde
                    pr.player.id = players[player_index].id

        # Kumulative Scores berechnen
        score_cum = 0, 0
        for r in game.rounds:
            r.score_cum = score_cum
            score_cum = score_cum[0] + r.score[0], score_cum[1] + r.score[1]

        # Endergebnis übernehmen
        game.total_score = score_cum

        #  Gewinner-Team ermitteln
        if game.total_score[0] >= 1000 or game.total_score[1] >= 1000:
            game.winner_team = 20 if game.total_score[0] > game.total_score[1] else 31 if game.total_score[0] < game.total_score[1] else 0
        else:
            game.winner_team = -1

        # Fehlercode für die Partie bestimmen
        if game.total_score[0] < 1000 and game.total_score[1] < 1000:
            game.error_code = ETLErrorCode.GAME_NOT_FINISHED
        elif any(r.score_cum[0] >= 1000 or r.score_cum[1] >= 1000 for r in game.rounds):
            game.error_code = ETLErrorCode.GAME_OVERPLAYED
        elif any(r.error_code != ETLErrorCode.NO_ERROR for r in game.rounds):
            game.error_code = ETLErrorCode.ROUND_FAILED

        # Weitere Analyse-Daten aggregieren
        game.num_rounds = len(game.rounds)
        game.avg_tricks_per_round = sum(sum(1 for turn in r.history if turn[2] != -1) for r in game.rounds) / game.num_rounds if game.num_rounds > 0 else 0.0
        game.avg_turns_per_round = sum(len(r.history) for r in game.rounds) / game.num_rounds if game.num_rounds > 0 else 0.0

        # Partie speichern
        self._save("games", {"id": game.id}, {
            "player_changed": game.player_changed,
            "log_year": game.year, "log_month": game.month,
            "error_code": game.error_code.value,
            "total_score_20": game.total_score[0], "total_score_31": game.total_score[1], "winner_team": game.winner_team,
            "num_rounds": game.num_rounds,
            "avg_tricks_per_round": game.avg_tricks_per_round, "avg_turns_per_round": game.avg_turns_per_round,
        })

        # Runden dieser Partie speichern
        for round_index, r in enumerate(game.rounds):
            r.id = self._save("rounds", {"game_id": game.id, "round_index": round_index}, {
                "score_cum_20": r.score_cum[0], "score_cum_31": r.score_cum[1],
                "wish_value": r.wish_value,
                "dragon_giver": r.dragon_giver, "dragon_recipient": r.dragon_recipient,
                "gift_relative_index": (r.dragon_recipient - r.dragon_giver + 4) % 4,
                "is_phoenix_low": r.is_phoenix_low,
                "winner_index": r.winner_index, "winner_position": r.winner_position, "loser_index": r.loser_index,
                "is_double_victory": r.is_double_victory,
                "score_20": r.score[0], "score_31": r.score[1], "score_diff": r.score[0] - r.score[1],
                "history": serialize_history(r.history),
                "error_code": r.error_code.value, "error_context": r.error_context,
            })

        # Zuordnungen zwischen Spielern und Runden speichern
        for r in game.rounds:
            for player_index, pr in enumerate(r.players):
                # Flags, ob jemand ein dummes Tichu angesagt hat
                is_suicidal = is_premature = False
                if pr.tichu_position >= 0:
                    is_suicidal = pr.tichu_position > r.winner_position >= 0
                    turn_player_index, turn_cards, _ = r.history[pr.tichu_position]
                    is_premature = turn_player_index != player_index or not turn_cards
                self._save("players_rounds", {"round_id": r.id, "player_index": player_index}, {
                    "player_id": pr.player.id,
                    "start_cards": serialize_cards(pr.start_cards), "schupf_cards": serialize_cards(pr.schupf_cards),
                    "has_bomb": pr.has_bomb,
                    "tichu_position": pr.tichu_position,
                    "is_tichu_suicidal": is_suicidal, "is_tichu_premature": is_premature,
                })

    def _save(self, table: str, key: Dict, values: Dict) -> int:
        """
        Aktualisiert einen Datensatz oder fügt ihn hinzu, wenn es ihn noch nicht gibt.

        :param table: Name der Tabelle.
        :param key: Spalten und Werte, die den Datensatz eindeutig bestimmen.
        :param values: Die übrigen Spalten und Werte.
        :return: Die ID des Datensatzes.
        """
        cursor = self._conn.cursor()
        row = cursor.execute(f"SELECT id FROM {table} WHERE {' AND '.join(f'{name} = ?' for name in key)}",
                             (*key.values(),)).fetchone()
        if row:
            if values:
                cursor.execute(f"UPDATE {table} SET {', '.join(f'{name} = ?' for name in values)} WHERE id = ?",
                               (*values.values(), row[0]))
            return row[0]
        columns = key | values
        cursor.execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                       (*columns.values(),))
        return cursor.lastrowid

    def update_experience_and_win_rate(self):
        """
        Durchläuft alle Partien chronologisch und aktualisiert:
        1. games.min_experience: Die Mindesterfahrung der Mitspieler dieser Partie.
        2. players_rounds.experience: Die bisherige Erfahrung des Spielers vor dieser Partie.
        3. players_rounds.win_rate: Die bisherige Gewinnrate des Spielers vor dieser Partie.

        Es werden nur fehlerfreie Partien ohne Spielerwechsel für die Erfahrung und für die Gewinnrate gezählt.
        """
        loop_cursor = self._conn.cursor()
        cursor = self._conn.cursor()

        # Dictionaries, um den Zustand jedes Spielers im Speicher zu halten (schneller als DB-Abfragen)
        experience_per_player = {}
        wins_per_player = {}

        try:
            # Anzahl Partien ermitteln
            cursor.execute("SELECT COUNT(*) FROM games")
            row = cursor.fetchone()
            total = row[0] if row else 0

            # Partien durchlaufen...
            loop_counter = 0
            loop_cursor.execute("SELECT id, player_changed, error_code, winner_team FROM games ORDER BY id")
            for g in tqdm(loop_cursor, total=total, unit=" Partien", desc="Spielerfahrung aktualisieren"):
                game_id = g[0]
                player_changed = g[1]
                error_code = g[2]
                winner_team = g[3]

                # Mindesterfahrung für die Partie speichern und für jede Runde die aktuelle Erfahrung und die Gewinnrate der Spieler festhalten.
                min_experience = total  # Mindesterfahrung für die games-Tabelle (Initialisieren mit dem höchstmöglichen Wert)
                batch_update = []  # Auszuführende Updates für die players_round-Tabelle
                cursor.execute("""
                    SELECT pr.id, pr.player_id
                    FROM players_rounds AS pr
                    INNER JOIN rounds AS r ON pr.round_id = r.id
                    WHERE r.game_id = ?
                """, (game_id,))
                for pr in cursor:
                    pivot_id = pr[0]
                    player_id = pr[1]
                    if player_id not in experience_per_player:
                        experience_per_player[player_id] = 0
                    if player_id not in wins_per_player:
                        wins_per_player[player_id] = 0
                    win_rate = wins_per_player[player_id] / (experience_per_player[player_id]) if experience_per_player[player_id] > 0 else 0
                    batch_update.append((experience_per_player[player_id], win_rate, pivot_id))
                    if min_experience > experience_per_player[player_id]:
                        min_experience = experience_per_player[player_id]

                # Mindesterfahrung für die Partie speichern
                cursor.execute("UPDATE games SET min_experience=? WHERE id=?", (min_experience, game_id))

                # Updates für die players_rounds-Tabelle ausführen
                cursor.executemany("UPDATE players_rounds SET experience=?, win_rate=? WHERE id=?", batch_update)

                # Erfahrung und Gewinne für die Mitspieler inkrementieren
                if not player_changed and error_code == 0:
                    cursor.execute("""
                        SELECT pr.player_id, pr.player_index
                        FROM players_rounds AS pr
                        INNER JOIN rounds AS r ON pr.round_id = r.id
                        WHERE r.game_id = ? AND r.round_index = 0
                    """, (game_id,))
                    for pr in cursor:
                        player_id = pr[0]
                        player_index = pr[1]
                        experience_per_player[player_id] += 1
                        if (player_index in [0, 2] and winner_team == 20) or (player_index in [1, 3] and winner_team == 31):
                            wins_per_player[player_id] += 1

                # Transaktion alle 1000 Spieler committen
                loop_counter += 1
                if loop_counter % 1000 == 0:
                    self.commit()

        finally:
            self.commit()


# ------------------------------------------------------
# Import
# ------------------------------------------------------

def import_logfiles(database: str, path: str, y1: int, m1: int, y2: int, m2: int):
    """
    Importiert die heruntergeladenen Logdateien und zeigt dabei einen Fortschrittsbalken an.

    :param database: Die SQLite-Datenbankdatei.
    :param path: Das Verzeichnis, in dem die Zip-Archive liegen.
    :param y1: ab Jahr
    :param m1: ab Monat
    :param y2: bis Jahr (einschließlich)
    :param m2: bis Monat (einschließlich)
    """
    db = TichuDatabase(database)
    try:
        total = sum(1 for _ in logfiles(path, y1, m1, y2, m2, read=False))
        progress_bar = tqdm(logfiles(path, y1, m1, y2, m2), total=total, unit=" Datei", desc="Importiere Log-Dateien")
        games_fails = games_empty = 0
        for counter, (game_id, year, month, content) in enumerate(progress_bar, 1):
            bsw_log = parse_logfile(game_id, year, month, content)
            if bsw_log:
                game = validate_bswlog(bsw_log)
                db.save_game(game)
                if game.error_code != ETLErrorCode.NO_ERROR:
                    games_fails += 1
            else:
                games_empty += 1

            # Transaktion alle 1000 Dateien committen
            if counter % 1000 == 0:
                db.commit()

            progress_bar.set_postfix({"Leere": games_empty, "Fehler": games_fails, "Datei": f"{year:04d}{month:02d}/{game_id}.tch"})
        db.commit()

        # Indizes erst am Ende einrichten, damit der Import schneller durchläuft.
        db.create_indexes()

        # Spielerfahrung und Gewinnrate der Spieler aktualisieren.
        db.update_experience_and_win_rate()
    finally:
        db.commit()
        db.close()


def main():
    """
    Liest die Argumente und startet den Import.
    """
    parser = argparse.ArgumentParser(description="Partien der Brettspielwelt in die Datenbank schreiben")
    parser.add_argument("--ym1", default="2007-01", help="ab Datum im Format yyyy-mm (Default: 2007-01)")
    parser.add_argument("--ym2", default=datetime.today().strftime("%Y-%m"), help="bis Datum im Format yyyy-mm (Default: heute)")
    parser.add_argument("--path", default=str(DATA_PATH / "tichulog"), help="Verzeichnis der Zip-Archive (Default: %(default)s)")
    parser.add_argument("--database", default=str(DATA_PATH / "bsw.sqlite"), help="SQLite-Datenbankdatei (Default: %(default)s)")
    args = parser.parse_args()
    print(f"Zeitraum: {args.ym1} bis {args.ym2}")
    print(f"Zip-Archive: {args.path}")
    print(f"SQLite-Datenbank: {args.database}")
    import_logfiles(args.database, args.path, *map(int, args.ym1.split("-")), *map(int, args.ym2.split("-")))
    print("fertig")


if __name__ == "__main__":
    main()
