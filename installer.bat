@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "RETIRER=0"
set "TESTMODE=0"
for %%A in (%*) do (
    if /I "%%~A"=="/retirer" set "RETIRER=1"
    if /I "%%~A"=="/test" set "TESTMODE=1"
)

if "%RETIRER%"=="1" (
    echo === Desinstallation de l'Assistant tactile ===
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0outils\installer-systeme.ps1" -Retirer
    if "%TESTMODE%"=="0" pause
    exit /b %ERRORLEVEL%
)

echo === Installation de l'Assistant tactile ===
echo.

set "PYCMD="
where py >nul 2>&1
if %ERRORLEVEL%==0 (
    py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if %ERRORLEVEL%==0 set "PYCMD=py -3"
)

if not defined PYCMD (
    where python >nul 2>&1
    if %ERRORLEVEL%==0 (
        python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
        if %ERRORLEVEL%==0 set "PYCMD=python"
    )
)

if not defined PYCMD (
    echo Python 3.10+ est requis mais n'a pas ete trouve.
    echo Ouverture de la page de telechargement...
    start "" "https://www.python.org/downloads/"
    if "%TESTMODE%"=="0" pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo   [1/5] Creation de l'environnement virtuel Python (.venv)...
    %PYCMD% -m venv .venv
    if errorlevel 1 (
        echo Echec de la creation de .venv.
        if "%TESTMODE%"=="0" pause
        exit /b 1
    )
) else (
    echo   [1/5] Environnement virtuel .venv deja present.
)

echo   [2/5] Installation des dependances...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Echec de l'installation des dependances.
    if "%TESTMODE%"=="0" pause
    exit /b 1
)

if "%TESTMODE%"=="1" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0outils\installer-systeme.ps1" -Test
    exit /b %ERRORLEVEL%
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0outils\installer-systeme.ps1"
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
