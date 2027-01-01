# BUY / SELL Now + Close Design

**Date:** 2026-12-31  
**Status:** Approved  
**Approach:** Side flag + shared open/close (1)

## Goal

Let the operator open a market **BUY** or **SELL** for a given symbol/timeframe/risk/lots via `run.bat`, monitor multi-stage SL/TP as today, and flatten **bot-tracked** positions immediately via CLI or Telegram.

## Non-goals

- Closing positions not in this process’s `active_trades` map (manual MT5 trades, or leftovers after a bot restart)
- Changing ATR signal generation
- New `run_buy.bat` / `run_sell.bat` / interactive menus
- Account-wide flatten across symbols

## CLI / `run.bat`

```text
run.bat [SYMBOL] [RISK] [TIMEFRAME] [LOTS] [buy|sell|close]
```

| 5th arg | Behavior |
|---------|----------|
| `buy` (default if omitted) | Open market BUY, then monitor |
| `sell` | Open market SELL, then monitor |
| `close` | Close this process’s `active_trades` for SYMBOL, then exit (empty after a fresh start; use Telegram `/close` while the bot is running) |

Examples:

- `run.bat XAUUSD 100 M5 0.01 buy`
- `run.bat XAUUSD 100 M5 0.01 sell`
- `run.bat XAUUSD 100 M5 0.01 close`

### Python flags (`main.py` → `tradingbot.cli.live`)

- `--side buy|sell` — direction when opening immediately (default `buy`)
- `--buy-now` — keep as “open immediately” flag; used with `--side`
- `--close-now` — connect, close tracked trades for symbol, exit
- `--side` / open-now and `--close-now` are mutually exclusive
- For `close`, risk/lots are ignored but accepted so `run.bat` positional layout stays stable
- Invalid 5th `run.bat` arg → print usage, non-zero exit

## Runtime behavior

### Open (buy/sell now)

- Replace BUY-only helpers with direction-aware ones:
  - `build_market_signal(direction)` — BUY prices off ask; SELL off bid
  - `open_and_track(direction)` — places market order through existing `execute_trade`
- Reuse `build_trade_levels` and existing BUY/SELL branches in `monitor_trades`
- `run(side=..., open_now=..., close_now=...)`:
  - `close_now` → `close_active_trades()`, cleanup, return
  - `open_now` → one market order for `side`, then monitor loop
  - else → existing ATR signal loop (BUY and SELL unchanged)

### Close (bot-tracked only)

- `close_active_trades()`:
  - Iterate `active_trades` for this bot/symbol
  - Full close via existing `mt5_core.close_position`
  - Clear closed tickets from the map
  - Log + Telegram summary of results
  - Empty map → “nothing to close”; CLI exits 0
- Per-ticket close failure: log retcode, continue others, report partial success
- Standalone `--close-now` only sees trades in this process’s `active_trades` (empty after restart by design)

### Telegram

- `/close` → same `close_active_trades()` while the bot is running
- `/stopalgo` remains stop-loop-only (does not flatten)
- Startup message lists `/close`

## Files

| File | Change |
|------|--------|
| `src/tradingbot/runtime/live_bot.py` | Direction-aware open, `close_active_trades`, `/close`, `run` API |
| `src/tradingbot/cli/live.py` | `--side`, `--close-now`, mutual exclusion, wire into bot |
| `run.bat` | 5th arg `buy\|sell\|close` |
| Optional unit tests | CLI parsing / empty-close behavior (no MT5) |

## Error handling

- Open failure: fail with clear log/Telegram; non-zero exit (unchanged)
- Close ticket failure: continue remaining tickets; report partial success
- Conflicting flags: argparse rejects
- Invalid launcher mode: usage + non-zero exit

## Manual test plan

1. `run.bat XAUUSD 100 M5 0.01 buy` → BUY visible in MT5 Toolbox → Trade
2. While running, Telegram `/close` → tracked position closed
3. `run.bat XAUUSD 100 M5 0.01 sell` → SELL appears; SL above entry; TPs below
4. Prefer `/close` for flatten during a live run; CLI `close` only after open in a flow that still holds `active_trades` (same process)

## Acceptance

1. `run.bat … buy` and `… sell` each open the correct MT5 market side and enter monitor
2. Default omitted 5th arg still opens BUY
3. Telegram `/close` flattens all `active_trades` for the bot symbol
4. `python main.py SYMBOL --close-now` exits cleanly when nothing tracked
5. Existing ATR wait mode and BUY path still work
