@echo off
setlocal
echo Starting MT5 Trading Bot...
echo Usage: run.bat [SYMBOL] [RISK] [TIMEFRAME]
echo Example: run.bat BTCUSD 300 M5
echo.

REM Read parameters (defaults if not provided)
set "SYMBOL=%~1"
if "%SYMBOL%"=="" set "SYMBOL=BTCUSDm"

set "RISK=%~2"
if "%RISK%"=="" set "RISK=300"

set "TIMEFRAME=%~3"
if "%TIMEFRAME%"=="" set "TIMEFRAME=M5"

echo Using:
echo   Symbol    = %SYMBOL%
echo   Risk      = %RISK%
echo   Timeframe = %TIMEFRAME%
echo.

REM Create virtual environment if it doesn't exist
if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
)

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate

REM Install requirements
echo Installing requirements...
pip install -r requirements.txt

REM Run the application
echo Starting application...
python main.py %SYMBOL% --risk %RISK% --timeframe %TIMEFRAME%

pause