@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

<<<<<<< Updated upstream
echo Starting MT5 Trading Bot...
echo Usage: run.bat [SYMBOL] [RISK] [TIMEFRAME] [LOTS]
echo Example: run.bat XAUUSD 100 M5 0.01
echo.
echo This opens a market BUY immediately, then monitors SL/TP in MT5.
echo LOTS default 0.01 — raise only if your free margin allows it.
echo Prerequisites:
echo   1. MetaTrader 5 Desktop is open and logged in
echo   2. AutoTrading MUST be ON ^(green toolbar button^) — otherwise orders are blocked
echo   3. Tools -^> Options -^> Expert Advisors -^> Allow algorithmic trading
echo   4. Symbol in Market Watch ^(exact name, e.g. XAUUSD^)
echo   5. Watch the position under Toolbox -^> Trade
=======
echo Starting MT5 Trading Agent...
echo Usage: run.bat [SYMBOL] [RISK] [TIMEFRAME]
echo Example: run.bat BTCUSDm 300 M5
>>>>>>> Stashed changes
echo.

REM Read parameters (defaults if not provided)
set "SYMBOL=%~1"
if "%SYMBOL%"=="" set "SYMBOL=XAUUSD"

set "RISK=%~2"
if "%RISK%"=="" set "RISK=100"

set "TIMEFRAME=%~3"
if "%TIMEFRAME%"=="" set "TIMEFRAME=M5"

set "LOTS=%~4"
if "%LOTS%"=="" set "LOTS=0.01"

echo Using:
echo   Symbol    = %SYMBOL%
echo   Risk      = %RISK%
echo   Timeframe = %TIMEFRAME%
echo   Lots      = %LOTS%
echo.

REM Prefer Python 3.10-3.12 (MetaTrader5 does not support 3.13+)
set "PY_CMD="
py -3.12 -c "import sys" >nul 2>&1 && set "PY_CMD=py -3.12"
if not defined PY_CMD (
  py -3.11 -c "import sys" >nul 2>&1 && set "PY_CMD=py -3.11"
)
if not defined PY_CMD (
  py -3.10 -c "import sys" >nul 2>&1 && set "PY_CMD=py -3.10"
)
if not defined PY_CMD (
  echo ERROR: Python 3.10, 3.11, or 3.12 not found.
  echo Install one of those versions and ensure the "py" launcher is available.
  echo See README.md for details.
  pause
  exit /b 1
)

echo Using interpreter: %PY_CMD%
for /f "delims=" %%v in ('%PY_CMD% -c "import sys; print(sys.version.split()[0])"') do set "PY_VER=%%v"
echo Python version: %PY_VER%
echo.

REM Require .env for Telegram credentials
if not exist ".env" (
  echo ERROR: .env file not found!
  echo Copy .env.example to .env and set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.
  pause
  exit /b 1
)

if not exist "logs" mkdir logs

REM Recreate venv if missing or not Python 3.10-3.12
set "NEED_VENV=0"
if not exist "venv\Scripts\activate.bat" set "NEED_VENV=1"

if exist "venv\Scripts\python.exe" (
  for /f "delims=" %%v in ('venv\Scripts\python.exe -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"') do set "VENV_VER=%%v"
  echo Existing venv Python: !VENV_VER!
  if /I not "!VENV_VER!"=="3.10" if /I not "!VENV_VER!"=="3.11" if /I not "!VENV_VER!"=="3.12" (
    echo WARNING: venv is not Python 3.10-3.12. Recreating with %PY_CMD%...
    set "NEED_VENV=1"
    rmdir /s /q venv
  )
)

if "!NEED_VENV!"=="1" (
  echo Creating virtual environment with %PY_CMD%...
  %PY_CMD% -m venv venv
  if errorlevel 1 (
    echo Failed to create venv.
    pause
    exit /b 1
  )
)

echo Activating virtual environment...
call venv\Scripts\activate.bat

echo Upgrading pip / setuptools...
python -m pip install --upgrade pip setuptools wheel
if errorlevel 1 (
  echo Failed to upgrade pip.
  pause
  exit /b 1
)

echo Installing package + dependencies...
python -m pip install -e ".[dev]"
if errorlevel 1 (
  echo Editable install failed; falling back to requirements.txt
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Dependency install failed.
    pause
    exit /b 1
  )
)

echo.
<<<<<<< Updated upstream
echo Opening BUY on %SYMBOL% ^(risk=%RISK%, tf=%TIMEFRAME%, lots=%LOTS%^) then monitoring...
python main.py %SYMBOL% --risk %RISK% --timeframe %TIMEFRAME% --lots %LOTS% --buy-now
=======
echo Starting live agent...
python main.py %SYMBOL% --risk %RISK% --timeframe %TIMEFRAME%
>>>>>>> Stashed changes
set "EXITCODE=!ERRORLEVEL!"

echo.
if not "!EXITCODE!"=="0" echo Bot exited with code !EXITCODE!
pause
exit /b !EXITCODE!
