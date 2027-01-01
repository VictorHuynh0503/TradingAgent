# Task 5 Verification Report

**Status:** DONE (automated portion)

## Tests

Command:
```
venv\Scripts\python.exe -m pytest tests/unit/test_live_cli.py tests/unit/test_close_active_trades.py tests/unit/test_market_signal.py tests/unit/test_features_and_risk.py -v
```

Result: **13 passed**, 14 pre-existing matplotlib/pyparsing warnings.

## Manual MT5 checks

Deferred to operator (requires live MT5 + AutoTrading):
1. `run.bat XAUUSD 100 M5 0.01 buy`
2. Telegram `/close`
3. `run.bat XAUUSD 100 M5 0.01 sell`
4. `run.bat XAUUSD 100 M5 0.01 close` on fresh process

## Fix: trades lock

`LiveTradingBot._trades_lock` serializes `active_trades` access. `close_active_trades` holds it across snapshot, `close_position`, and pop. `monitor_trades` holds it for the monitoring pass and pops. Price fetch stays outside the lock. `/tradestatus`, `/trades`, and new-ticket insert also take the lock so they do not resize the dict mid-iteration.

Command:
```
venv\Scripts\python.exe -m pytest tests/unit/test_close_active_trades.py tests/unit/test_market_signal.py tests/unit/test_live_cli.py -v
```

Result: **8 passed**, 14 pre-existing matplotlib/pyparsing warnings, in 0.89s.
