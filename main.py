"""Thin shim — prefer `python -m tradingagent.cli.live`."""

from tradingagent.cli.live import main

if __name__ == "__main__":
    raise SystemExit(main())
