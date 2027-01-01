# Task 2 report: `close_active_trades` + Telegram `/close`

## Status

Done. Not committed.

## What changed

- `tests/unit/test_close_active_trades.py` — brief tests verbatim (`LiveTradingBot.__new__` stub, empty book, mixed success/failure).
- `src/tradingbot/runtime/live_bot.py`
  - `/close` registered in `_setup_telegram_commands` via `_handle_close`.
  - `close_active_trades()` flattens only `self.active_trades` through `mt5_core.close_position(ticket, symbol, volume)`. Success pops the ticket; failure stays tracked. Empty book returns `skipped_empty=True` and sends the no-trades Telegram line. Non-empty sends the closed/failed summary.
  - `_handle_stop_algo` unchanged (sets `running=False` only). `run()` / CLI `close_now` not wired.

## TDD

1. RED: both tests failed with `AttributeError: 'LiveTradingBot' object has no attribute 'close_active_trades'`.
2. GREEN: `venv\Scripts\python.exe -m pytest tests/unit/test_close_active_trades.py -v` → 2 passed, 14 matplotlib/pyparsing warnings (pre-existing import noise).

## Self-review

- Closes only this process’s `active_trades`. Untracked MT5 positions are not queried.
- `close_position(ticket, symbol, volume) -> bool` matches `MT5Core.close_position` in `src/tradingbot/adapters/mt5.py`.
- Volume uses `remaining_lot_size` or `0.0`. A missing size still calls close with 0.0 and, on failure, keeps the ticket.
- `/close` is not listed in the startup command string near the bot’s Telegram intro (`/tradestatus, /stopalgo, ...`). Handler is registered; the help text was left as-is because the brief did not ask to change it.
- Tests do not call `_handle_close` directly; the handler is a one-line delegate.
- Brief test file imports unused `SimpleNamespace` (kept verbatim).
- No commit.

## Concerns

- Startup Telegram help still omits `/close`.
- Zero volume when `remaining_lot_size` is missing is untested.
- No live MT5 check.
