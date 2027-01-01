# Portfolio Task 2 report — PortfolioManager.close_target

## Status
Done. `PortfolioManager.close_target` added only. CLI and `run_monitor` not wired. No commit.

## TDD
1. RED: `venv\Scripts\python.exe -m pytest tests/unit/test_portfolio.py::test_close_target_ticket_and_missing tests/unit/test_portfolio.py::test_close_target_all_closes_every_position -q` → 2 failed, `ImportError: cannot import name 'PortfolioManager'`.
2. GREEN: `venv\Scripts\python.exe -m pytest tests/unit/test_portfolio.py -q` → 13 passed, 14 matplotlib/pyparsing warnings (pre-existing).

## Behavior
- Parses target with `parse_close_target`, selects with `select_positions` over `mt5.get_positions()` (no magic filter).
- Missing ticket returns `error="Ticket {n} not found"`, empty `closed`/`failed`.
- Each selected position calls `mt5.close_position(ticket, symbol, float(volume))`.
- Success appends ticket to `closed` and `trails.pop(ticket, None)`. Failure appends to `failed`.
- Result keys: `closed`, `failed`, `error`.

## Tests
- `test_close_target_ticket_and_missing` — ticket 10 closes, trail cleared, call args checked; ticket 999 sets error.
- `test_close_target_all_closes_every_position` — both mocked positions closed.

## Concerns
- Partial `close_position` False path is implemented but not covered by a dedicated test.
- Empty `get_positions()` for `all` returns success with empty lists (no error).
- CLI still does not call this method (intentional for later tasks).
