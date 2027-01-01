## Review fix: unmatched symbol close exits 1

- `PortfolioManager.close_target`: `kind == "symbol"` with no matches returns `error` `No open positions matching {value!r}`, `closed=[]`. Empty `all` stays success (`error` None). Ticket miss unchanged.
- Monitor parse: bare `close` is `error` `close needs all|ticket|SYMBOL`. Explicit `close all` still closes the book.
- Tests: `test_close_target_unknown_symbol_sets_error` (XAUUSD book, `NOSYMBOL`), `test_bare_close_requires_target`.
- `venv\Scripts\python.exe -m pytest tests/unit/test_portfolio.py tests/unit/test_live_cli.py -q` → 42 passed, 14 matplotlib/pyparsing warnings. No commit.
