@echo off
rem Starts MASSAB from this folder. The first time, it sets up Python's packages
rem in .venv first (a few minutes), and it does that again whenever
rem requirements.txt changes or .venv was made with another Python.
rem Once MASSAB has opened, MASSAB.lnk (with the M icon) does the same job.
rem The installer (MASSAB-Setup-x.y.z.exe on the Releases page) needs none of this.
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
set "STAMP=.venv\massab-requirements.txt"

rem MASSAB needs Python 3.14: onnxruntime, which reads the screen, has no 3.15 build yet.
if exist "%PY%" "%PY%" -c "import sys; sys.exit(sys.version_info[:2] != (3, 14))" >nul 2>&1 && goto check_packages
if exist .venv (
    echo The .venv folder was made with another Python. Making it again with Python 3.14.
    rmdir /s /q .venv
)
echo Setting up MASSAB for the first time. This takes a few minutes.
echo.
py -3.14 -m venv .venv 2>nul
if not exist "%PY%" (
    echo.
    echo Python 3.14 isn't installed. Get it from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" while installing, then run MASSAB.bat again.
    pause
    exit /b 1
)

:check_packages
fc /b requirements.txt "%STAMP%" >nul 2>&1 && goto start
echo Installing the Python packages MASSAB needs...
"%PY%" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
    echo.
    echo Installing packages failed. Check your internet connection and run MASSAB.bat again.
    pause
    exit /b 1
)
copy /y requirements.txt "%STAMP%" >nul

:start
start "" ".venv\Scripts\pythonw.exe" app\gui.py
