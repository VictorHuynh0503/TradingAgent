# Task 3 report: direction-aware open + `run()` API + CLI wiring

## Status

Done. Not committed.

## What changed

- `tests/unit/test_market_signal.py` — brief test verbatim, including the 20-row OHLC fixture (not the plan’s 1-row frame).
- `src/tradingbot/runtime/live_bot.py`
  - `build_market_signal(direction)`: 0 uses ask, 1 uses bid. Invalid direction raises `ValueError`. Price history still requires `len(df) >= 20`.
  - `open_and_track(direction)` logs and executes that side.
  - Thin wrappers `build_market_buy_signal` / `open_buy_and_track` call direction `0`.
  - `run(buy_now=False, *, side="buy", open_now=False, close_now=False)`: `buy_now` sets `open_now`; `close_now` calls `close_active_trades()` then `cleanup()` and returns; startup Telegram text includes `/close`; `open_now` uses `open_and_track`; ATR wait path still calls `check_for_signals()` when not `open_now`.
- `src/tradingbot/cli/live.py` `main()`: log line includes `side`, `buy_now`, `close_now`; `bot.run(side=args.side, open_now=args.buy_now, close_now=args.close_now)`; preflight hint ends with ` buy`.
- `run.bat` not edited. `check_atr_signal` not edited.

## TDD

1. RED: `venv\Scripts\python.exe -m pytest tests/unit/test_market_signal.py -v` failed with `AttributeError: 'LiveTradingBot' object has no attribute 'build_market_signal'`.
2. GREEN: `venv\Scripts\python.exe -m pytest tests/unit/test_live_cli.py tests/unit/test_close_active_trades.py tests/unit/test_market_signal.py -v` → 8 passed, 14 matplotlib/pyparsing warnings (pre-existing import noise).

## Self-review

- SELL entry is `tick.bid` (110.0 in the fixture). BUY still uses `tick.ask` inside the same ternary; that branch has no new unit test.
- `close_now` returns before the monitor `try`/`finally`, so `cleanup()` runs once.
- `close_now` still requires `ensure_trading_ready` first, matching the plan. A not-ready terminal raises before flatten.
- Any `side` other than `buy` (case-insensitive) maps to SELL. CLI `--side` only allows `buy|sell`.
- `buy_now=True` forces `open_now` and does not overwrite an explicit `side`. CLI passes `open_now=args.buy_now` and `side=args.side`, so `--buy-now --side sell` opens a SELL.
- Startup command list now includes `/close`.
- No commit.

## Concerns

- `run()` open/close branches are untested; only SELL bid pricing is covered.
- No live MT5 check.
