### Task 5: `run.bat` modes

**Files:** Modify `run.bat` only

**Parsing (evaluate early, before venv if possible for monitor/close):**

1. If `%~1` == `monitor` (case-insensitive) → MODE=monitor
2. If `%~1` == `close` → MODE=close, CLOSE_TARGET=%~2 (if empty → `all`)
3. If `%~2` == `close` → MODE=close, CLOSE_TARGET=%~1 (symbol form `XAUUSD close`)
4. Else keep SYMBOL/RISK/TF/LOTS from %1-%4; if %5 is buy|sell|close:
   - close → MODE=close, CLOSE_TARGET=%SYMBOL%
   - buy/sell → MODE=buy|sell as today
5. Default MODE=buy when opening

Update usage banner:
```
run.bat close all
run.bat close 123456789
run.bat XAUUSD close
run.bat monitor
run.bat XAUUSD 100 M5 0.01 buy|sell
```

After venv install, invoke:

```bat
if /I "%MODE%"=="monitor" (
  echo Starting portfolio monitor...
  python main.py --monitor
) else if /I "%MODE%"=="close" (
  echo Closing MT5 positions target=%CLOSE_TARGET% ...
  python main.py --close %CLOSE_TARGET%
) else if /I "%MODE%"=="sell" (
  ... existing sell ...
) else (
  ... existing buy ...
)
```

Validate MODE in {buy,sell,close,monitor}. Fail fast on invalid.

For close/monitor modes, still allow creating venv (needed for python) but skip misleading “Opening BUY” messages.

Do NOT commit.
Sanity: `cmd /c "run.bat close"` should eventually call `--close all` (after venv — or at least set CLOSE_TARGET=all). Prefer verifying bat text + a dry parse if full pip is too slow; at minimum grep that python lines are correct.

## Global Constraints

- close hits MT5 via `--close`, not `--close-now` / empty active_trades
- monitor → `--monitor`
