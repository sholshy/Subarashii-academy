@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

echo ==============================================================
echo   SUBARASHII YGO TOOLS - COMPILADOR LOCAL PARA WINDOWS (.EXE)
echo ==============================================================
echo.

set "PYTHON_CMD="
where py >nul 2>&1
if %errorlevel%==0 (
    py -3.11 --version >nul 2>&1
    if !errorlevel!==0 (
        set "PYTHON_CMD=py -3.11"
    ) else (
        set "PYTHON_CMD=py -3"
    )
)

if "%PYTHON_CMD%"=="" (
    where python >nul 2>&1
    if %errorlevel%==0 (
        set "PYTHON_CMD=python"
    )
)

if "%PYTHON_CMD%"=="" (
    echo [ERROR] No se encontro Python instalado en este PC.
    echo Instala Python 3.11 desde https://www.python.org/downloads/
    echo (asegurate de marcar "Add python.exe to PATH") y vuelve a ejecutar este archivo.
    pause
    exit /b 1
)

echo [1/4] Usando Python: %PYTHON_CMD%
if not exist ".venv\Scripts\python.exe" (
    echo [2/4] Creando entorno virtual .venv...
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Fallo la creacion del entorno virtual.
        pause
        exit /b 1
    )
) else (
    echo [2/4] Entorno virtual .venv encontrado.
)

echo [3/4] Instalando dependencias de escritorio (requirements-desktop.txt)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements-desktop.txt
if errorlevel 1 (
    echo [ERROR] Fallo la instalacion de dependencias.
    pause
    exit /b 1
)

echo [4/4] Compilando YGO_Tools.exe con PyInstaller...
".venv\Scripts\python.exe" build_exe.py
if errorlevel 1 (
    echo [ERROR] Fallo la compilacion con PyInstaller.
    pause
    exit /b 1
)

echo.
echo ==============================================================
echo   LISTO! Ejecutable generado en:
echo   %~dp0dist\YGO_Tools\YGO_Tools.exe
echo ==============================================================
echo.

set "ISCC_PATH=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ISCC_PATH%" (
    echo Inno Setup 6 detectado. Generando instalador YGOTools_Installer.exe...
    "%ISCC_PATH%" installer_script.iss
    if not errorlevel 1 (
        echo Instalador generado en: %~dp0Output\YGOTools_Installer.exe
    )
)

echo Abriendo carpeta del ejecutable...
explorer "%~dp0dist\YGO_Tools"
pause
