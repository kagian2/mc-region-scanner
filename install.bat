@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   Installing Region Scanner
echo ============================================
echo.
echo This installs the required libraries directly into your Python
echo (no virtual environment is created).
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [ERROR] Python 3 was not found on your PATH.
    echo         Install it from https://www.python.org/downloads/ and
    echo         tick "Add python.exe to PATH", then run this again.
    echo.
    pause
    exit /b 1
)

echo Using: %PY%
echo Upgrading pip ...
%PY% -m pip install --upgrade pip

echo Installing Region Scanner ...
%PY% -m pip install .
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
echo To start the app, double-click  RegionScanner.pyw
echo Or from a terminal:  region-scanner --gui
echo.
pause
endlocal
