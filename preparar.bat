@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo Se requiere Python con el comando py. Instala Python e intenta de nuevo.
    exit /b 1
)

rem onnxruntime (segmentacion YOLO) aun no existe para Python 3.15:
rem se usa la version compatible mas nueva que este instalada.
set "PYVER="
for %%V in (3.14 3.13 3.12 3.11) do (
    if not defined PYVER (
        py -%%V -c "import sys" >nul 2>nul && set "PYVER=%%V"
    )
)
if not defined PYVER (
    echo Se requiere Python 3.11, 3.12, 3.13 o 3.14. Instala alguna de esas versiones.
    exit /b 1
)

rem Si el entorno existente usa otra version no compatible, se vuelve a crear
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,14) else 1)" >nul 2>nul
    if errorlevel 1 (
        echo El entorno de Python usa una version no compatible; se vuelve a crear con Python %PYVER%...
        rmdir /s /q ".venv"
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno de Python %PYVER%...
    py -%PYVER% -m venv .venv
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
