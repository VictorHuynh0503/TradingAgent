# BUY / SELL Now + Close Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Support immediate market BUY or SELL via `run.bat` / CLI, plus flatten bot-tracked positions via `--close-now` and Telegram `/close`.

**Architecture:** Extend the existing live path: direction-aware market-open helpers, shared `close_active_trades()`, CLI flags (`--side`, `--buy-now`, `--close-now`), and a 5th `run.bat` mode arg. No MT5 recovery of orphaned tickets (tracked-only).

**Tech Stack:** Python 3.10–3.12, argparse, MetaTrader5, pytest, existing `LiveTradingBot` / `MT5Core`.

**Spec:** `docs/superpowers/specs/2026-12-31-buy-sell-close-design.md`

## Global Constraints

- Close only entries in this process’s `active_trades` (never all MT5 positions).
- `--buy-now` + `--side buy|sell` for open-now; `--close-now` mutually exclusive with open-now.
- Default omitted `run.bat` 5th arg = `buy` (preserve current behavior).
- `/stopalgo` must not close positions; `/close` does.
- Do not change ATR signal generation logic.
- Prefer unit tests that need no live MT5.

---

## File map

| File | Responsibility |
|------|----------------|
| `src/tradingbot/cli/live.py` | Parse `--side`, `--buy-now`, `--close-now`; map side→direction; call `bot.run(...)` |
| `src/tradingbot/runtime/live_bot.py` | `build_market_signal`, `open_and_track`, `close_active_trades`, `/close`, updated `run` |
| `run.bat` | 5th arg `buy\|sell\|close` → CLI flags |
| `tests/unit/test_live_cli.py` | Parser / flag mutual exclusion (no MT5) |
| `tests/unit/test_close_active_trades.py` | Close helper with mocked `mt5_core` (no MT5) |

---

### Task 1: CLI flags (parser)

**Files:**
- Modify: `src/tradingbot/cli/live.py`
- Create: `tests/unit/test_live_cli.py`

**Interfaces:**
- Produces: `build_parser()` accepts `--side {buy,sell}` (default `buy`), `--buy-now`, `--close-now`; rejects `--buy-now` with `--close-now`
- Produces: `side_to_direction(side: str) -> int` where `buy→0`, `sell→1`

- [ ] **Step 1: Write the failing tests**

Create `tests/unit/test_live_cli.py`:

```python
import pytest

from tradingbot.cli.live import build_parser, side_to_direction


def test_side_to_direction():
    assert side_to_direction("buy") == 0
    assert side_to_direction("sell") == 1


def test_parser_defaults_side_buy():
    args = build_parser().parse_args(["XAUUSD"])
    assert args.side == "buy"
    assert args.buy_now is False
    assert args.close_now is False


def test_parser_sell_now():
    args = build_parser().parse_args(["XAUUSD", "--buy-now", "--side", "sell"])
    assert args.buy_now is True
    assert args.side == "sell"
    assert args.close_now is False


def test_parser_close_now():
    args = build_parser().parse_args(["XAUUSD", "--close-now"])
    assert args.close_now is True
    assert args.buy_now is False


def test_parser_rejects_buy_now_and_close_now():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["XAUUSD", "--buy-now", "--close-now"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv\Scripts\python.exe -m pytest tests/unit/test_live_cli.py -v`

Expected: FAIL (`side_to_direction` missing and/or unknown `--side` / `--close-now`)

- [ ] **Step 3: Implement parser + helper**

In `src/tradingbot/cli/live.py`, add:

```python
def side_to_direction(side: str) -> int:
    """Map CLI side string to strategy direction (0 BUY, 1 SELL)."""
    normalized = (side or "buy").strip().lower()
    if normalized == "buy":
        return 0
    if normalized == "sell":
        return 1
    raise ValueError(f"Invalid side: {side!r} (expected buy|sell)")
```

Update `build_parser()` — replace the lone `--buy-now` block with:

```python
    parser.add_argument(
        "--side",
        choices=("buy", "sell"),
        default="buy",
        help="Direction when opening immediately with --buy-now",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--buy-now",
        action="store_true",
        help="Open a market order immediately (--side), then monitor SL/TP in MT5",
    )
    mode.add_argument(
        "--close-now",
        action="store_true",
        help="Close bot-tracked active trades for symbol and exit",
    )
```

Keep `main()` wiring for Task 3 (still call `bot.run(buy_now=args.buy_now)` until Task 3 updates it). Parser tests must pass without changing `main`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv\Scripts\python.exe -m pytest tests/unit/test_live_cli.py -v`

Expected: PASS

- [ ] **Step 5: Commit** (only if the user asked to commit)

```bash
git add tests/unit/test_live_cli.py src/tradingbot/cli/live.py
git commit -m "feat: add --side and --close-now CLI flags"
```

---

### Task 2: `close_active_trades` + Telegram `/close`

**Files:**
- Modify: `src/tradingbot/runtime/live_bot.py`
- Create: `tests/unit/test_close_active_trades.py`

**Interfaces:**
- Consumes: `self.active_trades: Dict[int, Dict]`, `self.mt5_core.close_position(ticket, symbol, volume) -> bool`, `self.symbol`, optional `self.telegram_bot`
- Produces: `close_active_trades(self) -> dict` with keys `closed: list[int]`, `failed: list[int]`, `skipped_empty: bool`
- Produces: Telegram handler `/close` calling `close_active_trades`

- [ ] **Step 1: Write the failing tests**

Create `tests/unit/test_close_active_trades.py`:

```python
from types import SimpleNamespace
from unittest.mock import MagicMock

from tradingbot.runtime.live_bot import LiveTradingBot


def _bot_stub():
    """Minimal LiveTradingBot-shaped object without MT5 __init__."""
    bot = LiveTradingBot.__new__(LiveTradingBot)
    bot.symbol = "XAUUSD"
    bot.active_trades = {}
    bot.mt5_core = MagicMock()
    bot.telegram_bot = MagicMock()
    bot.running = True
    return bot


def test_close_active_trades_empty():
    bot = _bot_stub()
    result = bot.close_active_trades()
    assert result["skipped_empty"] is True
    assert result["closed"] == []
    assert result["failed"] == []
    bot.mt5_core.close_position.assert_not_called()
    bot.telegram_bot.send_message.assert_called()  # notifies nothing to close


def test_close_active_trades_success_and_failure():
    bot = _bot_stub()
    bot.active_trades = {
        101: {"direction": 0, "remaining_lot_size": 0.02},
        102: {"direction": 1, "remaining_lot_size": 0.01},
    }

    def close_side_effect(ticket, symbol, volume):
        return ticket == 101

    bot.mt5_core.close_position.side_effect = close_side_effect
    result = bot.close_active_trades()
    assert result["closed"] == [101]
    assert result["failed"] == [102]
    assert result["skipped_empty"] is False
    assert 101 not in bot.active_trades
    assert 102 in bot.active_trades  # failed stays tracked
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv\Scripts\python.exe -m pytest tests/unit/test_close_active_trades.py -v`

Expected: FAIL (`close_active_trades` missing)

- [ ] **Step 3: Implement `close_active_trades` and `/close`**

In `live_bot.py`, register handler in `_setup_telegram_commands`:

```python
        self.telegram_bot.add_command_handler('/close', self._handle_close)
```

Add methods:

```python
    def close_active_trades(self) -> Dict[str, Any]:
        """Flatten all bot-tracked positions for this symbol. Does not touch untracked MT5 positions."""
        if not self.active_trades:
            msg = f"ℹ️ No bot-tracked trades to close on {self.symbol}"
            logger.info(msg)
            if self.telegram_bot:
                self.telegram_bot.send_message(msg)
            return {"closed": [], "failed": [], "skipped_empty": True}

        closed: list[int] = []
        failed: list[int] = []
        for ticket, trade_info in list(self.active_trades.items()):
            volume = float(trade_info.get("remaining_lot_size") or 0.0)
            ok = self.mt5_core.close_position(ticket, self.symbol, volume)
            if ok:
                closed.append(ticket)
                self.active_trades.pop(ticket, None)
            else:
                failed.append(ticket)
                logger.error("Failed to close tracked ticket %s on %s", ticket, self.symbol)

        summary = (
            f"🛑 Close done on {self.symbol}\n"
            f"Closed: {closed or 'none'}\n"
            f"Failed: {failed or 'none'}"
        )
        logger.info(summary.replace("\n", " | "))
        if self.telegram_bot:
            self.telegram_bot.send_message(summary)
        return {"closed": closed, "failed": failed, "skipped_empty": False}

    def _handle_close(self, message):
        """Handle /close — flatten bot-tracked trades immediately."""
        self.close_active_trades()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv\Scripts\python.exe -m pytest tests/unit/test_close_active_trades.py -v`

Expected: PASS

- [ ] **Step 5: Commit** (only if the user asked to commit)

```bash
git add src/tradingbot/runtime/live_bot.py tests/unit/test_close_active_trades.py
git commit -m "feat: add close_active_trades and Telegram /close"
```

---

### Task 3: Direction-aware open + `run()` API + CLI wiring

**Files:**
- Modify: `src/tradingbot/runtime/live_bot.py` (`build_market_buy_signal`, `open_buy_and_track`, `run`)
- Modify: `src/tradingbot/cli/live.py` (`main`)

**Interfaces:**
- Consumes: `side_to_direction` from CLI; `close_active_trades` from Task 2
- Produces:
  - `build_market_signal(self, direction: int) -> Dict[str, Any]`
  - `open_and_track(self, direction: int) -> bool`
  - `run(self, *, side: str = "buy", open_now: bool = False, close_now: bool = False) -> None`
  - Keep thin wrappers `build_market_buy_signal` / `open_buy_and_track` calling direction `0` for compatibility

- [ ] **Step 1: Write a focused unit test for signal direction/price field**

Append to `tests/unit/test_close_active_trades.py` or create `tests/unit/test_market_signal.py`:

```python
from unittest.mock import MagicMock
import pandas as pd

from tradingbot.runtime.live_bot import LiveTradingBot


def test_build_market_signal_sell_uses_bid():
    bot = LiveTradingBot.__new__(LiveTradingBot)
    bot.symbol = "XAUUSD"
    bot.timeframe = "M5"
    bot.mt5_core = MagicMock()
    bot.mt5_core.resolve_timeframe.return_value = 5
    bot.mt5_core.get_price_data.return_value = pd.DataFrame(
        {"time": [1], "open": [100.0], "high": [101.0], "low": [99.0], "close": [100.5]}
    )
    bot.mt5_core.calculate_atr.return_value = 1.0
    bot.mt5_core.get_tick.return_value = MagicMock(ask=110.2, bid=110.0)

    sig = bot.build_market_signal(1)
    assert sig["direction"] == 1
    assert sig["entry_price"] == 110.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv\Scripts\python.exe -m pytest tests/unit/test_market_signal.py -v`

Expected: FAIL (`build_market_signal` missing)

- [ ] **Step 3: Implement direction-aware open helpers**

Replace BUY-only helpers in `live_bot.py` with:

```python
    def build_market_signal(self, direction: int) -> Dict[str, Any]:
        """Build a market entry from current MT5 data (no ATR filter wait). direction: 0 BUY, 1 SELL."""
        if direction not in (0, 1):
            raise ValueError(f"Invalid direction: {direction}")

        tf = self.mt5_core.resolve_timeframe(self.timeframe)
        df = self.mt5_core.get_price_data(self.symbol, timeframe=tf, count=100)
        if df is None or len(df) < 20:
            raise RuntimeError(f"Not enough price data for {self.symbol} to open trade")

        atr = self.mt5_core.calculate_atr(df, period=14)
        if atr is None or atr <= 0:
            raise RuntimeError(f"ATR unavailable for {self.symbol}")

        tick = self.mt5_core.get_tick(self.symbol)
        if tick is None:
            raise RuntimeError(f"No tick for {self.symbol}")

        last = df.iloc[-1]
        candle_open = float(last["open"])
        candle_close = float(last["close"])
        candle_range = abs(candle_close - candle_open)
        if candle_range <= 0:
            candle_range = float(atr) * 0.25

        entry_price = float(tick.ask if direction == 0 else tick.bid)
        return {
            "symbol": self.symbol,
            "direction": direction,
            "time": last["time"],
            "entry_price": entry_price,
            "signal_candle_open": candle_open,
            "candle_range": candle_range,
            "atr": float(atr),
            "atr_ratio": candle_range / float(atr) if atr else 0.0,
            "rvol": 0.0,
            "sma_values": [],
            "sma_distance_std": 0.0,
        }

    def build_market_buy_signal(self) -> Dict[str, Any]:
        return self.build_market_signal(0)

    def open_and_track(self, direction: int) -> bool:
        side = "BUY" if direction == 0 else "SELL"
        signal = self.build_market_signal(direction)
        logger.info(
            "Opening immediate %s on %s @ %s (risk=$%.2f)",
            side,
            self.symbol,
            signal["entry_price"],
            self.risk_amount,
        )
        if self.telegram_bot:
            self.telegram_bot.send_message(
                f"🛒 Opening market {side} on {self.symbol} @ {signal['entry_price']} "
                f"(risk ${self.risk_amount})"
            )
        return self.execute_trade(signal)

    def open_buy_and_track(self) -> bool:
        return self.open_and_track(0)
```

Update `run`:

```python
    def run(self, buy_now: bool = False, *, side: str = "buy", open_now: bool = False, close_now: bool = False):
        """Main loop. open_now opens one market order for side; close_now flattens tracked trades and returns.

        buy_now: legacy alias for open_now with side buy (if side not overridden by caller).
        """
        if buy_now:
            open_now = True
        ready, reason = self.mt5_core.ensure_trading_ready(self.symbol)
        if not ready:
            raise RuntimeError(reason)
        logger.info("Starting live trading for %s | %s", self.symbol, reason)

        if close_now:
            self.close_active_trades()
            self.cleanup()
            return

        direction = 0 if (side or "buy").lower() == "buy" else 1
        side_text = "BUY" if direction == 0 else "SELL"

        if self.telegram_bot:
            self.telegram_bot.start_listening()
            mode = f"{side_text} now + monitor" if open_now else "wait for ATR signals"
            self.telegram_bot.send_message(
                f"🤖 Live Trading Bot Started!\n"
                f"Symbol: {self.symbol}\n"
                f"Risk per Trade: ${self.risk_amount}\n"
                f"Mode: {mode}\n"
                f"Strategy: ATR Multi-Stage TP\n"
                f"Watch MT5 → Toolbox → Trade\n\n"
                f"Commands: /tradestatus, /stopalgo, /close, /balance, /trades, /status"
            )

        self.running = True

        try:
            if open_now:
                if not self.open_and_track(direction):
                    raise RuntimeError(
                        f"Failed to open {side_text} on {self.symbol}. "
                        "Check MT5 AutoTrading, symbol name, and logs/trading.log"
                    )
                logger.info(
                    "%s is live in MT5. Monitoring every 5s — watch Toolbox → Trade.",
                    side_text,
                )

            while self.running:
                ready, reason = self.mt5_core.ensure_trading_ready(self.symbol)
                if not ready:
                    logger.error("Trading not ready: %s", reason)
                    if self.telegram_bot:
                        self.telegram_bot.send_message(f"⚠️ Trading paused: {reason}")
                    time.sleep(30)
                    continue

                if not open_now and not self.active_trades:
                    signal = self.check_for_signals()
                    if signal:
                        direction_text = "BUY" if signal["direction"] == 0 else "SELL"
                        msg = f"📊 Signal: {direction_text} @ {signal['entry_price']}"
                        logger.info("%s | %s", msg, signal)
                        if self.telegram_bot:
                            self.telegram_bot.send_message(msg)
                        self.execute_trade(signal)

                self.monitor_trades()
                time.sleep(5 if self.active_trades else 60)

        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
            self.running = False
        except Exception as e:
            logger.error(f"Unexpected error: {e}", exc_info=True)
            if self.telegram_bot:
                self.telegram_bot.send_message(f"❌ Bot error: {e}")
        finally:
            self.cleanup()
```

Wire `main()` in `live.py`:

```python
    logger.info(
        "MT5 LIVE TRADING SYSTEM | %s | tf=%s | risk=$%.2f | lots=%s | side=%s | buy_now=%s | close_now=%s",
        args.symbol,
        args.timeframe,
        args.risk,
        args.lots,
        args.side,
        args.buy_now,
        args.close_now,
    )
    # ... after LiveTradingBot constructed ...
        bot.run(side=args.side, open_now=args.buy_now, close_now=args.close_now)
```

Also update the preflight hint line to mention optional mode:

```python
            print(f"  run.bat {args.symbol} {args.risk:g} {args.timeframe}{lots_hint} buy")
```

- [ ] **Step 4: Run unit tests**

Run: `venv\Scripts\python.exe -m pytest tests/unit/test_live_cli.py tests/unit/test_close_active_trades.py tests/unit/test_market_signal.py -v`

Expected: PASS

- [ ] **Step 5: Commit** (only if the user asked to commit)

```bash
git add src/tradingbot/runtime/live_bot.py src/tradingbot/cli/live.py tests/unit/test_market_signal.py
git commit -m "feat: support immediate BUY/SELL and close_now in live bot"
```

---

### Task 4: `run.bat` 5th mode argument

**Files:**
- Modify: `run.bat`

**Interfaces:**
- Consumes: CLI flags from Task 1/3
- Produces: `run.bat SYMBOL RISK TF LOTS [buy|sell|close]`

- [ ] **Step 1: Update banner + args**

Near the top usage echo, change to:

```bat
echo Usage: run.bat [SYMBOL] [RISK] [TIMEFRAME] [LOTS] [buy^|sell^|close]
echo Example: run.bat XAUUSD 100 M5 0.01 sell
echo.
echo Modes: buy (default) opens market BUY; sell opens SELL; close flattens tracked trades.
```

After `LOTS` default block, add:

```bat
set "MODE=%~5"
if "%MODE%"=="" set "MODE=buy"
set "MODE=!MODE!"
for %%A in (buy sell close) do if /I "!MODE!"=="%%A" set "MODE_OK=1"
if not defined MODE_OK (
  echo ERROR: Invalid mode "%MODE%". Use buy, sell, or close.
  pause
  exit /b 1
)

echo Using:
echo   Symbol    = %SYMBOL%
echo   Risk      = %RISK%
echo   Timeframe = %TIMEFRAME%
echo   Lots      = %LOTS%
echo   Mode      = %MODE%
echo.
```

(Remove the older `Using:` block that lacks Mode, or merge so Mode appears once.)

- [ ] **Step 2: Map mode to python flags**

Replace the final `python main.py ... --buy-now` invocation with:

```bat
if /I "%MODE%"=="close" (
  echo Closing bot-tracked trades on %SYMBOL% ...
  python main.py %SYMBOL% --risk %RISK% --timeframe %TIMEFRAME% --lots %LOTS% --close-now
) else if /I "%MODE%"=="sell" (
  echo Opening SELL on %SYMBOL% ^(risk=%RISK%, tf=%TIMEFRAME%, lots=%LOTS%^) then monitoring...
  python main.py %SYMBOL% --risk %RISK% --timeframe %TIMEFRAME% --lots %LOTS% --buy-now --side sell
) else (
  echo Opening BUY on %SYMBOL% ^(risk=%RISK%, tf=%TIMEFRAME%, lots=%LOTS%^) then monitoring...
  python main.py %SYMBOL% --risk %RISK% --timeframe %TIMEFRAME% --lots %LOTS% --buy-now --side buy
)
```

- [ ] **Step 3: Sanity-check bat syntax**

Run: `cmd /c "run.bat XAUUSD 100 M5 0.01 nope"`  
Expected: prints invalid mode error and exits before long pip install ideally — note: current bat installs deps before python; invalid mode should be checked **before** venv/pip work. Place the MODE validation immediately after LOTS defaults (before Python/venv section) so bad args fail fast.

- [ ] **Step 4: Commit** (only if the user asked to commit)

```bash
git add run.bat
git commit -m "feat: run.bat buy|sell|close mode argument"
```

---

### Task 5: Verification

**Files:** none (run commands)

- [ ] **Step 1: Run full unit suite relevant to this feature**

Run:

```bat
venv\Scripts\python.exe -m pytest tests/unit/test_live_cli.py tests/unit/test_close_active_trades.py tests/unit/test_market_signal.py tests/unit/test_features_and_risk.py -v
```

Expected: all PASS

- [ ] **Step 2: Manual MT5 checks** (operator machine)

1. `run.bat XAUUSD 100 M5 0.01 buy` → BUY in Toolbox → Trade  
2. Telegram `/close` → position closed; bot map empty  
3. `run.bat XAUUSD 100 M5 0.01 sell` → SELL; SL above; TPs below  
4. `run.bat XAUUSD 100 M5 0.01 close` on fresh process → “nothing to close”, exit 0  

- [ ] **Step 3: Mark plan tasks complete in this file** (checkboxes)

---

## Spec coverage checklist

| Spec requirement | Task |
|------------------|------|
| `run.bat … buy\|sell\|close` | 4 |
| Default mode buy | 4 |
| `--side` / `--buy-now` / `--close-now` | 1, 3 |
| Mutual exclusion open vs close | 1 |
| Direction-aware market signal (ask/bid) | 3 |
| Reuse `execute_trade` + SELL monitor | 3 (no change to monitor) |
| `close_active_trades` tracked-only | 2 |
| Telegram `/close` | 2 |
| `/stopalgo` does not flatten | 2 (unchanged) |
| Startup lists `/close` | 3 |
| Empty close exits cleanly | 2, 3 |
| Unit tests without MT5 | 1, 2, 3 |
