@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run Setup.cmd first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -E -s -B -X utf8 sync.py --extra-uniques
set "result=%errorlevel%"
pause
exit /b %result%
