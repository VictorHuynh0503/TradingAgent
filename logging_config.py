"""Backward-compatible re-export."""

from tradingagent.logging_config import JsonFormatter, setup_logging

__all__ = ["JsonFormatter", "setup_logging"]
