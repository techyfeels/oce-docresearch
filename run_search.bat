@echo off
REM ---------------------------------------------------------------------------
REM  OCE Document Search - drag a project folder (or files) onto this file.
REM  Results are written to results\<folder name>\results.xlsx
REM
REM  To use a different search-term list, change the TERMS line below
REM  (for example config\terms_oce.yaml). No other change is needed.
REM ---------------------------------------------------------------------------
set "TERMS=config\terms_drywall.yaml"

cd /d "%~dp0"

REM Find Python: "python" first, then the Windows "py" launcher.
set "PY="
python --version >nul 2>&1 && set "PY=python"
if not defined PY (py -3 --version >nul 2>&1 && set "PY=py -3")
if not defined PY (
  echo Python was not found. Install Python 3.10+ from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during setup. See README.md, section 1.
  pause
  exit /b 1
)

if not exist "%TERMS%" (
  echo Search-term file not found: %TERMS%
  echo Edit the TERMS line at the top of run_search.bat.
  pause
  exit /b 1
)

if "%~1"=="" (
  echo Drag a project folder onto this file, or run:
  echo   %PY% -m docsearch --terms %TERMS% --out results\MyProject "C:\path\to\project"
  pause
  exit /b 1
)

%PY% -m docsearch --terms "%TERMS%" --out "results\%~n1" --project "%~n1" %*
echo.
echo Open results\%~n1\results.xlsx to review the matches.
pause
