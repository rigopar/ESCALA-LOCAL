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

rem En desarrollo la pagina corre en el puerto 5173: los enlaces de imagenes deben apuntar a la API
set "ESCALA_URL_PUBLICA=http://localhost:8000"
start "ESCALA API" /D "%~dp0backend" cmd /k ""%~dp0.venv\Scripts\python.exe" -m uvicorn main:app --reload --host 127.0.0.1 --port 8000"
start "ESCALA Frontend" /D "%~dp0frontend" cmd /k "npm run dev -- --host 127.0.0.1"

echo Frontend: http://localhost:5173
echo Backend:  http://localhost:8000/api/salud
