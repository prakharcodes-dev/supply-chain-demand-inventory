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
    echo Jarvius: creating virtual environment...
    %PYTHON% -m venv .venv
    if errorlevel 1 goto setup_failed
)

".venv\Scripts\python.exe" dependency_check.py
if errorlevel 1 (
    echo Jarvius: repairing missing dependencies...
    if defined JARVIUS_DEBUG (
        ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    ) else (
        ".venv\Scripts\python.exe" -m pip install -r requirements.txt > "%TEMP%\jarvius-dependencies.log" 2>&1
    )
    if errorlevel 1 goto setup_failed
    ".venv\Scripts\python.exe" dependency_check.py
    if errorlevel 1 goto setup_failed
)

echo Jarvius: starting...
".venv\Scripts\python.exe" jarvius_gui.py
if errorlevel 1 goto app_failed
exit /b 0

:no_python
echo Python was not found. Install Python and enable "Add Python to PATH", then run this file again.
pause
exit /b 1

:setup_failed
echo ERROR: Jarvius dependency setup failed. Review the pip output in %TEMP%\jarvius-dependencies.log or rerun with JARVIUS_DEBUG=1.
pause
exit /b 1

:app_failed
echo ERROR: Jarvius could not start. Review the traceback above.
pause
exit /b 1
