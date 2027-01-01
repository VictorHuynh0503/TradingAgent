# Portfolio Task 1 Report — Pure helpers

**Status:** GREEN  
**Commits:** none

## What landed

- `src/tradingbot/runtime/portfolio.py` — helpers only. No `PortfolioManager`.
- `tests/unit/test_portfolio.py` — verbatim cases from the brief.

Helpers:

- `parse_close_target` — `all`, all-digit ticket, `symbol:NAME`, otherwise symbol. Empty raw uses `default_symbol` when set, else `("all", None)`.
- `select_positions` — all / ticket / symbol equality on `.ticket` and `.symbol`.
- `trail_candidate_sl` — BUY (`side=0`) candidate `bid - points * point`, return only if unset (`current_sl <= 0`) or strictly higher. SELL (`side=1`) candidate `ask + points * point`, return only if unset or strictly lower.
- `parse_portfolio_command` — strip, lower, optional leading `/`. `sl`/`tp` ticket+price, `trail` points or `off`→0, `close` target (default `all`), `list`, `quit`, else `cmd=error` with a `message`.

`run.bat` and `cli/live.py` were not modified.

## TDD

1. RED: `venv\Scripts\python.exe -m pytest tests/unit/test_portfolio.py -v`  
   Collection error: `ModuleNotFoundError: No module named 'tradingbot.runtime.portfolio'`.
2. GREEN: same command → **7 passed**, 14 warnings.

## Test summary

```
tests/unit/test_portfolio.py::test_parse_close_target_all PASSED
tests/unit/test_portfolio.py::test_parse_close_target_ticket PASSED
tests/unit/test_portfolio.py::test_parse_close_target_symbol_forms PASSED
tests/unit/test_portfolio.py::test_select_positions PASSED
tests/unit/test_portfolio.py::test_trail_buy_only_raises PASSED
tests/unit/test_portfolio.py::test_trail_sell_only_lowers PASSED
tests/unit/test_portfolio.py::test_parse_commands PASSED
7 passed, 14 warnings in ~1s
```

Warnings are pre-existing matplotlib/pyparsing deprecations pulled in via the project pytest config, not from these helpers.

## Concerns

- Verbatim tests do not cover `current_sl <= 0` (implemented as “always allow first set”) or `default_symbol`.
- `parse_portfolio_command` lowercases the whole line, so `close XAUUSD` yields `target="xauusd"`. `select_positions` compares symbols exactly. Task 2 must normalize symbol case when wiring close, or ticket/symbol matching will miss broker symbols.
- Unknown side values return `None`. Equal candidate vs current SL returns `None` (no improvement).

## Fix round

`trail` points `< 1` (except `off`/`0`) return `cmd=error`. `trail_candidate_sl` returns `None` when `points <= 0`. Close targets keep typed case; `all`/`off` and the verb are lowercased. `select_positions` matches symbols with `casefold`.

```
tests/unit/test_portfolio.py -v
11 passed, 14 warnings in 0.94s
```

New cases: `trail 10 -5` → error; `trail_candidate_sl` points=0 → None; `close XAUUSD` target stays `XAUUSD`; `select_positions` matches `xauusd` to `XAUUSD`.

Concern: `symbol:NAME` in `parse_close_target` still keeps the token after the colon as typed (already the case). Multi-word close targets other than `all` are preserved as typed.
