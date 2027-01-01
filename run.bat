@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

echo Starting MT5 Trading Bot...
echo Usage:
echo   run.bat live BTCUSD 100 M5
echo   run.bat live BTCUSD 100 M5 0.01 5
echo   run.bat dry BTCUSD 100 M5
echo   run.bat close all
echo   run.bat close 123456789
echo   run.bat XAUUSD close
echo   run.bat monitor
echo   run.bat XAUUSD 100 M5 0.01 buy^|sell
echo.
echo Modes:
echo   live = continuous hybrid ATR+ML watch: BUY/SELL scores each poll, REAL orders + flip
echo   dry  = same pipeline, simulated only (NO ORDERS)
echo   buy/sell = immediate market order; close flattens; monitor watches portfolio.
echo.
echo LOTS default 0.01 — raise only if your free margin allows it.
echo Prerequisites:
echo   1. MetaTrader 5 Desktop is open and logged in
echo   2. AutoTrading MUST be ON ^(green toolbar button^) — otherwise orders are blocked
echo   3. Tools -^> Options -^> Expert Advisors -^> Allow algorithmic trading
echo   4. Symbol in Market Watch ^(exact name, e.g. XAUUSD^)
echo   5. Watch the position under Toolbox -^> Trade
echo.

REM Parse mode before venv so monitor/close/dry/live do not look like a symbol
set "MODE="
set "CLOSE_TARGET="
set "LOTS="
if /I "%~1"=="monitor" (
  set "MODE=monitor"
) else if /I "%~1"=="close" (
  set "MODE=close"
  set "CLOSE_TARGET=%~2"
  if "!CLOSE_TARGET!"=="" set "CLOSE_TARGET=all"
) else if /I "%~1"=="dry" (
  set "MODE=dry"
  set "SYMBOL=%~2"
  if "!SYMBOL!"=="" set "SYMBOL=BTCUSD"
  set "RISK=%~3"
  if "!RISK!"=="" set "RISK=100"
  set "TIMEFRAME=%~4"
  if "!TIMEFRAME!"=="" set "TIMEFRAME=M5"
) else if /I "%~1"=="live" (
  set "MODE=live"
  set "SYMBOL=%~2"
  if "!SYMBOL!"=="" set "SYMBOL=BTCUSD"
  set "RISK=%~3"
  if "!RISK!"=="" set "RISK=100"
  set "TIMEFRAME=%~4"
  if "!TIMEFRAME!"=="" set "TIMEFRAME=M5"
  set "LOTS=%~5"
) else if /I "%~2"=="close" (
  set "MODE=close"
  set "CLOSE_TARGET=%~1"
) else (
  set "SYMBOL=%~1"
  if "!SYMBOL!"=="" set "SYMBOL=XAUUSD"
  set "RISK=%~2"
  if "!RISK!"=="" set "RISK=100"
  set "TIMEFRAME=%~3"
  if "!TIMEFRAME!"=="" set "TIMEFRAME=M5"
  set "LOTS=%~4"
  if "!LOTS!"=="" set "LOTS=0.01"
  set "MODE=%~5"
  if "!MODE!"=="" set "MODE=buy"
  if /I "!MODE!"=="close" set "CLOSE_TARGET=!SYMBOL!"
)

set "MODE_OK="
for %%A in (buy sell close monitor dry live) do if /I "!MODE!"=="%%A" set "MODE_OK=1"
if not defined MODE_OK (
  echo ERROR: Invalid mode "!MODE!". Use live, dry, buy, sell, close, or monitor.
  pause
  exit /b 1
)

if /I "!MODE!"=="live" (
  echo Using HYBRID LIVE continuous watch ^(REAL ORDERS^):
  echo   Symbol    = !SYMBOL!
  echo   Risk      = !RISK!
  echo   Timeframe = !TIMEFRAME!
  if defined LOTS echo   Lots      = !LOTS!
  echo   Mode      = live — real-time BUY/SELL watch, enter, manage, close, repeat
  echo   Flip      = ON ^(reverse when opposite ML edge is strong^)
  echo.
) else if /I "!MODE!"=="dry" (
  echo Using DRY-RUN hybrid:
  echo   Symbol    = !SYMBOL!
  echo   Risk      = !RISK!
  echo   Timeframe = !TIMEFRAME!
  echo   Mode      = dry ^(NO ORDERS^)
  echo.
) else if /I "!MODE!"=="buy" (
  echo Using:
  echo   Symbol    = !SYMBOL!
  echo   Risk      = !RISK!
  echo   Timeframe = !TIMEFRAME!
  echo   Lots      = !LOTS!
  echo   Mode      = !MODE!
  echo.
) else if /I "!MODE!"=="sell" (
  echo Using:
  echo   Symbol    = !SYMBOL!
  echo   Risk      = !RISK!
  echo   Timeframe = !TIMEFRAME!
  echo   Lots      = !LOTS!
  echo   Mode      = !MODE!
  echo.
)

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
if /I "!MODE!"=="dry" (
  python -m pip install -e ".[dev,research]"
) else if /I "!MODE!"=="live" (
  python -m pip install -e ".[dev,research]"
) else (
  python -m pip install -e ".[dev]"
)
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
if /I "!MODE!"=="live" (
  echo Starting HYBRID LIVE continuous watch on !SYMBOL! ^(risk=!RISK!, tf=!TIMEFRAME!^) — REAL ORDERS...
  echo Watch console for: [watch] bid/ask BUY_p/SELL_p action=ENTER_BUY^|ENTER_SELL^|HOLD^|WAIT
  echo NOTE: requires trained model + AutoTrading ON.
  echo   python -m tradingbot.cli.research train --symbol !SYMBOL! --timeframe !TIMEFRAME!
  REM Optional 6th arg = poll seconds (default 5). Example: run.bat live BTCUSD 100 M5 0.01 5
  set "POLL=%~6"
  if "!POLL!"=="" set "POLL=5"
  if defined LOTS (
    python main.py !SYMBOL! --risk !RISK! --timeframe !TIMEFRAME! --lots !LOTS! --hybrid-live --continuous --flip --poll-seconds !POLL!
  ) else (
    python main.py !SYMBOL! --risk !RISK! --timeframe !TIMEFRAME! --hybrid-live --continuous --flip --poll-seconds !POLL!
  )
) else if /I "!MODE!"=="dry" (
  echo Starting HYBRID DRY-RUN continuous watch on !SYMBOL! ^(risk=!RISK!, tf=!TIMEFRAME!^) — zero orders...
  echo NOTE: requires a trained model. If missing, run:
  echo   python -m tradingbot.cli.research train --symbol !SYMBOL! --timeframe !TIMEFRAME!
  python main.py !SYMBOL! --risk !RISK! --timeframe !TIMEFRAME! --dry-run --hybrid --continuous --poll-seconds 5
) else if /I "!MODE!"=="monitor" (
  echo Starting portfolio monitor...
  python main.py --monitor
) else if /I "!MODE!"=="close" (
  echo Closing MT5 positions target=!CLOSE_TARGET! ...
  python main.py --close !CLOSE_TARGET!
) else if /I "!MODE!"=="sell" (
  echo Opening SELL on !SYMBOL! ^(risk=!RISK!, tf=!TIMEFRAME!, lots=!LOTS!^) then monitoring...
  python main.py !SYMBOL! --risk !RISK! --timeframe !TIMEFRAME! --lots !LOTS! --buy-now --side sell
) else (
  echo Opening BUY on !SYMBOL! ^(risk=!RISK!, tf=!TIMEFRAME!, lots=!LOTS!^) then monitoring...
  python main.py !SYMBOL! --risk !RISK! --timeframe !TIMEFRAME! --lots !LOTS! --buy-now --side buy
)
set "EXITCODE=!ERRORLEVEL!"

echo.
if not "!EXITCODE!"=="0" echo Bot exited with code !EXITCODE!
pause
exit /b !EXITCODE!
