@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
celery -A config beat --loglevel=info
pause