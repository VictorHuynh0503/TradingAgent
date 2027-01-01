# Portfolio Close + Monitor Design

**Date:** 2026-12-31  
**Status:** Approved  
**Approach:** Portfolio ops mode (1)

## Goal

Replace the broken process-local `close` (empty `active_trades` on a fresh process) with MT5-backed close of **any** open position (ticket / all / symbol), and add a `--monitor` mode that watches the **entire** live portfolio with console + Telegram controls for SL, TP, and classic point-based trailing stops.

## Non-goals

- Changing ATR signal generation or multi-stage TP logic inside open-now trading
- Filtering closes by bot magic number (all MT5 positions are in scope)
- Separate `run_portfolio.bat` entrypoint
- Continuous trailing as a one-shot breakeven helper only

## CLI / `run.bat`

### Close

```text
python main.py --close all
python main.py --close 123456789
python main.py XAUUSD --close              # close all on that symbol
python main.py --close symbol:XAUUSD       # explicit symbol form
```

`run.bat`:

```text
run.bat close all
run.bat close 123456789
run.bat XAUUSD close
run.bat monitor
```

### Flags

- `--close <target>` — target is `all` | `<ticket:int>` | `<SYMBOL>` | `symbol:NAME`
- `--monitor` — portfolio monitor (all positions); no auto-open
- Mutually exclusive with `--buy-now`
- Legacy `--close-now` aliases to `--close all` for compatibility

## Portfolio manager

**Module:** `src/tradingbot/runtime/portfolio.py` — `PortfolioManager(mt5_core)`

### Close resolver

| Target | Positions closed |
|--------|------------------|
| `all` | Every open MT5 position |
| integer ticket | That ticket only (error if missing) |
| symbol / `symbol:NAME` | All positions on that symbol |

Full volume close via existing `MT5Core.close_position`. Report closed/failed. CLI exits non-zero if any fail or ticket missing.

### Monitor

- Poll all positions every ~2–5s; print ticket, symbol, side, lots, price, SL, TP, profit
- Shared command parser for console + Telegram:
  - `list` / `/positions`
  - `sl <ticket> <price>` / `/sl …`
  - `tp <ticket> <price>` / `/tp …`
  - `trail <ticket> <points>` / `/trail …` (`0` / `off` clears)
  - `close <all\|ticket\|SYMBOL>` / `/close …`
  - `quit` / `/stopalgo` — exit monitor without auto-flatten
- Trailing (points): `distance = N * symbol_info.point`
  - BUY: candidate SL = bid − distance; apply only if candidate > current SL (or SL unset)
  - SELL: candidate SL = ask + distance; apply only if candidate < current SL (or SL unset)
  - Persist via `modify_position`; keep in-memory trail map per ticket; drop when position gone

### Relation to live bot

- ATR buy/sell-now path unchanged
- Monitor does not start ATR signal trading
- Bot-tracked multi-TP staging remains only in open-now mode

## Files

| File | Change |
|------|--------|
| `src/tradingbot/runtime/portfolio.py` | New: resolve/close, trail, parser, monitor loop |
| `src/tradingbot/cli/live.py` | `--close`, `--monitor`, alias `--close-now` |
| `run.bat` | `close …`, `monitor` → portfolio ops |
| Telegram wiring | Register monitor commands when in monitor mode |
| Unit tests | Resolver, trail math, command parser (no MT5) |

## Error handling

- Unknown ticket / empty match → clear message; CLI close exits 1
- Partial multi-close → per-ticket log; exit 1 if any failed
- Bad command → help line; stay in monitor
- `modify_position` reject → log retcode; keep prior levels

## Acceptance

1. After opening a position, `run.bat close <ticket>` (new process) closes it in MT5
2. `run.bat close all` clears the book
3. `run.bat XAUUSD close` closes only that symbol’s positions
4. `run.bat monitor` lists all positions; console + Telegram can set SL/TP/trail
5. Trail only moves SL in the profit direction by N points
6. Existing `buy` / `sell` open-now modes still work
