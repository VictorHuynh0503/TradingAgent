### Task 4: `run.bat` 5th mode argument

**Files:**
- Modify: `run.bat` only

**Interfaces:**
- Produces: `run.bat SYMBOL RISK TF LOTS [buy|sell|close]`
- Default MODE=buy when 5th arg omitted
- Invalid mode fails fast BEFORE venv/pip section

- [ ] **Step 1: Update banner + args**

Change top usage to:

```bat
echo Usage: run.bat [SYMBOL] [RISK] [TIMEFRAME] [LOTS] [buy^|sell^|close]
echo Example: run.bat XAUUSD 100 M5 0.01 sell
echo.
echo Modes: buy (default) opens market BUY; sell opens SELL; close flattens tracked trades.
```

Immediately after LOTS defaults (and BEFORE Python/venv section), add mode parse + validation + Using block that includes Mode. Remove duplicate older Using block without Mode.

```bat
set "MODE=%~5"
if "%MODE%"=="" set "MODE=buy"
set "MODE_OK="
for %%A in (buy sell close) do if /I "!MODE!"=="%%A" set "MODE_OK=1"
if not defined MODE_OK (
  echo ERROR: Invalid mode "%MODE%". Use buy, sell, or close.
  pause
  exit /b 1
)

echo Using:
echo   Symbol    = %SYMBOL%
echo   Risk      = %RISK%
echo   Timeframe = %TIMEFRAME%
echo   Lots      = %LOTS%
echo   Mode      = %MODE%
echo.
```

(Controller note: clear MODE_OK before the for-loop as shown.)

- [ ] **Step 2: Map mode to python flags** at the end:

```bat
if /I "%MODE%"=="close" (
  echo Closing bot-tracked trades on %SYMBOL% ...
  python main.py %SYMBOL% --risk %RISK% --timeframe %TIMEFRAME% --lots %LOTS% --close-now
) else if /I "%MODE%"=="sell" (
  echo Opening SELL on %SYMBOL% ^(risk=%RISK%, tf=%TIMEFRAME%, lots=%LOTS%^) then monitoring...
  python main.py %SYMBOL% --risk %RISK% --timeframe %TIMEFRAME% --lots %LOTS% --buy-now --side sell
) else (
  echo Opening BUY on %SYMBOL% ^(risk=%RISK%, tf=%TIMEFRAME%, lots=%LOTS%^) then monitoring...
  python main.py %SYMBOL% --risk %RISK% --timeframe %TIMEFRAME% --lots %LOTS% --buy-now --side buy
)
```

Also update the early echo that still says "This opens a market BUY immediately..." so it reflects buy/sell/close modes.

- [ ] **Step 3: Sanity-check**

Run: `cmd /c "run.bat XAUUSD 100 M5 0.01 nope"`  
Expected: ERROR invalid mode, exit before creating/activating venv / pip install.

Optional: confirm valid mode string appears in Using block without running full install — you may stop after seeing Mode= by interrupting, or just verify the batch file text is correct if pip would take too long.

- [ ] **Step 4: Commit** — SKIP. Do not commit.

## Global Constraints

- Default omitted 5th arg = `buy`
- close maps to `--close-now`; sell to `--buy-now --side sell`; buy to `--buy-now --side buy`
