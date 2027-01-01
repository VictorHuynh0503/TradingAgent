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

- [ ] **Step 5: Commit** — SKIP. Do not commit. Controller will handle git.

## Global Constraints (binding)

- Close only entries in this process’s `active_trades` (never all MT5 positions).
- `--buy-now` + `--side buy|sell` for open-now; `--close-now` mutually exclusive with open-now.
- Default omitted `run.bat` 5th arg = `buy` (preserve current behavior).
- `/stopalgo` must not close positions; `/close` does.
- Do not change ATR signal generation logic.
- Prefer unit tests that need no live MT5.
