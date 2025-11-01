@echo off
echo Starting MT5 Monitor...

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
python main.py BTCUSD --risk 10 --atr-sl 3.0 --atr-min 1.75 --atr-max 2.0

pause