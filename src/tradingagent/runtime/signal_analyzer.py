"""
Live signal analyzer — fetches bars via MT5 adapter, evaluates shared domain strategy.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Set

import MetaTrader5 as mt5
import pandas as pd

from tradingagent.adapters.mt5 import MT5Core
from tradingagent.domain.features import calculate_lsr_slope, enhance_ohlc
from tradingagent.domain.models import StrategyParams
from tradingagent.domain.strategy.atr_signal import evaluate_atr_signal

logger = logging.getLogger(__name__)


class SignalAnalyzer:
    """Analyzes market data for trading signals using shared domain logic."""

    def __init__(
        self,
        mt5_core: MT5Core,
        atr_period: int = 14,
        atr_multiplier_min: float = 1.75,
        atr_multiplier_max: float = 4.0,
        max_sma_distance_std: float = 3.0,
        atr_h4_slope_threshold: float = 0.0,
        timeframe: int = mt5.TIMEFRAME_M5,
        trend_slope_threshold: float = 0.02,
        atr_multiplier_sl: float = 3.0,
        tp_multipliers=(3.0, 8.0, 12.0, 20.0),
        **_ignored,
    ):
        self.mt5_core = mt5_core
        self.timeframe = timeframe
        self.last_signal_times: Set[str] = set()
        self.params = StrategyParams(
            atr_period=atr_period,
            atr_multiplier_min=atr_multiplier_min,
            atr_multiplier_max=atr_multiplier_max,
            max_sma_distance_std=max_sma_distance_std,
            atr_h4_slope_threshold=atr_h4_slope_threshold,
            trend_slope_threshold=trend_slope_threshold,
            atr_multiplier_sl=atr_multiplier_sl,
            tp_multipliers=tuple(tp_multipliers),
        )
        # Compatibility aliases
        self.atr_period = atr_period
        self.atr_multiplier_min = atr_multiplier_min
        self.atr_multiplier_max = atr_multiplier_max
        self.max_sma_distance_std = max_sma_distance_std
        self.atr_h4_slope_threshold = atr_h4_slope_threshold
        self.trend_slope_threshold = trend_slope_threshold

    def check_atr_signal(self, symbol: str) -> Optional[Dict[str, Any]]:
        df_primary = self.mt5_core.get_price_data(symbol, timeframe=self.timeframe, count=28800)
        df_h4 = self.mt5_core.get_price_data_4h(symbol, count=40)
        if df_primary is None or df_h4 is None:
            return None

        signal = evaluate_atr_signal(
            symbol=symbol,
            df_primary=df_primary,
            df_h4=df_h4,
            params=self.params,
            seen_keys=self.last_signal_times,
            use_closed_bar=True,
        )
        if signal is None:
            return None

        logger.info(
            "✅ ENTRY: %s | Dir: %s | ATR Ratio: %.2f",
            symbol,
            signal.direction,
            signal.atr_ratio,
        )
        return signal.to_dict()

    def get_market_status(self, symbol: str) -> str:
        df_5m = self.mt5_core.get_price_data(symbol, timeframe=self.timeframe, count=28800)
        df = enhance_ohlc(
            df_5m,
            sma_periods=list(self.params.sma_periods),
            atr_period=self.params.atr_period,
            volume_ma_period=self.params.volume_ma_period,
        )
        if df is None:
            return f"❌ No data available for {symbol}"

        current_candle = df.iloc[-1]
        atr = float(df["atr"].iloc[-1]) if not pd.isna(df["atr"].iloc[-1]) else float("nan")

        df_4h_raw = self.mt5_core.get_price_data_4h(symbol, count=40)
        df_4h = enhance_ohlc(df_4h_raw, atr_period=self.params.atr_period)
        trend_status = "Unknown"
        trend_emoji = "⚪"
        if df_4h is not None and len(df_4h) > 20:
            h4_slope = calculate_lsr_slope(df_4h["close"].values, 20)
            px = float(df_4h["close"].iloc[-1])
            slope_pct = (h4_slope / px) * 100 if px else 0.0
            if slope_pct > self.trend_slope_threshold:
                trend_status = f"BULLISH (+{slope_pct:.3f}%)"
                trend_emoji = "🟢"
            elif slope_pct < -self.trend_slope_threshold:
                trend_status = f"BEARISH ({slope_pct:.3f}%)"
                trend_emoji = "🔴"
            else:
                trend_status = f"FLAT ({slope_pct:.3f}%)"
                trend_emoji = "🟡"

        symbol_info = self.mt5_core.get_symbol_info(symbol)
        digits = symbol_info.digits if symbol_info else 5
        status = f"📊 <b>STATUS REPORT: {symbol}</b>\n"
        status += f"─" * 25 + "\n"
        status += f"{trend_emoji} <b>H4 Trend:</b> {trend_status}\n"
        status += f"💰 <b>Price:</b> {current_candle['close']:.{digits}f}\n"
        status += f"📏 <b>ATR({self.atr_period}):</b> {atr:.{digits}f}\n"
        if current_candle.get("volume_ma"):
            rvol = float(current_candle["tick_volume"]) / float(current_candle["volume_ma"])
            status += f"\n⛽ <b>MOMENTUM:</b>\n   • RVOL: {rvol:.2f}x\n"
        status += f"─" * 25
        return status
