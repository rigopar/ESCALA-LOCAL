@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo Se requiere Python con el comando py. Instala Python e intenta de nuevo.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno de Python...
    py -m venv .venv
    if errorlevel 1 exit /b 1
)

echo Instalando dependencias del backend...
".venv\Scripts\python.exe" -m pip install -r "backend\requirements.txt"
if errorlevel 1 exit /b 1

where npm >nul 2>nul
if errorlevel 1 (
    echo Se requieren Node.js y npm. Instalalos e intenta de nuevo.
    exit /b 1
)

echo Instalando dependencias del frontend...
call npm --prefix "frontend" install
if errorlevel 1 exit /b 1

echo Preparacion completada.
exit /b 0
