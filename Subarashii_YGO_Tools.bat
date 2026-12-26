@echo off
chcp 65001 >nul
echo ======================================================
echo   Iniciando YGO Tools - Subarashii
echo ======================================================
cd /d "%~dp0"

if exist "dist\YGO_Tools\YGO_Tools.exe" (
    start "" "dist\YGO_Tools\YGO_Tools.exe"
    exit /b 0
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py
) else (
    python main.py
)

if errorlevel 1 (
    echo.
    echo [ERROR] No se pudo iniciar YGO Tools.
    echo Si es un PC nuevo, ejecuta primero Compilar_Ejecutable_Windows.bat
    pause
)
