#!/usr/bin/env python

"""
Lädt Tichu-Logdateien vom Spiele-Portal "Brettspielwelt" herunter und speichert sie in Zip-Archiven, eines je Jahr.
Vorhandene Dateien werden übersprungen. In die Datenbank schreibt sie import.py.

Aufruf: python ai/bsw/download.py [--ym1 2007-01] [--ym2 2025-12] [--path <Zielverzeichnis>]
"""

import argparse
import os
from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import requests
from tqdm import tqdm

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "bsw" / "tichulog"
"""Hier liegen die Zip-Archive."""


def download_logfiles(path: str, y1: int, m1: int, y2: int, m2: int):
    """
    Lädt Tichu-Logdateien vom Spiele-Portal "Brettspielwelt" herunter.

    Hierbei wird ein Fortschrittsbalken angezeigt.

    Der erste existierende Eintrag ist 2007-01-09 19:03 (siehe http://tichulog.brettspielwelt.de/200701),
    der letzte ist unter http://tichulog.brettspielwelt.de/ verlinkt.

    :param path: Das Zielverzeichnis.
    :param y1: ab Jahr
    :param m1: ab Monat
    :param y2: bis Jahr (einschließlich)
    :param m2: bis Monat (einschließlich)
    """
    # Zeitpunkt des Downloads
    now = datetime.today()

    for y in range(y1, y2 + 1):
        zip_path = f"{path}/{y:04d}.zip"

        # Lade alle bestehenden Dateinamen aus dem Zip
        existing_files = set()
        if os.path.exists(zip_path):
            with ZipFile(zip_path, 'r') as zf:
                existing_files.update(zf.namelist())

        # Monat von/bis bestimmen
        a = m1 if y == y1 else 1
        b = m2 if y == y2 else 12

        # Jahr herunterladen
        with ZipFile(zip_path, 'a' if os.path.exists(zip_path) else 'w', ZIP_DEFLATED) as zf:
            for m in range(a, b + 1):
                zip_folder = f"{y:04d}{m:02d}"

                # Index einlesen
                index_name = f"{zip_folder}/index.html"
                if index_name in existing_files:
                    # Index aus Zip-Archiv laden
                    with zf.open(index_name) as fp:
                        index_content = fp.read().decode()
                else:  # Index nicht vorhanden
                    # Index herunterladen
                    url = f"http://tichulog.brettspielwelt.de/{y:04d}{m:02d}"
                    r = requests.get(url)
                    if r.status_code != 200:
                        raise Exception(f"Download fehlgeschlagen: {url}")
                    # Index-Dateien zw. 2014-09 und 2018-01 haben ungültige UTF-8-Zeichen. decode().encode() bereinigt das.
                    index_content = r.content.decode(errors="ignore")
                    # Index speichern, sofern der Monat in der Vergangenheit liegt (ansonst kommen ja u.U. noch weitere Einträge hinzu).
                    if y < now.year or (y == now.year and m < now.month):
                        zf.writestr(index_name, index_content.encode())

                # Ersten und letzten Eintrag aus Index entnehmen
                i1 = 0
                i2 = 0
                for line in index_content.splitlines():
                    line = line.strip()
                    if line.startswith("<a href="):
                        k = line.find(".tch")
                        i2 = int(line[10:k])
                        if i1 == 0:
                            i1 = i2

                # Log-Dateien runterladen (sofern nicht vorhanden)
                for i in tqdm(range(i1, i2 + 1), desc=f"Download {y:04d}-{m:02d}"):
                    log_name = f"{zip_folder}/{i}.tch"
                    if log_name not in existing_files:
                        url = f"http://tichulog.brettspielwelt.de/{i}.tch"
                        r = requests.get(url)
                        if r.status_code != 200:
                            raise Exception(f"Download fehlgeschlagen: {url}")
                        zf.writestr(log_name, r.content)


def main():
    """
    Liest die Argumente und startet den Download.
    """
    parser = argparse.ArgumentParser(description="Partien der Brettspielwelt herunterladen")
    parser.add_argument("--ym1", default="2007-01", help="ab Datum im Format yyyy-mm (Default: 2007-01)")
    parser.add_argument("--ym2", default=datetime.today().strftime("%Y-%m"), help="bis Datum im Format yyyy-mm (Default: heute)")
    parser.add_argument("--path", default=str(DATA_PATH), help="Zielverzeichnis (Default: %(default)s)")
    args = parser.parse_args()
    print(f"Zeitraum: {args.ym1} bis {args.ym2}")
    print(f"Zielverzeichnis: {args.path}")
    download_logfiles(args.path, *map(int, args.ym1.split("-")), *map(int, args.ym2.split("-")))
    print("fertig")


if __name__ == "__main__":
    main()
