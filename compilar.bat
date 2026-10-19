@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Ejecuta preparar.bat primero.
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo Ejecuta preparar.bat primero.
    exit /b 1
)

set "PYTHONPYCACHEPREFIX=%TEMP%\escala-pycache"
echo Revisando la sintaxis de Python...
".venv\Scripts\python.exe" -m py_compile "backend\main.py" "backend\train_yolo_seg.py"
if errorlevel 1 exit /b 1

echo Compilando el frontend...
call npm --prefix "frontend" run build
if errorlevel 1 exit /b 1

echo Compilacion terminada correctamente.
exit /b 0
