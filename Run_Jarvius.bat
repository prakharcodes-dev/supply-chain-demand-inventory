@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if not errorlevel 1 (
    set "PYTHON=python"
    goto have_python
)

where py >nul 2>nul
if not errorlevel 1 (
    set "PYTHON=py -3"
    goto have_python
)

goto no_python

:have_python

if not exist ".venv\Scripts\python.exe" (
    echo Creating Jarvius virtual environment...
    %PYTHON% -m venv .venv
    if errorlevel 1 goto setup_failed
)

echo Checking Jarvius dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto setup_failed

echo Starting Jarvius desktop dashboard...
".venv\Scripts\python.exe" jarvius_gui.py
if errorlevel 1 goto app_failed
exit /b 0

:no_python
echo Python was not found. Install Python and enable "Add Python to PATH", then run this file again.
pause
exit /b 1

:setup_failed
echo Setup failed. Check your internet connection and Python installation, then try again.
pause
exit /b 1

:app_failed
echo Jarvius exited with an error.
pause
exit /b 1
