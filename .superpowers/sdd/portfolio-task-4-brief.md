### Task 4: Monitor loop + trail apply + Telegram/console

**Files:**
- Modify: `src/tradingbot/runtime/portfolio.py` (replace stub `run_monitor`)
- Modify: `tests/unit/test_portfolio.py`

**Implement:**

1. `apply_trails() -> list[tuple[int, float]]`  
   For each open position with an entry in `self.trails`:
   - get tick + symbol_info.point
   - side from `pos.type` (0 buy / 1 sell — MT5 ORDER_TYPE)
   - `trail_candidate_sl(...)`; if not None, `modify_position(ticket, symbol, stop_loss=new_sl, take_profit=pos.tp or None)`
   - return list of (ticket, new_sl) updated
   - drop trail keys for tickets no longer open

2. `execute_command(cmd: dict) -> str` — human-readable reply:
   - list → formatted table of all positions
   - sl / tp → modify_position; keep other side of SL/TP from position
   - trail → set/clear `self.trails`
   - close → `close_target` and summarize
   - quit → set `self._stop = True`
   - error → return message / help

3. `run_monitor(telegram_bot=None, refresh_seconds=3.0)`:
   - Register telegram handlers if bot given: `/positions`→list, `/sl`, `/tp`, `/trail`, `/close`, `/stopalgo`→quit  
     Handlers should parse message text via `parse_portfolio_command` and reply with `execute_command` result via `send_message`.
   - Start telegram `start_listening()` if available
   - Console: daemon thread reading stdin → queue of lines
   - Loop until `_stop` or KeyboardInterrupt:
     - drain queue → parse → execute → print
     - `apply_trails()`
     - print positions snapshot
     - sleep refresh_seconds
   - stop telegram listening in finally

**Test (required):**

```python
def test_apply_trails_updates_sl():
    core = MagicMock()
    pos = SimpleNamespace(ticket=7, symbol="XAUUSD", type=0, volume=0.01, sl=100.0, tp=0.0)
    core.get_positions.return_value = [pos]
    core.get_tick.return_value = MagicMock(bid=110.0, ask=110.1)
    core.get_symbol_info.return_value = MagicMock(point=0.01, digits=2)
    core.modify_position.return_value = True
    pm = PortfolioManager(core)
    pm.trails[7] = 100
    updated = pm.apply_trails()
    assert updated and updated[0][0] == 7
    core.modify_position.assert_called()
```

Also unit-test `execute_command` for trail set and list with mocked positions (no live loop needed).

Do NOT rewrite run.bat. Do NOT commit.
Preserve close_target and helpers.

## Global Constraints

- Monitor shows all account positions
- Console + Telegram share parse_portfolio_command
- Point trail profit-only via trail_candidate_sl
