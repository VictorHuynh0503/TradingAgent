# Task 1 Report: CLI flags (parser)

**Status:** DONE
**Commits:** none (skipped per controller)

## What changed

- Created `tests/unit/test_live_cli.py` with the brief's five tests verbatim.
- Added `side_to_direction(side: str) -> int` in `src/tradingbot/cli/live.py` (`buy→0`, `sell→1`, invalid side raises `ValueError`).
- Updated `build_parser()`: `--side {buy,sell}` default `buy`; `--buy-now` and `--close-now` in a mutually exclusive group.
- `main()` still calls `bot.run(buy_now=args.buy_now)` (line 133). No runtime open/close or `run.bat` changes.

## Self-review

- Defaults, sell-now, close-now, and mutual exclusion match the brief.
- `side_to_direction` is unused by `main` until a later task; that is intentional.
- Invalid `--side` is rejected by argparse `choices`, so the `ValueError` path is extra safety, untested.
- RED was a collection `ImportError` (`side_to_direction` missing), which matches the brief's expected failure mode. GREEN is 5 passed.

## TDD evidence

### RED

Command:

```
venv\Scripts\python.exe -m pytest tests/unit/test_live_cli.py -v
```

Exit code: 2

```
============================= test session starts =============================
platform win32 -- Python 3.11.9, pytest-9.2.0, pluggy-1.7.0 -- F:\Projects\TradingAgent\venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: F:\Projects\TradingAgent
configfile: pyproject.toml
collecting ... collected 0 items / 1 error

=================================== ERRORS ====================================
________________ ERROR collecting tests/unit/test_live_cli.py _________________
ImportError while importing test module 'F:\Projects\TradingAgent\tests\unit\test_live_cli.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\Admins\AppData\Local\Programs\Python\Python311\Lib\importlib\__init__.py:126: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_live_cli.py:3: in <module>
    from tradingbot.cli.live import build_parser, side_to_direction
E   ImportError: cannot import name 'side_to_direction' from 'tradingbot.cli.live' (F:\Projects\TradingAgent\src\tradingbot\cli\live.py)
=========================== short test summary info ===========================
ERROR tests/unit/test_live_cli.py
!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
======================== 14 warnings, 1 error in 1.06s ========================
```

(Matplotlib `PyparsingDeprecationWarning` lines omitted; they are environment noise, not test failures.)

### GREEN

Same command. Exit code: 0

```
collecting ... collected 5 items

tests/unit/test_live_cli.py::test_side_to_direction PASSED               [ 20%]
tests/unit/test_live_cli.py::test_parser_defaults_side_buy PASSED        [ 40%]
tests/unit/test_live_cli.py::test_parser_sell_now PASSED                 [ 60%]
tests/unit/test_live_cli.py::test_parser_close_now PASSED                [ 80%]
tests/unit/test_live_cli.py::test_parser_rejects_buy_now_and_close_now PASSED [100%]

======================= 5 passed, 14 warnings in 0.80s ========================
```

## Concerns

None that block later tasks. `side_to_direction` is not wired into `main` yet.
