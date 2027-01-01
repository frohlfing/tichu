#!/bin/sh
# Startet das gemeinsame Training der Tichu-KI unter Ubuntu. Alles landet im Ordner tichu-node neben dieser Datei.
# Einmalig nötig: sudo apt install python3-venv curl
URL="@URL@"
DIR="$(cd "$(dirname "$0")" && pwd)/tichu-node"
set -e
mkdir -p "$DIR"
if [ ! -f "$DIR/program.done" ]; then
    echo 'Richte Python ein ...'
    python3 -m venv "$DIR/python"
    if nvidia-smi > /dev/null 2>&1; then
        "$DIR/python/bin/pip" install --quiet torch==2.14.1 --index-url https://download.pytorch.org/whl/cu130
    else
        "$DIR/python/bin/pip" install --quiet torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu
    fi
    "$DIR/python/bin/pip" install --quiet numpy==2.5.5 numba==0.68.1
    curl --fail --silent --show-error --retry 5 -o "$DIR/run.zip" "$URL?file=run.zip"
    "$DIR/python/bin/python" -m zipfile -e "$DIR/run.zip" "$DIR"
    rm "$DIR/run.zip"
    echo ok > "$DIR/program.done"
fi
# Die neueste Fassung holen; ohne Verbindung geht es mit der vorhandenen weiter
curl --silent --fail -o "$DIR/node.new" "$URL?file=node.py" && mv "$DIR/node.new" "$DIR/node.py"
exec "$DIR/python/bin/python" -s -E -X utf8 "$DIR/node.py" "$URL"
