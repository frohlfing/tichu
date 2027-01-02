# Tichu

Tichu, das Kartenspiel, als kleine PHP/JSON-API mit einem statischen One-Page-Frontend (Vanilla-JS, ES-Module).

## Über Tichu

Tichu ist ein Kartenspiel, das ursprünglich aus China stammt und Ähnlichkeiten mit Spielen wie Bridge, Poker und Big Two aufweist. Ziel ist es, als erster Spieler seine Karten loszuwerden und durch geschicktes Ausspielen von Kombinationen Punkte für das eigene Team zu sammeln. Besondere Karten wie Drache, Phönix, Hund und Mah Jong bringen zusätzliche strategische Tiefe ins Spiel.

Menschen und KI spielen gemeinsam im Browser: An jedem Tisch gibt es vier Plätze, freie Plätze übernimmt die KI.

**Hausregeln**, abweichend vom Regelheft: Ein kleines Tichu lässt sich erst nach dem Schupfen ansagen und nur,
solange noch niemand fertig ist. Während des Schupfens geht es nicht, sonst müsste man schon gewählte Schupfkarten nach einer Ansage
zurücknehmen dürfen. Der Phönix bekommt in einer Kombination automatisch den höheren Rang, wenn mehrere möglich sind. Zwei weitere lassen sich in den Optionen ein- und ausschalten:

- **Wunsch erzwingen** (an): Wer den Mah Jong spielt, muss sich etwas wünschen. Die KI wünscht sich immer etwas.
- **Keine Doppelansage im Team** (aus): Eingeschaltet ist Tichu gesperrt, wenn der Partner schon angesagt hat, ausgeschaltet fragt der Tichu-Knopf nur nach. Die KI sagt dann
  in keinem Fall an.

**Bedienung:** Für eine Tichu-Ansage den Knopf länger drücken, so sagt niemand aus Versehen an. Ist die Option
„Button für automatisches Ziehen“ an, gibt es oben den Knopf **Automatik** (Roboter): Damit zieht die KI für den Spieler, bis er ihn wieder drückt.

Macht die KI etwas falsch, hält der **Käfer** oben links das Spiel für alle an. Der Spieler wählt die KI (oder „Allgemeiner
Fehler“) und beschreibt, was falsch war; die anderen sehen, wer gerade schreibt. Danach geht es weiter, ebenso, wenn er die
Verbindung verliert.

**Optionen** (Zahnrad oben rechts): Ton und automatisches Ziehen gelten nur für den eigenen Browser, alles andere für den ganzen Tisch, und nur der
Gastgeber kann es ändern, auch während der Partie.

- **Offene Handkarten** zeigt allen am Tisch alle Karten, um die KI zu überprüfen. Die KI entscheidet weiter nur nach dem, was sie wissen darf.
- **KI-Verzögerung** ist die mittlere Denkzeit; die wirkliche schwankt zwischen der Hälfte und dem Anderthalbfachen.
- Die übrigen Zeiten sind nur für die Entwicklung einstellbar.

### Tilo: die Spielstärke

Tilo (**Ti**chu und E**lo**) sagt, wie stark jemand spielt, von 0 (Zufall) bis 100 (Hellseher). Die Zahl bedeutet ungefähr: So viele von 100 Partien
gewinnen zwei solche Spieler gegen zwei Spieler mit 50 Tilo. Sie steht in der Lobby und am Tisch unter dem Namen.

| ab Tilo | Stufe                | Bild dahinter                                               |
|---------|----------------------|-------------------------------------------------------------|
| 0       | Zufall               | legt irgendeine erlaubte Karte                              |
| 5       | Neuling              | hat gerade die Regeln gelernt                               |
| 10      | Anfänger             | hat die ersten Partien hinter sich                          |
| 20      | Gelegenheitsspieler  | spielt ab und zu mit der Familie                            |
| 30      | Hobbyspieler         | spielt regelmäßig in fester Runde                           |
| 40      | Durchschnittsspieler | spielt etwa wie der Durchschnitt der Brettspielwelt         |
| 50      | Experte              | so stark wie die KI `tichu-316k-v1`                         |
| 60      | Profi                | so stark wie die beste KI am Tisch, `tichu-316k-v3`         |
| 70      | Meister              | schlägt die beste KI am Tisch                               |
| 80      | Großmeister          | Ausnahmespieler                                             |
| 90      | Schummler            | sieht alle Karten (nur zum Vergleich, spielt nicht am Tisch) |
| 100     | Hellseher            | verliert praktisch nie (ebenfalls nur zum Vergleich)        |

- **Nach jeder Partie** zeigt das Ergebnis, wie sich die Zahl ändert. Es zählt nur der Sieg, nicht die Punkte. Ein überraschender Sieg bringt mehr als
  ein erwarteter, und mit jeder Partie werden die Schritte kleiner.
- **Neue Spieler** beginnen mit 40. Bis 50 Partien gewertet sind, gilt die Zahl als vorläufig.
- **Kennung ist der Name**, Groß- und Kleinschreibung ist egal. Wer einen anderen Namen eingibt, beginnt neu.
- **Nicht gewertet** wird eine Partie, in der die Handkarten offen lagen, und ein Spieler, für den überwiegend die KI gezogen hat.
- **Die KI** behält ihre gemessene Stärke. Eine neue braucht erst einen Messwert in `NET_WINS` (`public/api/lib/ratings.php`), sonst zählen Partien mit
  ihr nicht.

### Regeln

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
 │    │    ├── report.py                # Wertet die Datenbank aus, Ansicht unter public/dev/report/bsw.php
 │    │    └── sample.py                # Prüft für report.py die Stichprobe zum Lernen
 │    ├── training/                     # Training und Messung, siehe docs/NNet.md
 │    │    ├── agents/                  # Die Agenten: random, heuristik (v1, v2), statistik (v1, v2), net (v1 bis v5)
 │    │    ├── lib/                     # Spielregeln, Netz, Selbstspiel
 │    │    ├── mini/                    # Versuch: kleines Netz lernt aus Selbstspiel
 │    │    ├── cluster_test.py          # Versuch: mehrere Rechner lernen gemeinsam an einem Netz
 │    │    ├── collect.py               # Holt die Ergebnisse der Nodes
 │    │    ├── compare.py               # Vergleicht alle Agenten miteinander, siehe docs/NNet.md
 │    │    ├── config.py                # Gemeinsame Einstellungen
 │    │    ├── export.py                # Schreibt ein trainiertes Netz für PHP
 │    │    ├── fit_rules.py             # Bestimmt die Punkte der Regeln des heuristik-v2
 │    │    ├── measure.py               # Misst ein trainiertes Netz genau
 │    │    ├── node.py                  # Läuft auf den Nodes beim gemeinsamen Training
 │    │    ├── pack.py                  # Baut das Paket für die Nodes
 │    │    ├── prepare.py, pretrain.py  # Vortraining mit Partien der Brettspielwelt
 │    │    ├── rate.py                  # Bewertet ein Netz für die Übersicht der Berichte
 │    │    ├── start.cmd, start.sh      # Startdateien für die Nodes
 │    │    ├── test_chances.py/.json    # Prüft die Wahrscheinlichkeiten von statistik-v1 und -v2
 │    │    ├── test_engine.php/.py      # Vergleicht die Engine mit PHP
 │    │    └── train.py                 # Selbstspiel-Training
 │    └── requirements.txt              # Benötigte Python-Pakete
 ├── data/                              # Außerhalb des Document Root, kein direkter Browser-Zugriff möglich
 │    ├── bsw/                          # Partien der Brettspielwelt, 32 GB (nur lokal, nicht deployen)
 │    ├── cluster/                      # Paket und Gewichte für das gemeinsame Training, erzeugt von ai/training/pack.py
 │    ├── online/                       # Aufzeichnungen vom Tisch, mit Namen: rounds.jsonl (Runden), reports.jsonl (Meldungen), games.jsonl (gewertete Partien), ratings.json (Tilo je Spieler)
 │    ├── tables/                       # Ein Tisch je Datei: Plätze und Spielstand
 │    └── training/                     # Trainierte Netze (nur lokal, nicht deployen)
 │         └── final/                   # Netze am Tisch, erzeugt von ai/training/export.py: .bin = Gewichte als reine Zahlen, .json = Lauf und Größe. In den Optionen wählbar; dieser Ordner wird mit deployt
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
 │    │    │    ├── montecarlo.php      # Probespieler: probiert Züge vorher aus (tichu-316k-v3)
 │    │    │    ├── net.php             # Trainiertes Netz der KI: trifft alle Entscheidungen
 │    │    │    ├── ratings.php         # Tilo: Spielstärke von Menschen und KI
 │    │    │    ├── records.php         # Runden und gemeldetes Fehlverhalten aufzeichnen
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
 │    │    ├── dialogs/                 # Alle Dialoge
 │    │    │    ├── dragon.js           # Drachen verschenken
 │    │    │    ├── leave.js            # Tisch verlassen?
 │    │    │    ├── options.js          # Optionen
 │    │    │    ├── report.js           # Fehlverhalten der KI notieren
 │    │    │    ├── result.js           # Ergebnis der Runde oder Partie
 │    │    │    └── wish.js             # Wunsch
 │    │    ├── lib/                     # Logik ohne Oberfläche
 │    │    │    ├── api.js              # Zugriff auf die API
 │    │    │    ├── auto.js             # Option „Button für automatisches Ziehen“
 │    │    │    ├── connection.js       # Verbindung zum Tisch: warten, wiederverbinden, Züge schicken
 │    │    │    ├── score.js            # Punktestand aus Sicht des Spielers, Anzeige der Spielstärke
 │    │    │    ├── sound.js            # Töne
 │    │    │    └── wakelock.js         # Bildschirm im laufenden Spiel anlassen
 │    │    ├── pages/                   # Seiten
 │    │    │    ├── lobby.js            # Lobby
 │    │    │    ├── login.js            # Anmeldung
 │    │    │    └── table.js            # Spieltisch
 │    │    └── ui/                      # Mehrfach genutzte Oberflächenteile
 │    │         ├── animation.js        # Fliegende Karten, Bombe
 │    │         ├── cards.js            # Karten als Elemente
 │    │         └── overlay.js          # Dialoge öffnen und schließen, kurze Meldungen
 │    ├── sounds/                       # Töne
 │    ├── .htaccess                     # Apache Zugriffsschutz (nicht im Git-Repository)
 │    ├── .htaccess.example             # Vorlage für Apache Zugriffsschutz
 │    ├── app.js                        # Einstieg des Frontends
 │    ├── favicon.svg                   # Browser-Tab-Icon
 │    └── index.html                    # Frontend (lädt/schreibt ausschließlich über /api/*), Versionszähler
 ├── tests/                             # Tests für die Kommandozeile (lokal, nicht deployen)
 │    ├── agentreference.json          # Aufgezeichnete Entscheidungen der heuristik-v1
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
- `benchmark.php`: Misst, wie lange die KI pro Runde rechnet, und prüft, ob [JIT](#schnellere-ki-durch-jit) läuft. Mit `?seconds=20` bestimmt man die Dauer
  (höchstens 30).
- `cluster/`: Training der KI auf mehreren Rechnern, nur solange trainiert wird auf dem Server (siehe [NNet.md](docs/NNet.md#mit-mehreren-rechnern))
    - `index.php`: Startdateien für die Nodes, Stand der Jobs
    - `api.php`: Gegenstelle der Programme, verteilt Paket und Jobs (`jobs.php`), nimmt Ergebnisse an
- `report/`: Berichte zur KI, http://tichu.test/dev/report/. Die Seiten lesen nur `data/report/`. Auf dem eigenen Rechner wird der Ordner beim Öffnen einer Seite aus
  `data/training/` und `data/bsw/` aufgefrischt. Für einen anderen Server genügt es, `public/dev/report/` und `data/report/` zu kopieren.
    - `index.php`: Übersicht mit der Bewertung der KI am Tisch, berechnet von `ai/training/rate.py`
    - `bsw.php`: Auswertung der Partien der Brettspielwelt, berechnet von `ai/bsw/report.py`
    - `training.php`: Training der KI als Diagramme, je Generation ein Kartenreiter (Teil 1, bis zur Endbewertung)
    - `training2.php`: Teil 2, Generation 5 bis 7 und Endbewertung
    - `training3.php`: Teil 3, Generation 8 und 9, Endbewertung und Skala; gemeinsam sind `training.js`, `training.css` und `training_data.php`
    - `report.css`, `tabs.js`: gemeinsames Aussehen und Kartenreiter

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

### Schnellere KI durch JIT

PHP übersetzt den Code normalerweise nur in Zwischenschritte und führt sie einzeln aus. Mit JIT („just in time“) übersetzt es häufig
benutzten Code beim Laufen in Maschinencode. Der KI hilft das sehr, denn ihr Netz besteht fast nur aus Rechenschleifen. Eingeschaltet
wird es am Anfang von `public/api/table.php`:

```php
@ini_set('opcache.jit', 'tracing');

require_once __DIR__ . '/../../config.php';
```

- **Vor dem Laden:** Die Zeile muss vor dem ersten `require_once` stehen. Der OPcache merkt sich jede übersetzte Datei. Hat er die
  Dateien der KI ohne JIT übersetzt, bleiben sie langsam, auch wenn JIT später an ist.
- **Voraussetzung:** In der `php.ini` des Servers steht `opcache.jit` auf `off` (bei Hetzner ist das so) und `opcache.jit_buffer_size` ist 
  größer als 0. Steht dort `disable`, die Vorgabe seit PHP 8.4, lässt sich JIT nur in dieser Datei einschalten. Das Spiel läuft dann wie 
  bisher, nur langsamer. Welcher Wert gilt, zeigt `/dev/benchmark.php` in der Zeile „JIT laut Server“.
- **Kein Xdebug:** Für JIT darf Xdebug nicht laufen (`xdebug.mode = off` oder gar nicht geladen), sonst schaltet PHP JIT ab.
- **Nur für dieses Projekt:** Die Zeile gilt für die laufende Anfrage. An den Einstellungen des Webspace ändert sich nichts.

Gemessen auf dem Webspace (Hetzner, PHP 8.5) mit `public/dev/benchmark.php`, Rechenzeit einer KI:

|                             | ohne JIT | mit JIT |
|-----------------------------|----------|---------|
| Durchschnitt pro Runde      | 187 ms   | 50 ms   |
| Maximum pro Runde           | 684 ms   | 315 ms  |
| längste Entscheidung        | 420 ms   | 166 ms  |

Ist die KI nach einem Deploy auffällig langsam, `/dev/benchmark.php` einmal aufrufen: Es übersetzt die Dateien der KI mit JIT neu.

**Xdebug** läuft auf dem Entwicklungsrechner, auf dem Webspace (Hetzner) nicht:

- **Es bremst immer:** Auch wenn es auf `trigger` steht und der Debugger nicht verbunden ist, rechnet die KI nur etwa ein Zehntel so schnell. JIT
  bleibt dabei aus.
- **Nicht einzeln abschaltbar:** `xdebug.mode` gilt für alle Projekte in XAMPP. Es lässt sich weder im Code (`ini_set`) noch je Subdomain ändern.
- **Rechenzeiten messen:** auf dem Entwicklungsrechner deshalb nur im Terminal, denn dort lässt sich Xdebug für die Messung ausschalten. In der PowerShell:

```powershell
$env:XDEBUG_MODE = 'off'
php -d opcache.enable_cli=1 -d opcache.jit=off public/dev/benchmark.php 20
```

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

### Engine für das Training

Am Tisch rechnet die Engine in PHP (`game.php`, `combinations.php`). Fürs Training ist sie zu langsam: Sie schafft rund 40 Runden je
Sekunde, ein Trainingslauf braucht aber Hunderttausende bis Millionen. Deshalb gibt es die Spielregeln ein zweites Mal, in Python mit
Numba (`ai/training/lib/engine.py`). Diese Engine schaffte beim ersten Vergleich rund 1.240 Runden je Sekunde, etwa das Dreißigfache.

**Wie sie entstand:** Sie ist ein Nachbau der PHP-Engine mit denselben Regeln und derselben Reihenfolge der Kombinationen, aber mit einem
anderen Datenaufbau, der sich schnell rechnen lässt:

| Was                  | In PHP                                  | Im Training                                                                |
|----------------------|-----------------------------------------|----------------------------------------------------------------------------|
| Karte                | Text wie `S5`                           | Nummer von 0 (Hund) bis 55 (Phönix)                                        |
| Hand                 | Liste von Karten                        | eine einzige ganze Zahl, in der jedes Bit für eine Karte steht             |
| Spielstand           | Array mit benannten Feldern             | 53 ganze Zahlen hintereinander                                             |

„Hat der Spieler alle vier Fünfer?“ ist damit ein einziger Rechenschritt statt einer Suche in einer Liste.

**Damit beide gleich spielen:** `ai/training/test_engine.py` lässt die PHP-Engine Runden spielen und vergleicht sie Schritt für Schritt mit
dem Nachbau. Wer eine Regel ändert, muss sie an beiden Stellen ändern und diesen Test laufen lassen.

**Was ist Numba?** Eine Erweiterung für Python. Python führt ein Programm normalerweise Zeile für Zeile aus, und das ist langsam. Steht
`@njit` über einer Funktion, übersetzt Numba sie beim ersten Aufruf in Maschinencode, etwa so schnell wie C.

**Warum Numba?**

- **Alles in einer Sprache:** Das Netz lernt mit PyTorch, also in Python. Regeln, Selbstspiel und Netz arbeiten so ohne Umwege zusammen. Eine
  Engine in C oder Rust wäre ähnlich schnell, bräuchte aber einen Compiler und eine Schnittstelle.
- **Viele kleine Schritte:** Tichu besteht aus Schleifen und Wenn-dann-Entscheidungen. Dabei hilft NumPy allein kaum, denn es ist nur
  bei gleichförmigen Rechnungen über viele Zahlen schnell.
- **Mehrere Kerne:** Der übersetzte Code rechnet in mehreren Threads gleichzeitig.

**Was es kostet:** Der erste Aufruf dauert wegen des Übersetzens länger, danach liegt das Ergebnis im Zwischenspeicher (`__pycache__`). Erlaubt
sind nur einfache Datentypen, vor allem Zahlen und Arrays. Und Numba bemerkt geänderte Funktionen aus einer anderen Datei nicht, siehe
[docs/NNet.md](docs/NNet.md).

### Datenformat npz

Die Partien zum Lernen und einige Tabellen liegen als `.npz` in `data/training/`. Das ist das Dateiformat von NumPy: ein ZIP-Archiv mit
mehreren Arrays, jedes unter einem Namen. Die Zahlen stehen darin binär, also genau so, wie sie auch im Speicher liegen.

**Warum npz und nicht JSON oder die Datenbank?** Die Stichprobe hat 1.000.000 Runden. Als npz sind das 235 MB, und sie sind ohne
Umwandlung geladen. JSON wäre viel größer und müsste Zahl für Zahl gelesen werden. Die Datenbank mit allen Partien hat 32 GB und ist für
Abfragen gedacht, nicht dafür, viele tausend zufällige Runden je Minute nachzuspielen.

| Datei                  | Inhalt                                                          | Erzeugt von      |
|------------------------|-----------------------------------------------------------------|------------------|
| `bsw-sample-v3.npz`    | Stichprobe zum Lernen: 1.000.000 Runden der Brettspielwelt      | `prepare.py`     |
| `bsw-sample-check.npz` | Prüfpartien, aus denen kein Netz gelernt hat, gleich aufgebaut  | `prepare.py`     |
| `win_chances.npz`      | Gewinnchance je Spielstand                                      | `win_chances.py` |

In `bsw-sample-v3.npz` hat jedes Feld einen Eintrag je Runde:

| Feld                   | Zahlen je Runde | Bedeutung                                                                                 |
|------------------------|-----------------|-------------------------------------------------------------------------------------------|
| `decks`                | 56              | je Spieler 14 Karten, zuerst die ersten acht                                              |
| `given`                | 12              | je Spieler drei Schupfkarten: an rechts, an den Partner, an links                         |
| `announced`            | 4               | Ansage je Spieler: −3 = keine, −2 = großes Tichu, sonst der Zug (ab 0), mit dem das kleine kam |
| `wish`, `dragon`       | je 1            | gewünschter Rang, 0 = keiner; wer den Drachen-Stich bekam, −1 = niemand                            |
| `good`                 | 4               | ob das Netz von diesem Spieler lernt (Vorbild)                                            |
| `score`, `totals`      | 1 und 2         | Punktdifferenz der Runde; Stand der Partie davor                                          |
| `lengths`              | 1               | wie viele Zahlen in `moves` zu dieser Runde gehören                                       |
| `games`, `numbers`     | je 1            | Partie und Nummer der Runde darin                                                         |
| `rates`, `experiences` | je 4            | Gewinnquote und Erfahrung je Spieler                                                      |

Dazu kommt `moves` mit den Zügen aller Runden hintereinander, im Mittel 106 Byte je Runde. Ein Zug besteht aus der Zahl
`Spieler + 4 × Anzahl der Karten` und danach den Karten. Beispiel: Spieler 2 spielt `S5 G5`, dann passt Spieler 3:

```
10 14 16     2 + 4 × 2 = 10, S5 = 14, G5 = 16
3            3 + 4 × 0 = 3, keine Karten
```

Gespeichert ist also der ganze Verlauf, aber nicht jede einzelne Spielsituation. Die entsteht erst beim Lernen, indem die Runde mit der Engine
nachgespielt wird. Das spart viel Platz, und neue Eingaben oder Kriterien lassen sich ergänzen, ohne die Datei neu zu erzeugen.
Spielernamen enthält sie nicht.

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
`tables.php`), und sie lässt fremde Karten weg (außer bei der Option „Offene Handkarten“). Sie tauchen also auch in den Entwicklerwerkzeugen des Browsers nicht auf.

#### Schutz vor öffentlichem Zugriff

Schutz vor öffentlichem Zugriff übernimmt die HTTP Basic Auth vor der gesamten `public/`-Domain (siehe Setup).

#### Session

Der Browser merkt sich Tisch, Name und Session in `localStorage` unter dem Schlüssel `tichu_seat`. So führt auch ein
Neustart zurück an den eigenen Platz; ohne Session geht es mit demselben Namen zurück.

## KI-Agent

Ein kleines neuronales Netz (`net.php`) entscheidet alles für die KI: Ansagen, Schupfen, Ausspielen, Bomben, Wunsch und Drache. Es
bewertet jede Möglichkeit danach, wie gut sie für das eigene Team ist, und wählt die beste. Die Netze liegen in
`data/training/final/` und damit nicht in Git. In den Optionen wählt der Gastgeber, welches spielt. `tichu-316k-v3` ist die stärkste, aber auch die langsamste KI: Sie benutzt
dasselbe Netz wie `tichu-316k-v2` und probiert ihre Züge vorher aus (`montecarlo.php`, höchstens 3 s je Zug). Fehlt das Netz, spielt die KI nach festen Regeln (`agent.php`).

Gelernt hat das Netz aus Partien der Brettspielwelt und danach aus Partien gegen sich selbst. Das Training läuft in Python auf dem
eigenen Rechner (`ai/`), nicht auf dem Webspace.

- [docs/NNet.md](docs/NNet.md): Architektur, Training, Ergebnisse und Protokoll der Netze
- [docs/ML-Verfahren.md](docs/ML-Verfahren.md): Wie die KI lernt, erklärt ohne ML-Vorkenntnisse
- [docs/Wahrscheinlichkeitsberechnung.md](docs/Wahrscheinlichkeitsberechnung.md): Mathematik, statistik-v1 und -v2 und warum genaue Wahrscheinlichkeiten nicht reichen
- [docs/Brettspielwelt.md](docs/Brettspielwelt.md): Herkunft und Auswahl der Partien
- [docs/Literatur.md](docs/Literatur.md): Studienarbeiten und Auswertungen zu Tichu und verwandten Spielen und was wir davon mitnehmen

### Quellen: andere Tichu-KIs

Mit beiden Entwicklern sind wir über Discord in Kontakt.

- **Sean McCarthy:** [Tichu Engine](https://tichuengine.com/); wie seine KI aufgebaut und trainiert ist, steht unter [About](https://tichuengine.com/about)
- **Andries Inze (ainze):** [github.com/ainze/tichu](https://github.com/ainze/tichu). Seine KI haben wir von ihm bekommen, sie liegt in `data/ainze/` (nur lokal, nicht deployen)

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
