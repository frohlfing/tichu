@echo off
rem Startet das gemeinsame Training der Tichu-KI auf diesem Rechner. Alles landet im Ordner tichu-node neben dieser Datei.
chcp 65001 >nul
title Tichu-Training
set "URL=@URL@"
set "DIR=%~dp0tichu-node"
if not exist "%DIR%" mkdir "%DIR%"
if exist "%DIR%\program.done" goto run

:load
echo Lade das Programm ...
"%SystemRoot%\System32\curl.exe" --fail --location -C - -o "%DIR%\program.zip" "%URL%?file=program.zip"
if not errorlevel 1 goto unpack
rem Beim Fortsetzen meldet curl einen Fehler, wenn die Datei schon vollständig ist
if exist "%DIR%\program.zip" "%SystemRoot%\System32\tar.exe" -tf "%DIR%\program.zip" >nul 2>nul && goto unpack
echo Neuer Versuch in 10 Sekunden.
ping -n 11 127.0.0.1 >nul
goto load

:unpack
echo Packe aus ...
"%SystemRoot%\System32\tar.exe" -xf "%DIR%\program.zip" -C "%DIR%"
if errorlevel 1 (
    del "%DIR%\program.zip"
    echo Das Auspacken ist fehlgeschlagen. Ist die Festplatte voll? Bitte danach neu starten.
    pause
    exit /b 1
)
del "%DIR%\program.zip"
>"%DIR%\program.done" echo ok

:run
rem Die neueste Fassung holen; ohne Verbindung geht es mit der vorhandenen weiter
"%SystemRoot%\System32\curl.exe" --silent --fail -o "%DIR%\node.new" "%URL%?file=node.py" && move /y "%DIR%\node.new" "%DIR%\node.py" >nul
"%DIR%\python\python.exe" -s -E -X utf8 "%DIR%\node.py" "%URL%"
pause
