"""Backward-compatible re-export."""

from tradingbot.logging_config import JsonFormatter, setup_logging

__all__ = ["JsonFormatter", "setup_logging"]
