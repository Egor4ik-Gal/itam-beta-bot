@echo off
cd /d "%~dp0"
set "PYTHONPATH=.deps"
set "ITAM_DEMO=0"
python bot.py
pause
