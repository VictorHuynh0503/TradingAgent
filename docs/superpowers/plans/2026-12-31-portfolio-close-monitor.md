# Portfolio Close + Monitor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** MT5-backed `--close` (ticket / all / symbol) for any open position, plus `--monitor` over the whole book with console + Telegram SL/TP/point-trail controls.

**Architecture:** New `PortfolioManager` in `runtime/portfolio.py` owns resolve/close, trail math, shared command parser, and the monitor loop. CLI/`run.bat` dispatch into it; ATR buy/sell-now path stays on `LiveTradingBot`.

**Tech Stack:** Python 3.10–3.12, MetaTrader5 via `MT5Core`, argparse, pytest, existing TelegramBot.

**Spec:** `docs/superpowers/specs/2026-12-31-portfolio-close-monitor-design.md`

## Global Constraints

- Close **any** open MT5 position (not magic-filtered, not `active_trades`-only).
- `--close` / `--monitor` mutually exclusive with `--buy-now`.
- `--close-now` aliases to `--close all`.
- Monitor shows **all** account positions.
- Trailing: **points** × `symbol_info.point`; BUY only raises SL; SELL only lowers SL.
- Console + Telegram share one command parser.
- Prefer unit tests without live MT5.
- Do not change ATR signal generation.

---

## File map

| File | Responsibility |
|------|----------------|
| `src/tradingbot/runtime/portfolio.py` | Target resolve, close, trail, command parse, monitor loop |
| `src/tradingbot/cli/live.py` | `--close`, `--monitor`, optional symbol, dispatch |
| `run.bat` | `close …` / `monitor` / buy / sell |
| `tests/unit/test_portfolio.py` | Resolver, trail, parser, close with mocks |

---

### Task 1: Pure helpers (resolve, trail, parse)

**Files:**
- Create: `src/tradingbot/runtime/portfolio.py` (helpers first)
- Create: `tests/unit/test_portfolio.py`

**Interfaces:**
- Produces:
  - `parse_close_target(raw: str, default_symbol: str | None = None) -> tuple[str, str | int | None]`  
    returns `("all", None)` | `("ticket", int)` | `("symbol", str)`
  - `select_positions(positions: list, kind: str, value) -> list` — filter mocked position objects (`.ticket`, `.symbol`)
  - `trail_candidate_sl(*, side: int, bid: float, ask: float, point: float, points: int, current_sl: float) -> float | None`  
    side 0=BUY 1=SELL; return new SL or None if no improvement
  - `parse_portfolio_command(line: str) -> dict` — e.g. `{"cmd":"sl","ticket":1,"price":2.0}` or `{"cmd":"error","message":"..."}`

- [ ] **Step 1: Write failing tests** in `tests/unit/test_portfolio.py`:

```python
import pytest
from types import SimpleNamespace

from tradingbot.runtime.portfolio import (
    parse_close_target,
    select_positions,
    trail_candidate_sl,
    parse_portfolio_command,
)


def test_parse_close_target_all():
    assert parse_close_target("all") == ("all", None)


def test_parse_close_target_ticket():
    assert parse_close_target("123456") == ("ticket", 123456)


def test_parse_close_target_symbol_forms():
    assert parse_close_target("XAUUSD") == ("symbol", "XAUUSD")
    assert parse_close_target("symbol:EURUSD") == ("symbol", "EURUSD")


def test_select_positions():
    positions = [
        SimpleNamespace(ticket=1, symbol="XAUUSD"),
        SimpleNamespace(ticket=2, symbol="EURUSD"),
    ]
    assert [p.ticket for p in select_positions(positions, "all", None)] == [1, 2]
    assert [p.ticket for p in select_positions(positions, "ticket", 2)] == [2]
    assert [p.ticket for p in select_positions(positions, "symbol", "XAUUSD")] == [1]


def test_trail_buy_only_raises():
    # BUY side=0, point=0.01, 100 points = 1.0
    assert trail_candidate_sl(side=0, bid=110.0, ask=110.1, point=0.01, points=100, current_sl=108.0) == 109.0
    assert trail_candidate_sl(side=0, bid=110.0, ask=110.1, point=0.01, points=100, current_sl=109.5) is None


def test_trail_sell_only_lowers():
    assert trail_candidate_sl(side=1, bid=109.9, ask=110.0, point=0.01, points=100, current_sl=112.0) == 111.0
    assert trail_candidate_sl(side=1, bid=109.9, ask=110.0, point=0.01, points=100, current_sl=110.5) is None


def test_parse_commands():
    assert parse_portfolio_command("sl 10 1.234") == {"cmd": "sl", "ticket": 10, "price": 1.234}
    assert parse_portfolio_command("/tp 10 1.5") == {"cmd": "tp", "ticket": 10, "price": 1.5}
    assert parse_portfolio_command("trail 10 50") == {"cmd": "trail", "ticket": 10, "points": 50}
    assert parse_portfolio_command("trail 10 off") == {"cmd": "trail", "ticket": 10, "points": 0}
    assert parse_portfolio_command("close all") == {"cmd": "close", "target": "all"}
    assert parse_portfolio_command("list")["cmd"] == "list"
    assert parse_portfolio_command("quit")["cmd"] == "quit"
    assert parse_portfolio_command("nope")["cmd"] == "error"
```

- [ ] **Step 2:** `venv\Scripts\python.exe -m pytest tests/unit/test_portfolio.py -v` → FAIL (import)

- [ ] **Step 3: Implement helpers** in `portfolio.py` (no MT5 calls yet). For `current_sl <= 0` treat as unset (always allow first trail set). Normalize command text: strip, lower, allow leading `/`.

- [ ] **Step 4:** pytest → PASS

- [ ] **Step 5: Commit** — only if user asked

---

### Task 2: `PortfolioManager.close_target`

**Files:**
- Modify: `src/tradingbot/runtime/portfolio.py`
- Modify: `tests/unit/test_portfolio.py`

**Interfaces:**
- Consumes: helpers from Task 1; `mt5_core.get_positions`, `close_position`, `get_tick`, `get_symbol_info`, `modify_position`
- Produces: `PortfolioManager.close_target(raw_target: str) -> dict` with `closed: list[int]`, `failed: list[int]`, `error: str | None`

- [ ] **Step 1: Failing test** with MagicMock mt5:

```python
from unittest.mock import MagicMock
from tradingbot.runtime.portfolio import PortfolioManager


def test_close_target_ticket_and_missing():
    core = MagicMock()
    core.get_positions.return_value = [
        SimpleNamespace(ticket=10, symbol="XAUUSD", volume=0.01, type=0),
    ]
    core.close_position.return_value = True
    pm = PortfolioManager(core)
    ok = pm.close_target("10")
    assert ok["closed"] == [10]
    assert ok["failed"] == []
    missing = pm.close_target("999")
    assert missing["error"]
    assert missing["closed"] == []
```

- [ ] **Step 2:** Run test → FAIL (`PortfolioManager` missing)

- [ ] **Step 3: Implement**

```python
class PortfolioManager:
    def __init__(self, mt5_core):
        self.mt5 = mt5_core
        self.trails: dict[int, int] = {}  # ticket -> points
        self._stop = False

    def close_target(self, raw_target: str) -> dict:
        kind, value = parse_close_target(raw_target)
        positions = list(self.mt5.get_positions() or [])
        selected = select_positions(positions, kind, value)
        if kind == "ticket" and not selected:
            return {"closed": [], "failed": [], "error": f"Ticket {value} not found"}
        closed, failed = [], []
        for pos in selected:
            ok = self.mt5.close_position(pos.ticket, pos.symbol, float(pos.volume))
            (closed if ok else failed).append(pos.ticket)
            self.trails.pop(pos.ticket, None)
        return {"closed": closed, "failed": failed, "error": None}
```

- [ ] **Step 4:** pytest → PASS

- [ ] **Step 5: Commit** — only if user asked

---

### Task 3: CLI `--close` / `--monitor` wiring

**Files:**
- Modify: `src/tradingbot/cli/live.py`
- Modify: `tests/unit/test_live_cli.py`

**Interfaces:**
- `symbol` becomes `nargs="?"`, default `None`
- Add `--close` (string nargs="?") — if flag present with no value, use symbol positional or `all`
- Add `--monitor` action store_true
- Group: `--buy-now` | `--close` | `--close-now` | `--monitor`
- `--close-now` → treat as close target `all`
- `main`: if close/monitor, skip `LiveTradingBot`; use `PortfolioManager` after MT5 connect (for close/monitor without symbol, preflight with first Market Watch symbol or `ensure_trading_ready` on any open position’s symbol / use a neutral connect: call `core.initialize()` + account check)

**Preflight for portfolio modes:** If `args.symbol` is None, call `core.initialize()` and require login; do not require a specific symbol. If symbol provided, keep `ensure_trading_ready(symbol)`.

- [ ] **Step 1: Parser tests**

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

- [ ] **Step 2:** FAIL then implement parser + `main` branches:

```python
        if args.close_now and not args.close:
            close_target = "all"
        elif args.close is not None:
            # argparse: use const — see Step 3 note
            close_target = args.close if args.close != "" else (args.symbol or "all")
        else:
            close_target = None

        if close_target is not None:
            pm = PortfolioManager(core)
            result = pm.close_target(close_target if close_target != "" else (args.symbol or "all"))
            # print summary; return 1 if error or failed else 0
            core.shutdown()
            return ...

        if args.monitor:
            pm = PortfolioManager(core)
            pm.run_monitor(telegram_bot=telegram_bot)
            core.shutdown()
            return 0

        # else existing LiveTradingBot path — require symbol
        if not args.symbol:
            logger.error("symbol required unless --close/--monitor")
            return 1
        ...
        bot.run(side=args.side, open_now=args.buy_now, close_now=False)
```

**Argparse note for `--close`:**

```python
    mode.add_argument(
        "--close",
        nargs="?",
        const="",
        default=None,
        help="Close MT5 positions: all | ticket | SYMBOL (omit value to use positional symbol or all)",
    )
    mode.add_argument("--close-now", action="store_true", help="Alias for --close all")
    mode.add_argument("--monitor", action="store_true", help="Watch portfolio; SL/TP/trail interactively")
```

Make `symbol` optional: `parser.add_argument("symbol", nargs="?", default=None, ...)`

- [ ] **Step 3:** Run `tests/unit/test_live_cli.py tests/unit/test_portfolio.py -v` → PASS

- [ ] **Step 4: Commit** — only if user asked

---

### Task 4: Monitor loop + trail apply + Telegram/console

**Files:**
- Modify: `src/tradingbot/runtime/portfolio.py`
- Modify: `tests/unit/test_portfolio.py` (apply_trails unit test)

**Interfaces:**
- `PortfolioManager.apply_trails() -> list[tuple[int,float]]` — updates SL where improved
- `PortfolioManager.execute_command(cmd: dict) -> str` — human reply
- `PortfolioManager.run_monitor(telegram_bot=None, refresh_seconds: float = 3.0)` — loop until quit
- Register Telegram: `/positions`, `/sl`, `/tp`, `/trail`, `/close`, `/stopalgo` (sets `_stop`)
- Console: background thread reading stdin lines into a queue; main loop drains queue + apply_trails + print table

- [ ] **Step 1: Test apply_trails**

```python
def test_apply_trails_updates_sl():
    core = MagicMock()
    pos = SimpleNamespace(ticket=7, symbol="XAUUSD", type=0, volume=0.01, sl=100.0, tp=0.0)
    core.get_positions.return_value = [pos]
    core.get_tick.return_value = MagicMock(bid=110.0, ask=110.1)
    core.get_symbol_info.return_value = MagicMock(point=0.01, digits=2)
    core.modify_position.return_value = True
    pm = PortfolioManager(core)
    pm.trails[7] = 100  # 1.0 price
    updated = pm.apply_trails()
    assert updated and updated[0][0] == 7
    core.modify_position.assert_called()
```

- [ ] **Step 2:** Implement `apply_trails`, `execute_command`, `run_monitor` per spec commands. Format positions table with digits from symbol_info.

- [ ] **Step 3:** pytest portfolio + live_cli → PASS

- [ ] **Step 4: Commit** — only if user asked

---

### Task 5: `run.bat` modes

**Files:**
- Modify: `run.bat`

**Parsing rules (evaluate in order after cd):**

1. If `%~1` == `monitor` → MODE=monitor (no symbol required)
2. If `%~1` == `close` → MODE=close, CLOSE_TARGET=%~2 (default `all`)
3. If `%~2` == `close` → MODE=close, CLOSE_TARGET=%~1 (symbol)
4. Else existing SYMBOL/RISK/TF/LOTS/[buy|sell|close] where 5th `close` → MODE=close, CLOSE_TARGET=%SYMBOL%

Then after venv:

```bat
if /I "%MODE%"=="monitor" (
  python main.py --monitor
) else if /I "%MODE%"=="close" (
  python main.py --close %CLOSE_TARGET%
) else if /I "%MODE%"=="sell" (
  ...
) else (
  ... buy ...
)
```

Update usage banner accordingly. Validate MODE includes `monitor`. For `close`/`monitor`, skip requiring LOTS semantics (still allow unused defaults).

- [ ] **Step 1:** Edit `run.bat`
- [ ] **Step 2:** `cmd /c "run.bat close bogusmode"` — if invalid, fail fast; `run.bat nope` still invalid for buy/sell path
- [ ] **Step 3: Commit** — only if user asked

---

### Task 6: Verification

- [ ] **Step 1:**  
`venv\Scripts\python.exe -m pytest tests/unit/test_portfolio.py tests/unit/test_live_cli.py tests/unit/test_close_active_trades.py tests/unit/test_market_signal.py -v`  
Expected: PASS (keep prior buy/sell unit tests green)

- [ ] **Step 2: Manual MT5**
  1. Open BUY; other terminal `run.bat close <ticket>` → closed  
  2. `run.bat close all`  
  3. `run.bat XAUUSD close`  
  4. `run.bat monitor` → `trail <ticket> 100`, `sl`, `tp` via console + Telegram  

---

## Spec coverage

| Requirement | Task |
|-------------|------|
| Close all / ticket / symbol via MT5 | 1–3, 5 |
| `--close-now` → all | 3 |
| `--monitor` all positions | 4–5 |
| Console + Telegram commands | 4 |
| Point trail profit-only | 1, 4 |
| buy/sell unchanged | 3 (path preserved) |
| Unit tests no MT5 | 1–4 |
