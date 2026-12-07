@echo off
REM ---------------------------------------------------------------------------
REM  OCE Document Search - check that everything needed is installed.
REM  Shows [OK] / [MISSING] / [INFO] for Python, packages, Tesseract OCR,
REM  LibreOffice and the search-term files, with what to do for each problem.
REM ---------------------------------------------------------------------------
cd /d "%~dp0"

set "PY="
python --version >nul 2>&1 && set "PY=python"
if not defined PY (py -3 --version >nul 2>&1 && set "PY=py -3")
if not defined PY (
  echo [MISSING] Python - install Python 3.10 or newer from https://www.python.org/downloads/
  echo           and tick "Add python.exe to PATH" during setup.
  pause
  exit /b 1
)

%PY% -m docsearch --check
echo.
pause
