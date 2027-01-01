### Task 1: Pure helpers (resolve, trail, parse)

**Files:**
- Create: `src/tradingbot/runtime/portfolio.py` (helpers only — no PortfolioManager class yet unless empty stub needed)
- Create: `tests/unit/test_portfolio.py`

**Interfaces:**
- `parse_close_target(raw: str, default_symbol: str | None = None) -> tuple[str, str | int | None]`
  - `("all", None)` | `("ticket", int)` | `("symbol", str)`
- `select_positions(positions: list, kind: str, value) -> list`
- `trail_candidate_sl(*, side: int, bid: float, ask: float, point: float, points: int, current_sl: float) -> float | None`
  - side 0=BUY 1=SELL; None if no improvement
  - `current_sl <= 0` = unset → always allow first set
- `parse_portfolio_command(line: str) -> dict`
  - strip, lower, allow leading `/`

**Tests (verbatim):**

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

TDD: write tests → RED → implement → GREEN.
Do NOT commit.
Do NOT implement PortfolioManager.close_target yet (Task 2).
Do NOT modify run.bat or live.py.

## Global Constraints

- Trailing: points × point; BUY only raises SL; SELL only lowers SL.
- Prefer unit tests without live MT5.
