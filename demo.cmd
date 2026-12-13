@echo off
cd /d "%~dp0"
set "PYTHONPATH=.deps"
set "ITAM_DEMO=1"
echo http://127.0.0.1:53128
python server.py
pause
