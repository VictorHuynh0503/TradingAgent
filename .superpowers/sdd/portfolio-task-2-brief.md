### Task 2: `PortfolioManager.close_target`

**Files:**
- Modify: `src/tradingbot/runtime/portfolio.py`
- Modify: `tests/unit/test_portfolio.py`

**Interfaces:**
- `PortfolioManager(mt5_core)`
- `close_target(raw_target: str) -> dict` with keys `closed: list[int]`, `failed: list[int]`, `error: str | None`
- Uses Task 1 helpers: `parse_close_target`, `select_positions`
- Calls `mt5.get_positions()`, `mt5.close_position(ticket, symbol, volume)`
- Clears trail entry on successful close
- Missing ticket → `error` set, empty closed

**Test (add to test_portfolio.py):**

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

Also add a test that `close_target("all")` closes every mocked position.

Implement roughly:

```python
class PortfolioManager:
    def __init__(self, mt5_core):
        self.mt5 = mt5_core
        self.trails: dict[int, int] = {}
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
            if ok:
                self.trails.pop(pos.ticket, None)
        return {"closed": closed, "failed": failed, "error": None}
```

TDD. Do NOT commit. Do NOT wire CLI/run.bat yet.
Do NOT implement full run_monitor yet (Task 4).

## Global Constraints

- Close any MT5 position (no magic filter).
