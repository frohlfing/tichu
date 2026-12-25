# Tichu

Tichu, das Kartenspiel, als kleine PHP/JSON-API mit einem statischen One-Page-Frontend (Vanilla-JS, ES-Module).

## Über Tichu

Tichu ist ein Kartenspiel, das ursprünglich aus China stammt und Ähnlichkeiten mit Spielen wie Bridge, Poker und Big Two aufweist. Ziel ist es, als erster Spieler seine Karten loszuwerden und durch geschicktes Ausspielen von Kombinationen Punkte für das eigene Team zu sammeln. Besondere Karten wie Drache, Phönix, Hund und Mah Jong bringen zusätzliche strategische Tiefe ins Spiel.

Menschen und KI spielen gemeinsam im Browser: An jedem Tisch gibt es vier Plätze, freie Plätze übernimmt die KI.

**Hausregeln**, abweichend vom Regelheft: Ein kleines Tichu lässt sich erst nach dem Schupfen ansagen, und wer den Mah Jong
spielt, muss sich etwas wünschen.

[Offizielle Regeln](https://abacusspiele.de/wp-content/uploads/2021/01/Tichu_Pocket_Regel.pdf)
[Detaillierte Regeln](https://cardgames.wiki/de/blog/tichu-spielen-regeln-und-anleitung-einfach-erklaert)

## Setup

### Voraussetzungen

- PHP 8.5+
- Ein Webserver mit `public/` als Document Root
- Kein Datenbankserver nötig – alle Daten liegen als Dateien unter `data/`, bewusst außerhalb des Document Root
  (Zugriff nur über die API, nicht direkt per URL)

### Installationsschritte

1. `config.example.php` nach **`config.php`** kopieren (liegt im Projekt-Root, nicht unter `public/`, damit es
   außerhalb des Document Root und damit nicht direkt aufrufbar ist).

2. In `config.php` ein echtes **`API_TOKEN`** eintragen, z. B.:
   ```
   php -r "echo bin2hex(random_bytes(32));"
   ```
3. Webserver mit **Document Root** `public/` auf ein Verzeichnis zeigen lassen (z. B. XAMPP-vHost).

4. **HTTP Basic Auth einrichten** (schützt zusätzlich zum API-Token auch die statische `index.html` selbst – ohne
   diese Auth wäre die leere Seiten-Hülle trotz Token-Schutz der API weiterhin für jeden abrufbar):
   ```
   C:\xampp\apache\bin\htpasswd -bcB .htpasswd <benutzername> <passwort>
   ```
   Die `.htpasswd`-Datei liegt im Projekt-Root (außerhalb des Document Root, neben `config.php`). Danach
   `public/.htaccess.example` nach `public/.htaccess` kopieren und den `AuthUserFile`-Pfad auf den tatsächlichen
   absoluten Pfad zur `.htpasswd` auf diesem Server anpassen. Beide Dateien (`.htpasswd`, `public/.htaccess`) sind
   gitignored und müssen auf jedem Rechner/Server separat eingerichtet werden.

5. Prüfen: Die Startseite zeigt die Anmeldung. Mit Name und Tisch und „Betreten“ kommt man in die Lobby.

### Lokalen Testserver unter XAMPP (Windows) einrichten

1. URL in die Hosts-Datei eintragen

    `C:\Windows\System32\drivers\etc\hosts` als Administrator öffnen:

    ```
    127.0.0.1      tichu.test
    ```

2. SSL-Zertifikat installieren
    ```shell
    cd C:\xampp\apache\bin

    .\openssl.exe req -x509 -nodes -newkey rsa:2048 -sha256 `
     -keyout "C:\xampp\apache\conf\ssl.key\tichu.test.key" `
    -out "C:\xampp\apache\conf\ssl.crt\tichu.test.crt" `
     -days 3650 `
    -config "C:\xampp\apache\conf\openssl.cnf" `
     -subj "/CN=tichu.test" `
    -addext "basicConstraints=CA:FALSE" `
    -addext "subjectAltName=DNS:tichu.test"
    ```

    Apache neu starten!

3. VirtualHost hinzufügen

    Datei `C:\xampp\apache\conf\extra\httpd-vhosts.conf` bearbeiten:

    ```
    <VirtualHost *:80>
        ServerName tichu.test

        DocumentRoot "C:/Users/frank/Source/PhpStorm/tichu/public"

        <Directory "C:/Users/frank/Source/PhpStorm/tichu/public">
            AllowOverride All
            Require all granted
        </Directory>
    </VirtualHost>

    <VirtualHost *:443>
        ServerName tichu.test

        DocumentRoot "C:/Users/frank/Source/PhpStorm/tichu/public"

        SSLEngine on
        SSLCertificateFile "C:/xampp/apache/conf/ssl.crt/tichu.test.crt"
        SSLCertificateKeyFile "C:/xampp/apache/conf/ssl.key/tichu.test.key"

        <Directory "C:/Users/frank/Source/PhpStorm/tichu/public">
            AllowOverride All
            Require all granted
        </Directory>
    </VirtualHost>
    ```

    Apache neu starten!

4. SSL-Zertifikat in den Browser-Zertifikatsspeicher importieren:

    Damit der Browser dem selbstsignierten Zertifikat vertraut, muss es in den Browser-Zertifikatsspeicher importiert
    werden:
    - Doppelklick auf `C:\xampp\apache\conf\ssl.crt\tichu.test.crt`
        - Zertifikat installieren...,
            - Lokaler Computer
            - Zertifikatsspeicher: Vertrauenswürdige Stammzertifizierungsstellen

    Browser neu starten!

    Die Homepage ist jetzt erreichbar unter: https://tichu.test/

## Projektstruktur

```
tichu/                                  # Projektroot
 ├── ai/                                # Alles zur lernenden KI in Python (lokal, nicht deployen)
 │    ├── .venv/                        # Python-Umgebung für alle Skripte darin (nicht im Git-Repository)
 │    ├── bsw/                          # Partien der Brettspielwelt, siehe docs/Brettspielwelt.md
 │    │    ├── download.py              # Lädt Partien herunter
 │    │    ├── import.py                # Prüft sie und schreibt sie in eine SQLite-Datenbank
 │    │    └── report.py                # Zahlen zum Bestand und zur Auswahl fürs Training
 │    ├── training/                     # Training und Messung, siehe docs/KI-Plan.md
 │    │    ├── agents/                  # Die Agenten: random, heuristik, statistik (v1, v2), net (v1 bis v5)
 │    │    ├── dashboard/               # Diagrammseite
 │    │    ├── lib/                     # Spielregeln, Netz, Selbstspiel
 │    │    ├── mini/                    # Versuch: kleines Netz lernt aus Selbstspiel
 │    │    ├── compare.py               # Vergleicht alle Agenten miteinander, siehe docs/KI-Vergleich.md
 │    │    ├── config.py                # Gemeinsame Einstellungen
 │    │    ├── dashboard.py             # Zeigt das Training als Diagramme (http://localhost:8088/)
 │    │    ├── export.py                # Schreibt ein trainiertes Netz für PHP
 │    │    ├── measure.py               # Misst ein trainiertes Netz genau
 │    │    ├── prepare.py, pretrain.py  # Vortraining mit Partien der Brettspielwelt
 │    │    ├── test_chances.py/.json    # Prüft die Wahrscheinlichkeiten der statistik-agents
 │    │    ├── test_engine.php/.py      # Vergleicht die Engine mit PHP
 │    │    └── train.py                 # Selbstspiel-Training
 │    └── requirements.txt              # Benötigte Python-Pakete
 ├── data/                              # Außerhalb des Document Root, kein direkter Browser-Zugriff möglich
 │    ├── bsw/                          # Partien der Brettspielwelt, 32 GB (nur lokal, nicht deployen)
 │    ├── tables/                       # Ein Tisch je Datei: Plätze und Spielstand
 │    └── training/                     # Trainierte Netze (nur lokal, nicht deployen)
 ├── docs/                              # Projektdokumentation (Markdown)
 ├── public/                            # Document Root
 │    ├── api/                          # API-Endpunkte
 │    │    ├── lib/                     # Gemeinsam genutzte Hilfsfunktionen der API-Endpunkte
 │    │    │    ├── agent.php           # Die KI: entscheidet für Plätze ohne Mensch
 │    │    │    ├── cards.php           # Kartendeck: Rang, Punkte, Sortierung
 │    │    │    ├── chances.php         # Schätzwerte der KI: Was können die Mitspieler überstechen?
 │    │    │    ├── combinations.php    # Kombinationen einer Hand, was auf den Stich passt, Partitionen
 │    │    │    ├── game.php            # Spielablauf: Spielstand + Aktion = neuer Spielstand, Wertung
 │    │    │    ├── http.php            # JSON-Antworten, JSON-Body lesen, Token prüfen
 │    │    │    ├── net.php             # Trainiertes Netz der KI: trifft alle Entscheidungen
 │    │    │    ├── netweights.php      # Gewichte des Netzes, erzeugt von ai/training/export.py
 │    │    │    └── tables.php          # Tische: Plätze, KI-Ersatz, Rückkehr, Sicht je Spieler, Speichern, Warten
 │    │    ├── status.php               # Zustand der API, Token prüfen
 │    │    └── table.php                # Einziger Endpunkt des Spiels
 │    ├── css/                          # Stylesheets
 │    │    ├── base.css                 # Grundlagen für alle Seiten
 │    │    ├── lobby.css                # Lobby
 │    │    ├── login.css                # Anmeldung
 │    │    └── table.css                # Spieltisch
 │    ├── dev/                          # Admin-/Wartungsskripte – NICHT dauerhaft auf dem Produktivserver lassen
 │    ├── fonts/                        # Schrift samt Lizenz
 │    ├── images/                       # Bilder, cards/ enthält die Karten (Dateiname = Kürzel der Karte)
 │    ├── js/                           # ES-Module des Frontends
 │    │    ├── lib/                     # Logik ohne Oberfläche
 │    │    │    ├── api.js              # Zugriff auf die API
 │    │    │    ├── connection.js       # Verbindung zum Tisch: warten, wiederverbinden, Züge schicken
 │    │    │    ├── sound.js            # Töne
 │    │    │    └── wakelock.js         # Bildschirm im laufenden Spiel anlassen
 │    │    ├── pages/                   # Seiten
 │    │    │    ├── lobby.js            # Lobby
 │    │    │    ├── login.js            # Anmeldung
 │    │    │    └── table.js            # Spieltisch
 │    │    └── ui/                      # Mehrfach genutzte Oberflächenteile
 │    │         ├── animation.js        # Fliegende Karten, Bombe
 │    │         ├── cards.js            # Karten als Elemente
 │    │         └── overlay.js          # Dialoge und kurze Meldungen
 │    ├── sounds/                       # Töne
 │    ├── .htaccess                     # Apache Zugriffsschutz (nicht im Git-Repository)
 │    ├── .htaccess.example             # Vorlage für Apache Zugriffsschutz
 │    ├── app.js                        # Einstieg des Frontends
 │    ├── favicon.svg                   # Browser-Tab-Icon
 │    └── index.html                    # Frontend (lädt/schreibt ausschließlich über /api/*), Versionszähler
 ├── tests/                             # Tests für die Kommandozeile (lokal, nicht deployen)
 │    ├── agentreference.json          # Aufgezeichnete Entscheidungen der heuristik-agent
 │    ├── agenttest.php                # KI: aufgezeichnete Entscheidungen, Runden gegen den Zufall (php tests/agenttest.php)
 │    ├── apitest.php                   # Endpunkt über HTTP mit vielen Clients (php tests/apitest.php <URL>)
 │    ├── cardsreference.json           # Zufällige Hände mit ihren Kombinationen
 │    ├── cardstest.php                 # Karten und Kombinationen (php tests/cardstest.php)
 │    ├── check.php                     # Gemeinsame Hilfen der Tests
 │    ├── gamereference.json            # Aufgezeichnete Runden
 │    ├── gametest.php                  # Spielablauf (php tests/gametest.php)
 │    └── tabletest.php                 # Tische im Zeitraffer (php tests/tabletest.php)
 ├── .gitignore                         # Vom Git-Repository auszuschließende Dateien
 ├── .htpasswd                          # Apache Passwortdatei (nicht im Git-Repository)
 ├── config.example.php                 # Vorlage für config.php
 ├── config.php                         # Zentrale Konfigurationsdatei (nicht im Git-Repository)
 ├── LICENSE                            # Lizenzhinweis
 └── README.md                          # Landingpage für das Git-Repository
```

Regel für die Ordner unter `public/js/`: `lib/` enthält Logik ohne Oberfläche und importiert nur `lib/`; `ui/` enthält
mehrfach genutzte Oberflächenteile und importiert nur `lib/` und `ui/`; `pages/` (Seiten) und `dialogs/` (Dialoge)
dürfen alles.

### Admin-/Dev-Skripte (`public/dev/`)

Wartungs- und Diagnose-Skripte, die (anders als die eigentliche App) direkt im Browser aufgerufen werden. Gehört nicht
zur Anwendung.

- `info.php`: Zeigt die PHP-Konfiguration.
- `longpoll.html`: Prüft, ob der Server Long Polling verträgt (Gegenstelle: `longpoll.php`).

**Wichtig:** `public/dev/` gehört **nicht dauerhaft** auf den Produktivserver. Nach Gebrauch dort löschen – ein
Server-Interna preisgebender `phpinfo()`-Endpunkt soll keine Dauereinrichtung sein.

## Arbeitsweise

### Es gibt nur den Tisch

Der Server schickt nach jeder Änderung den ganzen Tisch aus Sicht des Spielers (wenige KB), nicht einzelne Ereignisse. Der
Browser zeichnet immer den Stand, den er bekommt. Neu laden, Verbindungsabbruch und verpasste Züge sind damit kein Sonderfall.
Damit Züge trotzdem sichtbar und hörbar ablaufen, enthält der Tisch die Züge der laufenden Runde; der Browser spielt daraus
Animation und Ton für das ab, was er noch nicht gezeigt hat.

Der Spielablauf (`game.php`) ist ein Zustandsautomat: Spielstand + Aktion = neuer Spielstand. Der Tisch merkt sich, auf wen er
wartet.

### Long Polling

Der Browser fragt nach einem neueren Stand. Der Server hält die Anfrage offen und antwortet, sobald sich etwas ändert, spätestens
nach 10 s. Jeder Mitspieler belegt dabei dauerhaft einen PHP-Prozess. WebSockets bräuchten einen Dauerprozess und damit einen
eigenen Server, den der Webspace nicht bietet.

Gemessen auf dem Webspace (Hetzner, Level 4) mit `public/dev/longpoll.html`: 16 bis 18 Anfragen liefen zugleich. Bei 8
Mitspielern an 2 Tischen kam eine Änderung über 10 Minuten meist nach 0,2 s an, zu 95 % in unter 0,41 s. Einzelne Anfragen
scheiterten mit HTTP 500; der Browser fängt das unbemerkt auf, indem er neu fragt.

### Wer treibt die KI an?

Zwischen den Anfragen rechnet niemand. Der Tisch speichert deshalb, wann es von selbst weitergeht (`nextAt`), bei einem KI-Zug
nach 0,5 bis 1,5 s. Eine der wartenden Anfragen führt dann genau einen Schritt aus. So bleibt zwischen zwei KI-Zügen Zeit für eine
Bombe. Ist niemand da, ruht der Tisch; ein Cronjob ist nicht nötig. Nach 7 Tagen ohne Besuch wird ein Tisch gelöscht.

### Gleichzeitige Zugriffe

Lesen, Ändern und Schreiben eines Tischs laufen unter einer Dateisperre. Bei Bomben gilt: Wer die Sperre zuerst bekommt, war
schneller. Eine Aktion nennt den Zug, auf den sie sich bezieht (`move`); ein veraltetes oder doppelt gesendetes Passen lehnt der
Server ab.

### Verbindungsabbruch

Eine Partie bricht nie ab, weil jemand geht oder die Verbindung verliert:

- **Browser:** Scheitert eine Anfrage, versucht er es von selbst immer wieder (Abstand höchstens 5 s), bis es klappt oder der Spieler abbricht.
- **Unfreiwillig weg:** Nach 20 s ohne Anfrage spielt die KI auf diesem Platz.
- **Freiwillig weg:** Die KI übernimmt sofort.
- **Rückkehr:** Der Platz bleibt reserviert. Wer zurückkommt, löst die KI auf demselben Platz ab, mitten im Spiel. Auf einem
  anderen Gerät genügt derselbe Name am selben Tisch, solange dort die KI spielt.
- **Alle weg:** Der Tisch ruht und bleibt gespeichert. Wer zurückkommt, spielt an derselben Stelle weiter.

## API

Schutz vor öffentlichem Zugriff übernimmt die HTTP Basic Auth vor der gesamten `public/`-Domain (siehe Setup). Am Tisch
weist sich ein Spieler mit seiner Session im Header `X-Session` aus; er bekommt sie, wenn er sich an den Tisch setzt.

| Methode | Endpunkt                         | Beschreibung                                                                |
|---------|----------------------------------|-----------------------------------------------------------------------------|
| GET     | `/api/table.php?table=…&since=…` | Tisch aus Sicht des Spielers, sobald er neuer ist, spätestens nach 10 s     |
| POST    | `/api/table.php`                 | Aktion am Tisch: `{"table": …, "action": …, "value": …, "move": …}`         |
| GET     | `/api/status.php`                | PHP-Version und ob der Daten-Ordner beschreibbar ist                        |
| POST    | `/api/status.php`                | Prüft das API-Token im Header `X-API-Token`: `{"token": true}`, sonst `401` |

Fehler kommen als `{"error": "…"}` mit passendem HTTP-Status.

## Frontend

### Ladevorgang

1. **Statische Assets**: `favicon.svg`, die Stylesheets aus `css/` und `app.js`. `app.js` ist ein ES-Modul und importiert die
   Module aus `js/`. Alle tragen einen Versionszähler (`?v=…`) gegen alte Fassungen im Browser-Cache; für die Module
   unter `js/` hängt ihn die Import-Map in `index.html` an (ein neues Modul dort eintragen). Nach jeder Änderung an
   JS oder CSS den Zähler `VERSION` in `index.html` erhöhen.
2. **`GET api/table.php`**, wenn der Browser sich einen Platz gemerkt hat: zurück an den Tisch. Sonst die Anmeldung.

### Zugriffsschutz

#### Geheime Karten

Die Datei eines Tischs enthält alle Karten und Sessions. Nur eine Funktion liefert Daten an den Browser (`table_view()` in
`tables.php`), und sie lässt fremde Karten weg. Sie tauchen also auch in den Entwicklerwerkzeugen des Browsers nicht auf.

#### Schutz vor öffentlichem Zugriff

Schutz vor öffentlichem Zugriff übernimmt die HTTP Basic Auth vor der gesamten `public/`-Domain (siehe Setup).

#### Session

Der Browser merkt sich Tisch, Name und Session in `localStorage` unter dem Schlüssel `tichu_seat`. So führt auch ein
Neustart zurück an den eigenen Platz; ohne Session geht es mit demselben Namen zurück.

## KI-Agent

Ein kleines neuronales Netz (`net.php`) trifft alle Entscheidungen der KI: Ansagen, Schupfen, Ausspielen, Wunsch, Drache und
Bomben. Es schätzt für jede Möglichkeit, mit welcher Punktdifferenz die Runde endet, und wählt die beste. Fehlt
`netweights.php`, spielt die KI nach festen Regeln (`agent.php`).

Gelernt hat das Netz aus Partien der Brettspielwelt und danach aus Partien gegen sich selbst. Das Training läuft in Python auf dem
eigenen Rechner (`ai/`), nicht auf dem Webspace.

- [docs/KI-Plan.md](docs/KI-Plan.md): Aufbau, Training und Einsatz
- [docs/KI-Protokoll.md](docs/KI-Protokoll.md): jede Entscheidung zu Aufbau und Training mit Messwert
- [docs/KI-Vergleich.md](docs/KI-Vergleich.md): alle KIs im Vergleich und warum genaue Wahrscheinlichkeiten nicht reichen
- [docs/Wahrscheinlichkeitsberechnung.md](docs/Wahrscheinlichkeitsberechnung.md): Mathematik, Rechenweg und statistik-agents
- [docs/Brettspielwelt.md](docs/Brettspielwelt.md): Herkunft und Auswahl der Partien

## Offene Punkte

- Online-Partie mit mindestens zwei Menschen und mehreren Geräten spielen, dabei Abbruch und Rückkehr testen
- Zugang für Mitspieler: ein gemeinsames Passwort für alle oder je Person ein eigenes?
- Fata Morgana Spiele mitteilen, wo das Spiel läuft (darüber freuen sie sich)
- Feinschliff: Animationen, Töne, Einstellungen

## Lizenz

Dieses Projekt steht unter der [GPL-3.0-Lizenz](LICENSE).

Das bedeutet: Du darfst diesen Code nutzen, ändern und verbreiten. Wenn du die Software (oder eine modifizierte
Version davon) jedoch weitergibst, musst du deinen Quellcode ebenfalls unter derselben Lizenz offenlegen.

Die verwendeten Kartenmotive und das Spielprinzip von Tichu sind Eigentum von 
[Fata Morgana Spiele, Bern](https://www.fatamorgana.ch).

### Kartenmotive

Fata Morgana Spiele erlaubt die Kartenmotive für nicht-kommerzielle Nutzung (E-Mail vom 16.05.2025). Bedingungen:

- Der Hinweis „Nach dem Kartenspiel Tichu von Fata Morgana Spiele, Bern, www.fatamorgana.ch“ bleibt sichtbar (er steht auf der
  Anmeldeseite).
- Keine Einnahmen, auch keine Werbung.

Wer mit dem Spiel Geld verdienen will, braucht einen Vertrag mit Fata Morgana Spiele. Die GPL gilt nur für den Code, nicht für
die Kartenmotive: Sie dürfen nur mit Einverständnis verwendet werden.
