@echo off
setlocal
cd /d "%~dp0"
if /i "%~1"=="--version" (
    type VERSION
    exit /b 0
)
if not exist ".venv\Scripts\python.exe" (
    echo Run Setup.cmd first.
    pause
    exit /b 1
)
echo Syncing prices and icons...
".venv\Scripts\python.exe" -E -s -B -X utf8 sync.py
if errorlevel 1 echo Sync incomplete. Starting with available cached data.
".venv\Scripts\python.exe" -E -s -B -X utf8 overlay.py
set "result=%errorlevel%"
pause
exit /b %result%
