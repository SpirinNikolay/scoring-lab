@echo off
setlocal
set LAB_RESTORE=
cd /d "%~dp0"
set "PY=..\..\work\env\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto fail
"%PY%" prepare.py || goto fail
"%PY%" manage.py migrate --noinput || goto fail
"%PY%" manage.py shell -c "from django.contrib.auth.models import User; exit(0 if User.objects.filter(is_superuser=True).exists() else 1)"
if errorlevel 1 (
    "%PY%" manage.py createsuperuser || goto fail
)
"%PY%" manage.py runserver 127.0.0.1:8000 --noreload --insecure
:fail
pause

