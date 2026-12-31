"""Pull OHLC from MT5 into the Parquet lake."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from tradingagent.adapters.mt5 import MT5Core
from tradingagent.data.store import MarketStore

logger = logging.getLogger(__name__)


def ingest_symbol(
    symbol: str,
    timeframe: str = "M5",
    count: int = 5000,
    store: Optional[MarketStore] = None,
    mt5_core: Optional[MT5Core] = None,
) -> Path:
    store = store or MarketStore()
    core = mt5_core or MT5Core()
    owns_connection = mt5_core is None

    try:
        if not core.initialize():
            raise RuntimeError("MT5 initialization failed")
        info = core.get_symbol_info(symbol)
        if info is None:
            raise RuntimeError(f"Symbol {symbol} not found or not available")

        tf = core.resolve_timeframe(timeframe)
        df = core.get_price_data(symbol, timeframe=tf, count=count)
        if df is None or df.empty:
            raise RuntimeError(f"No price data returned for {symbol} {timeframe}")

        path = store.write_bars(df, symbol=symbol, timeframe=timeframe)
        logger.info("Ingested %s %s -> %s (%d bars)", symbol, timeframe, path, len(df))
        return path
    finally:
        if owns_connection:
            core.shutdown()
