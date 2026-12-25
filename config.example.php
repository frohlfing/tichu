<?php

// Vorlage für config.php

/**
 * Daten-Ordner. Der Zugriff läuft ausschließlich über die API.
 * @var string Absoluter Pfad, ohne abschließenden Slash
 */
const DATA_DIR = __DIR__ . '/data';

/**
 * Muss im Header X-API-Token mitgeschickt werden, wenn Daten geändert werden.
 * @var string Geheimes Token (z. B. per bin2hex(random_bytes(32)) erzeugt)
 */
const API_TOKEN = 'CHANGE_ME';
