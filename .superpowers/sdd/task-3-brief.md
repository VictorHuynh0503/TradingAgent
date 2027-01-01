### Task 3: Direction-aware open + `run()` API + CLI wiring

**Files:**
- Modify: `src/tradingbot/runtime/live_bot.py` (`build_market_buy_signal`, `open_buy_and_track`, `run`)
- Modify: `src/tradingbot/cli/live.py` (`main`)
- Create: `tests/unit/test_market_signal.py`

**Interfaces:**
- Consumes: `close_active_trades` from Task 2 (already in tree); CLI `--side` / `--buy-now` / `--close-now` from Task 1
- Produces:
  - `build_market_signal(self, direction: int) -> Dict[str, Any]`
  - `open_and_track(self, direction: int) -> bool`
  - `run(self, buy_now: bool = False, *, side: str = "buy", open_now: bool = False, close_now: bool = False) -> None`
  - Keep thin wrappers `build_market_buy_signal` / `open_buy_and_track` calling direction `0`

**Controller resolution:** The plan’s sample DataFrame had 1 row but `build_market_signal` requires `len(df) >= 20`. Use the 20-row fixture below (verbatim).

- [ ] **Step 1: Write failing test** — create `tests/unit/test_market_signal.py`:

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
        {
            "time": list(range(20)),
            "open": [100.0] * 20,
            "high": [101.0] * 20,
            "low": [99.0] * 20,
            "close": [100.5] * 20,
        }
    )
    bot.mt5_core.calculate_atr.return_value = 1.0
    bot.mt5_core.get_tick.return_value = MagicMock(ask=110.2, bid=110.0)

    sig = bot.build_market_signal(1)
    assert sig["direction"] == 1
    assert sig["entry_price"] == 110.0
```

- [ ] **Step 2:** `venv\Scripts\python.exe -m pytest tests/unit/test_market_signal.py -v` → FAIL (`build_market_signal` missing)

- [ ] **Step 3: Implement** as in the plan:

Replace BUY-only helpers with `build_market_signal` / `open_and_track` (+ thin BUY wrappers). BUY uses ask; SELL uses bid.

Update `run(...)` exactly as planned:
- `buy_now` implies `open_now=True`
- `close_now` → `close_active_trades()` then `cleanup()` then return
- Startup message includes `/close`
- `open_now` opens via `open_and_track(direction)` then monitor loop
- ATR signal wait path unchanged when not `open_now`

Wire `main()` in `live.py`:
- Log includes side, buy_now, close_now
- `bot.run(side=args.side, open_now=args.buy_now, close_now=args.close_now)`
- Preflight hint ends with ` buy`

Do not change ATR signal generation. Do not change `run.bat` (Task 4).

- [ ] **Step 4:** Run  
`venv\Scripts\python.exe -m pytest tests/unit/test_live_cli.py tests/unit/test_close_active_trades.py tests/unit/test_market_signal.py -v`  
Expected: PASS

- [ ] **Step 5: Commit** — SKIP. Do not commit.

## Global Constraints

- Close only `active_trades`.
- `--buy-now` + `--side`; `--close-now` mutually exclusive (already in parser).
- Default side buy.
- `/stopalgo` does not flatten; `/close` does (already registered).
- No ATR signal logic changes.
- Unit tests without live MT5.
