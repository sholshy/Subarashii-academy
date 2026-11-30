@echo off
title Diagnostico y Salud del Sistema - Subarashii YGO Tools
echo ============================================================
echo   SUBARASHII YGO TOOLS - DIAGNOSTICO DE SALUD DEL SISTEMA
echo ============================================================
echo.
cd /d "%~dp0"

set PYTHON_EXEC=python
if exist ".venv\Scripts\python.exe" (
    set PYTHON_EXEC=.venv\Scripts\python.exe
)

echo Ejecutando verificacion de bases de datos, web y torneos...
echo.

"%PYTHON_EXEC%" system_checker.py %*

echo.
echo ============================================================
echo Opciones:
echo   [R] Reparar y sanear automaticamente advertencias o huerfanos
echo   [Enter] Salir
echo ============================================================
set /p USER_CHOICE="Seleccione una opcion [R / Enter para salir]: "

if /i "%USER_CHOICE%"=="R" (
    echo.
    echo Ejecutando saneamiento y auto-reparacion...
    echo.
    "%PYTHON_EXEC%" system_checker.py --repair
    echo.
    echo Proceso completado. Presione cualquier tecla para salir...
    pause >nul
)
