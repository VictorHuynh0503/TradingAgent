"""Thin shim — prefer `python -m tradingbot.cli.live`."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow `python main.py` even if editable install was skipped.
_SRC = Path(__file__).resolve().parent / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

try:
    from tradingbot.cli.live import main
except ModuleNotFoundError as exc:
    if exc.name != "tradingbot":
        raise
    print(
        "ERROR: package 'tradingbot' not found.\n"
        "Use the project venv, or install once:\n"
        "  .\\venv\\Scripts\\activate\n"
        "  pip install -e \".[dev,research]\"\n"
        "Then re-run:\n"
        "  python main.py BTCUSD --hybrid-live\n"
        "Or:\n"
        "  .\\venv\\Scripts\\python.exe main.py BTCUSD --hybrid-live"
    )
    raise SystemExit(1) from exc

if __name__ == "__main__":
    raise SystemExit(main())
