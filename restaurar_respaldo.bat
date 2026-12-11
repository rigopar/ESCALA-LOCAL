@echo off
rem Restaura en este equipo el respaldo mas reciente de la carpeta respaldos (base de datos e imagenes).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\restaurar_respaldo.ps1" %*
