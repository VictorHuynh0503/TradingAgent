"""Canonical bar schema for the Parquet lake."""

from __future__ import annotations

BAR_COLUMNS = [
    "time",
    "open",
    "high",
    "low",
    "close",
    "tick_volume",
    "spread",
    "real_volume",
    "symbol",
    "timeframe",
]

REQUIRED_OHLC = ["time", "open", "high", "low", "close", "tick_volume"]
