@echo off
REM 14.40-research - one command. Starts the harness, then opens the index page.
REM
REM On the console: DNS -> this PC, then Settings > User's Guide > index.

setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo [x] python not on PATH
  exit /b 1
)

python -c "import cryptography" >nul 2>nul
if errorlevel 1 (
  echo [.] installing cryptography
  python -m pip install --quiet cryptography
)

echo.
echo [.] starting harness - DNS 53, HTTPS 443, HTTP 8080
echo [.] if DNS/HTTPS fail to bind, run this from an Administrator prompt
echo.

start "" /b cmd /c "timeout /t 3 >nul & start "" http://127.0.0.1:8080/"

python "%~dp0tools\ps5_guide_host.py" --http-port 8080
