# Task 4 report: `run.bat` 5th mode argument

## Status

Done. `run.bat` only. No commit.

## What changed

- Usage banner: `run.bat [SYMBOL] [RISK] [TIMEFRAME] [LOTS] [buy|sell|close]`, example with `sell`.
- Replaced the “opens a market BUY immediately” line with the three-mode description (buy default, sell, close).
- After LOTS defaults and before the Python/venv section: `MODE` from `%~5`, default `buy`, `MODE_OK` cleared then set only for `buy`/`sell`/`close` (case-insensitive). Invalid mode prints the specified ERROR, `pause`, `exit /b 1`.
- Single Using block now includes `Mode`.
- Launch branch: `close` → `--close-now`; `sell` → `--buy-now --side sell`; else → `--buy-now --side buy`.

## Test

Command (stdin closed so `pause` does not hang):

`cmd /c "run.bat XAUUSD 100 M5 0.01 nope < nul & call echo EXITCODE=%ERRORLEVEL%"`

Result:

- Printed `ERROR: Invalid mode "nope". Use buy, sell, or close.`
- No Python interpreter probe, venv create/activate, or pip install.
- Batch `ERRORLEVEL` after the script was **1**.

Valid-mode path was not executed (would enter venv/pip). Text of the Using block and flag mapping was checked in `run.bat`.

## Concerns

- Invalid mode still calls `pause`, so a non-interactive caller with an open stdin waits for a key. Required by the brief.
- The parent `cmd /c` exit code was 0 because the trailing `echo` succeeded; the script’s own exit code was 1.
