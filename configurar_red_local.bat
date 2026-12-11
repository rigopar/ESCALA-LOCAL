@echo off
rem Configuración única para usar esta laptop como servidor de Escala en la red local.
rem Windows pedirá permiso de administrador.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\configurar_red_local.ps1"
