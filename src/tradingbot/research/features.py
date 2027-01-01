"""Shared research feature matrix (live dry-run == research)."""

from __future__ import annotations

from typing import List, Optional

import numpy as np
import pandas as pd

from tradingbot.domain.features import calculate_lsr_slope, enhance_ohlc
from tradingbot.domain.models import StrategyParams

FEATURE_COLUMNS: List[str] = [
    "atr_ratio",
    "sma_distance_std",
    "rvol",
    "h4_slope_pct",
    "ret_1",
    "ret_3",
    "range_atr",
    "rsi_14",
    "vol_z",
    "sma_slope",
]


def _rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0).rolling(period).mean()
    loss = (-delta.clip(upper=0.0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100.0 - (100.0 / (1.0 + rs))


def build_feature_matrix(
    df_primary: pd.DataFrame,
    df_h4: pd.DataFrame,
    params: StrategyParams,
) -> Optional[pd.DataFrame]:
    """
    Build per-bar feature rows aligned to primary OHLC.

    Rolling windows produce NaNs at the head; callers should dropna before train.
    """
    if df_primary is None or df_h4 is None or df_primary.empty or df_h4.empty:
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

    out = df.copy()
    candle_range = (out["close"] - out["open"]).abs()
    atr = out["atr"].replace(0, np.nan)
    out["atr_ratio"] = candle_range / atr

    dist = out["distance_vs_sma1"]
    rolling_std = dist.rolling(window=max(50, params.atr_period * 5), min_periods=20).std()
    out["sma_distance_std"] = (dist.abs() / rolling_std.replace(0, np.nan)).fillna(0.0)

    out["rvol"] = out["tick_volume"] / out["volume_ma"].replace(0, np.nan)

    # Map latest H4 slope onto each primary bar by asof merge on time
    h4 = df4.copy()
    slopes = []
    lookback = params.h4_slope_lookback
    for i in range(len(h4)):
        if i + 1 < lookback:
            slopes.append(np.nan)
            continue
        window = h4["close"].iloc[i + 1 - lookback : i + 1].values
        slope = calculate_lsr_slope(window, lookback)
        px = float(h4["close"].iloc[i])
        slopes.append((slope / px) * 100 if px else 0.0)
    h4["h4_slope_pct"] = slopes
    h4_slim = h4[["time", "h4_slope_pct"]].sort_values("time")
    out = out.sort_values("time")
    # Ensure datetimes for asof join
    out["time"] = pd.to_datetime(out["time"])
    h4_slim["time"] = pd.to_datetime(h4_slim["time"])
    out = pd.merge_asof(out, h4_slim, on="time", direction="backward")
    out["h4_slope_pct"] = out["h4_slope_pct"].fillna(0.0)

    out["ret_1"] = out["close"].pct_change(1)
    out["ret_3"] = out["close"].pct_change(3)
    out["range_atr"] = (out["high"] - out["low"]) / atr
    out["rsi_14"] = _rsi(out["close"], 14)
    ret = out["close"].pct_change()
    out["vol_z"] = (ret - ret.rolling(50, min_periods=20).mean()) / ret.rolling(
        50, min_periods=20
    ).std().replace(0, np.nan)
    out["sma_slope"] = out["sma_1"].diff(5) / out["sma_1"].replace(0, np.nan)

    # Preserve original column order helpers for callers
    keep = ["time", "open", "high", "low", "close", "tick_volume"] + FEATURE_COLUMNS
    for col in FEATURE_COLUMNS:
        if col not in out.columns:
            out[col] = np.nan
    return out[keep]
