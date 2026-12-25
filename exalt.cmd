@echo off
setlocal
cd /d "%~dp0"
set "release="
for /f "delims=0123456789." %%V in (VERSION) do exit /b 1
set /p "release="<VERSION
if not exist "Exalted-v%release%.cmd" (
    echo Cannot find the launcher matching VERSION. Check the installation folder.
    exit /b 1
)
if /i "%~1"=="--version" "Exalted-v%release%.cmd" --version
"Exalted-v%release%.cmd"
