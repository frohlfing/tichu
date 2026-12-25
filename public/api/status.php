<?php

/**
 * Zustand der API: ob sie läuft, ob der Daten-Ordner beschreibbar ist und ob ein Token gilt.
 *
 * GET  /api/status.php   -> {"php": "8.5.5", "dataWritable": true}
 * POST /api/status.php   -> {"token": true}, wenn das Token im Header X-API-Token gilt, sonst 401. Token nötig.
 */

require_once __DIR__ . '/../../config.php';
require_once __DIR__ . '/lib/http.php';

$method = $_SERVER['REQUEST_METHOD'];

switch ($method) {
    case 'GET':
        json_response(200, ['php' => PHP_VERSION, 'dataWritable' => is_dir(DATA_DIR) && is_writable(DATA_DIR)]);

    case 'POST':
        require_token();
        json_response(200, ['token' => true]);

    default:
        json_error(405, "Methode '$method' nicht erlaubt");
}
