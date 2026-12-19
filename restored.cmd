@echo off
setlocal
cd /d "%~dp0"
set "PY=..\..\work\env\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
dir /b /ad data\restore-*
set "LAB_RESTORE="
set /p "LAB_RESTORE=Enter restored folder name (restore-...): "
if not defined LAB_RESTORE exit /b 1
"%PY%" manage.py runserver 127.0.0.1:8001 --noreload --insecure
pause
