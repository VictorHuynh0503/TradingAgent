"""Feature engineering used by strategy (pure pandas/numpy)."""

from __future__ import annotations

from typing import List, Optional, Sequence, Union

import numpy as np
import pandas as pd


def calculate_lsr_slope(prices_series: Union[pd.Series, np.ndarray, Sequence[float]], period: int) -> float:
    """Least-squares regression slope over the last `period` values."""
    y = np.asarray(prices_series, dtype=float)[-period:]
    if len(y) < period:
        return 0.0
    x = np.arange(period, dtype=float)
    x_mean = x.mean()
    y_mean = y.mean()
    denominator = np.sum((x - x_mean) ** 2)
    if denominator == 0:
        return 0.0
    return float(np.sum((x - x_mean) * (y - y_mean)) / denominator)


def calculate_atr_series(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["high"]
    low = df["low"]
    close = df["close"]
    tr = pd.concat(
        [
            high - low,
            (high - close.shift(1)).abs(),
            (low - close.shift(1)).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.rolling(window=period).mean()


def enhance_ohlc(
    df: pd.DataFrame,
    sma_periods: List[int] | tuple = (432, 864, 1728),
    atr_period: int = 14,
    volume_ma_period: int = 20,
) -> Optional[pd.DataFrame]:
    """Add SMAs, ATR, volume MA, distance vs SMA1. Returns a copy."""
    if df is None or df.empty:
        return None
    out = df.copy()
    for i, period in enumerate(sma_periods, start=1):
        out[f"sma_{i}"] = out["close"].rolling(window=period).mean()
    out["distance_vs_sma1"] = out["close"] - out["sma_1"]
    out["atr"] = calculate_atr_series(out, atr_period)
    out["volume_ma"] = out["tick_volume"].rolling(window=volume_ma_period).mean()
    return out
