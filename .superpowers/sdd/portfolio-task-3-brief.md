### Task 3: CLI `--close` / `--monitor` wiring

**Files:**
- Modify: `src/tradingbot/cli/live.py`
- Modify: `tests/unit/test_live_cli.py`

**Requirements:**

1. `symbol` → `nargs="?"`, `default=None`
2. Mutually exclusive mode group includes:
   - `--buy-now`
   - `--close` with `nargs="?"`, `const=""`, `default=None`
   - `--close-now` (alias → treat as close target `all`)
   - `--monitor`
3. Parser tests to add:

```python
def test_parser_close_all():
    args = build_parser().parse_args(["--close", "all"])
    assert args.close == "all"
    assert args.buy_now is False


def test_parser_monitor():
    args = build_parser().parse_args(["--monitor"])
    assert args.monitor is True


def test_parser_close_now_alias_flag_exists():
    args = build_parser().parse_args(["--close-now"])
    assert args.close_now is True
```

Keep existing side/buy_now tests working (they pass symbol as first arg).

4. `main()` behavior:
   - Resolve close target:
     - if `close_now` and no `--close` value path: target `"all"`
     - elif `args.close is not None`: target = `args.close if args.close != "" else (args.symbol or "all")`
   - If closing: connect MT5; if symbol set use `ensure_trading_ready(symbol)`, else `initialize()` + require account logged in; `PortfolioManager(core).close_target(...)`; print summary; `shutdown`; return `1` if `error` or `failed` else `0`. Do **not** construct `LiveTradingBot`.
   - If `args.monitor`: same connect rules; call `pm.run_monitor(telegram_bot=telegram_bot)` — **stub** `run_monitor` on PortfolioManager if missing: `def run_monitor(self, telegram_bot=None, refresh_seconds=3.0): raise NotImplementedError("Task 4")` OR implement a minimal placeholder that just prints "Monitor coming in Task 4" and returns — prefer stub that logs and returns so CLI path is testable without Task 4 full loop. Actually: add empty `run_monitor` that sets `_stop` and returns immediately after one message — Task 4 will replace body.
   - Else: require `args.symbol`; existing LiveTradingBot path with `close_now=False` (portfolio close replaced old bot close_now).

5. Do not break buy/sell open-now.

Do NOT rewrite run.bat (Task 5).
Do NOT commit.
TDD for parser tests first.

## Global Constraints

- `--close`/`--monitor` mutually exclusive with `--buy-now`
- `--close-now` aliases to `--close all`
