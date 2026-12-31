"""ATR multi-filter signal — closed-bar only, no broker I/O."""

from __future__ import annotations

from typing import Optional, Set

import numpy as np
import pandas as pd

from tradingagent.domain.features import calculate_lsr_slope, enhance_ohlc
from tradingagent.domain.models import Signal, StrategyParams


def _volume_ok(candle: pd.Series, mult: float) -> bool:
    volume_ma = candle.get("volume_ma")
    if volume_ma is None or pd.isna(volume_ma) or volume_ma == 0:
        return False
    return float(candle["tick_volume"]) >= mult * float(volume_ma)


def evaluate_atr_signal(
    symbol: str,
    df_primary: pd.DataFrame,
    df_h4: pd.DataFrame,
    params: StrategyParams,
    seen_keys: Optional[Set[str]] = None,
    use_closed_bar: bool = True,
) -> Optional[Signal]:
    """
    Evaluate ATR entry on the last *completed* primary bar (iloc[-2] when use_closed_bar).

    Returns Signal or None. Mutates seen_keys when provided to de-dupe by symbol+time.
    """
    if df_primary is None or df_h4 is None:
        return None

    df = enhance_ohlc(
        df_primary,
        sma_periods=list(params.sma_periods),
        atr_period=params.atr_period,
        volume_ma_period=params.volume_ma_period,
    )
    df4 = enhance_ohlc(
        df_h4,
        sma_periods=list(params.sma_periods),
        atr_period=params.atr_period,
        volume_ma_period=params.volume_ma_period,
    )
    if df is None or df4 is None:
        return None
    if len(df4) < max(36, params.h4_slope_lookback + 1):
        return None
    min_bars = max(params.atr_period + 2, max(params.sma_periods) + 2, params.volume_ma_period + 2)
    if len(df) < min_bars:
        return None

    # H4 trend slope (price)
    h4_price_slope = calculate_lsr_slope(df4["close"].values, params.h4_slope_lookback)
    current_price_h4 = float(df4["close"].iloc[-1])
    trend_slope_pct = (h4_price_slope / current_price_h4) * 100 if current_price_h4 else 0.0

    # Closed bar only — never use the forming candle for entry
    bar_idx = -2 if use_closed_bar and len(df) >= 2 else -1
    current_candle = df.iloc[bar_idx]
    candle_time = current_candle["time"]

    if seen_keys is not None:
        key = f"{symbol}_{candle_time}"
        if key in seen_keys:
            return None

    atr = float(df["atr"].iloc[bar_idx]) if not pd.isna(df["atr"].iloc[bar_idx]) else float("nan")
    if pd.isna(atr) or atr == 0:
        return None

    candle_range = abs(float(current_candle["close"]) - float(current_candle["open"]))
    atr_ratio = candle_range / atr

    distances = df["distance_vs_sma1"].dropna()
    std_dist = float(distances.std()) if len(distances) else 0.0
    current_distance = float(current_candle["distance_vs_sma1"])
    ma_distance_ratio = 0.0 if std_dist == 0 else abs((current_distance + candle_range) / std_dist)

    direction = 0 if float(current_candle["close"]) > float(current_candle["open"]) else 1

    if not (params.atr_multiplier_min <= atr_ratio <= params.atr_multiplier_max):
        return None
    if ma_distance_ratio > params.max_sma_distance_std:
        return None
    if direction == 0 and trend_slope_pct < -params.trend_slope_threshold:
        return None
    if direction == 1 and trend_slope_pct > params.trend_slope_threshold:
        return None
    if not _volume_ok(current_candle, params.volume_ma_mult):
        return None

    if seen_keys is not None:
        seen_keys.add(f"{symbol}_{candle_time}")

    rvol = float(current_candle["tick_volume"]) / float(current_candle["volume_ma"])
    return Signal(
        symbol=symbol,
        direction=direction,
        time=candle_time,
        entry_price=float(current_candle["close"]),
        signal_candle_open=float(current_candle["open"]),
        candle_range=candle_range,
        atr=atr,
        atr_ratio=atr_ratio,
        rvol=rvol,
        sma_values=[
            float(current_candle["sma_1"]),
            float(current_candle["sma_2"]),
            float(current_candle["sma_3"]),
        ],
        sma_distance_std=ma_distance_ratio,
        trend_slope_pct=trend_slope_pct,
    )
