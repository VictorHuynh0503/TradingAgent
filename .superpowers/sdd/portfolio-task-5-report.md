# Task 5 report: `run.bat` modes

## Status

Done. Only `run.bat` was modified. No commit.

## Behavior

- `monitor` (any case) sets MODE=monitor and later runs `python main.py --monitor`.
- `close [target]` sets MODE=close. Empty target becomes `all`. Runs `python main.py --close <target>`.
- `SYMBOL close` sets CLOSE_TARGET to that symbol.
- Otherwise args 1–4 stay SYMBOL/RISK/TIMEFRAME/LOTS. Arg 5 `close` closes that symbol; `buy`/`sell` open as before. Missing mode defaults to buy.
- MODE must be buy, sell, close, or monitor. Invalid mode exits 1 before venv.
- Buy/sell still print the Using block and the Opening BUY/SELL lines. Close/monitor do not.
- Close no longer uses `--close-now`.

## Verification

Dry-parsed the argument block (same text as `run.bat`, pause removed) via `cmd`:

| Args | Result |
|---|---|
| `close` | mode=close target=all |
| `close all` | mode=close target=all |
| `close 123456789` | mode=close target=123456789 |
| `XAUUSD close` | mode=close target=XAUUSD |
| `monitor` / `MONITOR` | mode=monitor |
| `XAUUSD 100 M5 0.01 sell` | mode=sell symbol=XAUUSD |
| `XAUUSD 100 M5 0.01 close` | mode=close target=XAUUSD |
| (none) | mode=buy symbol=XAUUSD risk=100 tf=M5 lots=0.01 |
| `XAUUSD 100 M5 0.01 bogus` | exit 2 (script uses exit 1) invalid mode |

`Select-String` on `run.bat` python lines: `--monitor`, `--close !CLOSE_TARGET!`, sell `--side sell`, buy `--side buy`. No `--close-now`.

Full `run.bat close` was not executed, so pip/venv/MT5 were not exercised.

## Concerns

- Close and monitor still upgrade pip and `pip install -e ".[dev]"` before Python starts. That is slow and can fail offline.
- Invalid mode still hits `pause`, so a non-interactive caller blocks.
- `python main.py --close` with nargs=? is already in `src/tradingbot/cli/live.py`. This task did not re-test that CLI against MT5.
