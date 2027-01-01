# Portfolio Task 3 report — CLI `--close` / `--monitor` wiring

## Status
Done. Parser accepts optional `symbol`, `--close`, `--close-now` (alias to close `all`), and `--monitor`, mutually exclusive with `--buy-now`. `main()` dispatches close/monitor through `PortfolioManager` and does not construct `LiveTradingBot`. Buy/sell still uses `LiveTradingBot` with `close_now=False`. `run_monitor` is a one-line stub that logs and returns. `run.bat` not edited. No commit.

## TDD
1. RED parser: `venv\Scripts\python.exe -m pytest tests/unit/test_live_cli.py::test_parser_close_all tests/unit/test_live_cli.py::test_parser_monitor tests/unit/test_live_cli.py::test_parser_close_now_alias_flag_exists -q --tb=line` → 3 failed. `--close` was only a prefix of `--close-now` (`Namespace` has no `close`). `--monitor` and bare `--close-now` exited 2 because `symbol` was required.
2. GREEN parser: same file `tests/unit/test_live_cli.py -q` → 8 passed (5 existing side/buy/close-now tests plus the 3 new parser tests).
3. RED dispatch: `tests/unit/test_live_cli.py` plus `tests/unit/test_portfolio.py::test_run_monitor_stub_logs_and_returns` → 8 failed, 9 passed. Close/monitor still ran the live-bot preflight and never called `close_target` / `run_monitor`. `PortfolioManager` had no `run_monitor` (`AttributeError`). Existing buy-now assertion stayed green.
4. GREEN: `venv\Scripts\python.exe -m pytest tests/unit/test_live_cli.py tests/unit/test_portfolio.py -q --tb=short` → 31 passed, 14 matplotlib/pyparsing warnings (pre-existing).

## Behavior
- `symbol` is `nargs="?"`, `default=None`.
- Mode group: `--buy-now` | `--close` (`nargs="?"`, `const=""`, `default=None`) | `--close-now` | `--monitor`.
- Close target: `--close-now` with no `--close` value → `"all"`. `--close` with a value uses that value. `--close` with no value uses the positional symbol, or `"all"` when the symbol is omitted.
- Close/monitor connect: if a symbol is set, `ensure_trading_ready(symbol)`; otherwise `initialize()` and require `get_account_info()`. Preflight failure shuts MT5 down and returns 2.
- Close calls `PortfolioManager(core).close_target(...)`, prints `Closed` / `Failed` / `Error`, shuts down, returns 1 when `error` or `failed` is set, else 0. No `LiveTradingBot`.
- `--monitor` uses the same connect rules, calls `pm.run_monitor(telegram_bot=telegram_bot)`, shuts down, returns 0.
- `run_monitor(self, telegram_bot=None, refresh_seconds=3.0)` logs `Monitor coming in Task 4` and sets `_stop = True`.
- Any other invocation requires `symbol`. The live bot path is unchanged except `bot.run(..., close_now=False)`.

## Tests
- Parser: `test_parser_close_all`, `test_parser_monitor`, `test_parser_close_now_alias_flag_exists`. Existing `test_parser_defaults_side_buy`, `test_parser_sell_now`, `test_parser_close_now`, `test_parser_rejects_buy_now_and_close_now` still pass.
- `main`: close `all` skips the bot and shuts down; failed tickets and ticket `error` return 1; `XAUUSD --close` closes that symbol after symbol preflight; `XAUUSD --close-now` closes `all`; `--monitor` calls `run_monitor`; `--buy-now --side sell` still starts the bot with `open_now=True`, `close_now=False`; missing symbol returns 1 before MT5; close with no login returns 2.
- `test_run_monitor_stub_logs_and_returns` checks the log line and `_stop`.

## Concerns
- `--monitor` exits immediately after the stub log. Task 4 must replace `run_monitor`.
- Close/monitor without a symbol checks login only. It does not check AutoTrading. A close can reach `close_position` and return 1 from failed tickets instead of preflight exit 2.
- Close/monitor with a symbol still uses full `ensure_trading_ready` (AutoTrading and symbol tradable).
- Telegram token and chat id are still required before close or monitor, even though close does not send a message.
- `run.bat` still has no `close` / `monitor` verbs (Task 5).
