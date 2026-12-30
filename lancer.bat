@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Environnement virtuel introuvable (.venv).
    echo Lance d'abord installer.bat pour preparer l'installation.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m server.main %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%
