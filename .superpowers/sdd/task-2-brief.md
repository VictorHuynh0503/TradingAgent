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

Add methods (exact behavior as below):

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

Do NOT change `/stopalgo` (it must not flatten). Do NOT change ATR signal logic. Do NOT wire `run()` close_now yet (Task 3).

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv\Scripts\python.exe -m pytest tests/unit/test_close_active_trades.py -v`

Expected: PASS

- [ ] **Step 5: Commit** — SKIP. Do not commit.

## Global Constraints

- Close only entries in this process’s `active_trades` (never all MT5 positions).
- `/stopalgo` must not close positions; `/close` does.
- Prefer unit tests that need no live MT5.
