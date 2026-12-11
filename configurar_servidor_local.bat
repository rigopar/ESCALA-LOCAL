@echo off
setlocal
cd /d "%~dp0"
echo ==============================================
echo  Escala - configuracion del servidor local
echo ==============================================
echo.

echo [1/4] Dependencias de Python y Node...
call "%~dp0preparar.bat"
if errorlevel 1 goto error

echo.
echo [2/4] Base de datos PostgreSQL local...
pushd "%~dp0backend"
"%~dp0.venv\Scripts\python.exe" configurar_bd_local.py
if errorlevel 1 (
    popd
    goto error
)
popd

echo.
echo [3/4] Compilando la pagina para el servidor local...
call npm --prefix "frontend" run build:local
if errorlevel 1 goto error

echo.
echo [4/4] Acceso directo en el escritorio...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\crear_acceso_directo.ps1"
if errorlevel 1 goto error

echo.
echo Configuracion terminada. Abre Escala con el acceso directo "Escala" del escritorio.
pause
exit /b 0

:error
echo.
echo La configuracion no termino. Revisa el mensaje anterior.
pause
exit /b 1
