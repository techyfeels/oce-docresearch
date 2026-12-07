@echo off
REM ---------------------------------------------------------------------------
REM  OCE Document Search - install the Python packages, then check the setup.
REM  Double-click this file once after installing Python and Tesseract OCR
REM  (see README.md, section 1). It is safe to run it again.
REM ---------------------------------------------------------------------------
cd /d "%~dp0"

set "PY="
python --version >nul 2>&1 && set "PY=python"
if not defined PY (py -3 --version >nul 2>&1 && set "PY=py -3")
if not defined PY (
  echo Python was not found.
  echo Install Python 3.10 or newer from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during setup. Then run install.bat again.
  pause
  exit /b 1
)

echo Installing Python packages with: %PY% -m pip install -r requirements.txt
echo.
%PY% -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Package installation FAILED. Check the internet connection and the messages above.
  pause
  exit /b 1
)

echo.
%PY% -m docsearch --check
echo.
pause
