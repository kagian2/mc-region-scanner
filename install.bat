@echo off
REM ====================================================================
REM  mc-region-scanner - Windows installer
REM  Double-click this file to create a local virtual environment and
REM  install the scanner (plus its development tools).
REM ====================================================================
setlocal
cd /d "%~dp0"

echo.
echo ============================================
echo   Installing mc-region-scanner
echo ============================================
echo.

REM --- Locate a Python launcher -------------------------------------
set "PY_CMD="
where py >nul 2>nul && set "PY_CMD=py -3"
if not defined PY_CMD (
    where python >nul 2>nul && set "PY_CMD=python"
)
if not defined PY_CMD (
    echo [ERROR] Python 3.10+ was not found on your PATH.
    echo         Install it from https://www.python.org/downloads/ and
    echo         tick "Add python.exe to PATH", then run this again.
    echo.
    pause
    exit /b 1
)

echo Using Python launcher: %PY_CMD%
echo.

REM --- Create the virtual environment -------------------------------
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment in .venv ...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create the virtual environment.
        pause
        exit /b 1
    )
) else (
    echo Virtual environment already exists, reusing it.
)

set "VENV_PY=.venv\Scripts\python.exe"

echo.
echo Upgrading pip ...
"%VENV_PY%" -m pip install --upgrade pip

echo.
echo Installing mc-region-scanner with development tools ...
"%VENV_PY%" -m pip install -e ".[dev]"
if errorlevel 1 (
    echo [ERROR] Installation failed. See the messages above.
    pause
    exit /b 1
)

echo.
echo ============================================
echo   Success!
echo ============================================
echo.
echo The scanner is installed in the .venv virtual environment.
echo.
echo Next steps:
echo   1^) Activate the environment in a terminal:
echo        .venv\Scripts\activate
echo   2^) Launch the graphical interface:
echo        region-scanner --gui
echo      or scan from the command line, e.g.:
echo        region-scanner "C:\path\to\world\region" --items mace trial_key
echo.
echo   Or run directly without activating:
echo        .venv\Scripts\region-scanner --gui
echo.
pause
endlocal
