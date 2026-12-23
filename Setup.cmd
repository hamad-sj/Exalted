@echo off
setlocal
cd /d "%~dp0"
echo Exalted - install pinned dependencies in .venv
python -I -c "import sys,struct;sys.exit(sys.version_info[:2]!=(3,13) or struct.calcsize('P')!=8)" || goto wrong
python -I -m venv .venv || goto fail
".venv\Scripts\python.exe" -I -B tk_runtime.py || goto fail
".venv\Scripts\python.exe" -I -m pip --isolated install --index-url https://pypi.org/simple --only-binary :all: --require-hashes -r requirements.txt || goto fail
".venv\Scripts\python.exe" -I -c "import numpy,PIL,tkinter,winrt.windows.media.ocr,winrt.windows.graphics.imaging,winrt.windows.storage.streams,winrt.windows.globalization" || goto fail
echo Ready. Run Sync.cmd to get prices and icons, then Exalted.cmd.
pause
exit /b 0
:wrong
echo Install 64-bit CPython 3.13 with Tk from python.org, and add python to PATH.
:fail
echo Setup stopped. Check the error above. Do not disable hash checks.
pause
exit /b 1
