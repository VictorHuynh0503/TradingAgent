"""Thin shim — prefer `python -m tradingbot.cli.live`."""

from tradingbot.cli.live import main

if __name__ == "__main__":
    raise SystemExit(main())
