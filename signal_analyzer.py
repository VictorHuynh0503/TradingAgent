# ==================== signal_analyzer.py ====================
"""
Signal analysis logic - detects trading signals
Single responsibility: Market signal detection and analysis
"""

import pandas as pd
import logging
from typing import Optional, Dict, Any
from mt5_core import MT5Core
import numpy as np
import math

logger = logging.getLogger(__name__)

import numpy as np


def calculate_lsr_slope(prices_series, period):
    """
    Calculate least squares regression slope using NumPy
    prices_series: numpy array or pandas series of close prices
    period: lookback period
    Returns: slope value
    """
    # Get last 'period' prices
    y = prices_series[-period:]
    
    # Create x values: 0, 1, 2, ..., period-1
    x = np.arange(period)
    
    # Calculate means
    x_mean = np.mean(x)
    y_mean = np.mean(y)
    
    # Calculate slope using vectorized operations
    # slope = Σ((x - x_mean) * (y - y_mean)) / Σ((x - x_mean)²)
    numerator = np.sum((x - x_mean) * (y - y_mean))
    denominator = np.sum((x - x_mean) ** 2)
    
    if denominator == 0:
        return 0.0
    
    slope = numerator / denominator
    return slope

class SignalAnalyzer:
    """Analyzes market data for trading signals with configurable parameters"""
    
    def __init__(self, mt5_core: MT5Core, atr_period: int = 14, 
                 atr_multiplier_min: float = 1.75, atr_multiplier_max: float = 4,
                 max_sma_distance_std: float = 3.0,
                 atr_h4_slope_threshold: float = 0.0):
        """
        Initialize signal analyzer
        
        Args:
            mt5_core: MT5Core instance
            atr_period: Period for ATR calculation
            atr_multiplier_min: Minimum ATR multiplier for signal
            atr_multiplier_max: Maximum ATR multiplier for signal
            max_sma_distance_std: Maximum distance from SMA in standard deviations
        """
        self.mt5_core = mt5_core
        self.atr_period = atr_period
        self.atr_multiplier_min = atr_multiplier_min
        self.atr_multiplier_max = atr_multiplier_max
        self.max_sma_distance_std = max_sma_distance_std
        self.last_signal_times = {}
        self.atr_h4_slope_threshold = atr_h4_slope_threshold
    
    def check_atr_signal(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Check for ATR-based signal
        
        Returns:
            Dictionary with signal details or None if no signal
            {
                'symbol': str,
                'direction': 0 (buy) or 1 (sell),
                'time': datetime,
                'entry_price': float,
                'signal_candle_open': float,
                'candle_range': float,
                'atr': float,
                'atr_ratio': float,
                'sma_values': [sma1, sma2, sma3],
                'sma_distance_std': float
            }
        """
        df_5M = self.mt5_core.get_price_data(symbol, count=28800)
        df = self.mt5_core.get_enhanced_price_data(df_5M)
        df_4h_raw = self.mt5_core.get_price_data_4h(symbol, count=40)
        df_4h = self.mt5_core.get_enhanced_price_data(df_4h_raw)
        # Calculate ATR of the H4 dataframe
        if df_4h is None or len(df_4h) < self.atr_period + 1:
            return None
        
        if len(df_4h) < 36:
            return None
        
        atr_values = df_4h['atr'].iloc[-6:-1].values  # Last 5 completed candles
        
        # Calculate linear regression to determine trend
        # x = np.arange(len(atr_values))
        atr_slope = calculate_lsr_slope(atr_values,5)
        
        # Normalize slope by average ATR to get percentage change
        avg_atr = np.mean(atr_values)
        slope_percentage = (atr_slope / avg_atr) * 100 if avg_atr != 0 else 0
        # # ATR is reducing if slope percentage is below threshold (negative)
        atr_reducing = 1 if slope_percentage < self.atr_h4_slope_threshold else 0
        
        if df is None or len(df) < self.atr_period + 2:
            return None
        
        # EMA conditions
        df['long_ema_condition'] = (
            (df['open'] > df['sma_1']) &
            (df['close'] > df['sma_1']) &
            (df['open'].shift(1) > df['sma_1'].shift(1)) &
            (df['close'].shift(1) > df['sma_1'].shift(1)) &
            (df['open'].shift(2) > df['sma_1'].shift(2)) &
            (df['close'].shift(2) > df['sma_1'].shift(2))
        )
        
        df['short_ema_condition'] = (
            (df['open'] < df['sma_1']) &
            (df['close'] < df['sma_1']) &
            (df['open'].shift(1) < df['sma_1'].shift(1)) &
            (df['close'].shift(1) < df['sma_1'].shift(1)) &
            (df['open'].shift(2) < df['sma_1'].shift(2)) &
            (df['close'].shift(2) < df['sma_1'].shift(2))
        )
        current_candle = df.iloc[-2]  # Use completed candle

        atr = self.mt5_core.calculate_atr(df, self.atr_period)
        
        if pd.isna(atr) or atr == 0:
            return None
        
        candle_range = abs(current_candle['close'] - current_candle['open'])
        candle_time = current_candle['time']
        
        # Prevent duplicate signals
        last_signal_key = f"{symbol}_{candle_time}"
        if last_signal_key in self.last_signal_times:
            return None
        
        # Calculate SMA distance ratio
        distances_sma1 = df['distance_vs_sma1'].dropna()
        std_dist_sma1 = distances_sma1.std()
        current_distance = current_candle['distance_vs_sma1']
        ma_distance_ratio = 0 if std_dist_sma1 == 0 else abs((current_distance + candle_range) / std_dist_sma1)
        # Calculate slope for short and long period of 9 and 36 period on 4H
        short_slope = calculate_lsr_slope(df_4h['close'],9)
        long_slope = calculate_lsr_slope(df_4h['close'],36)
        
        # Debug logging
        logger.info(f"Candle time: {candle_time}")
        logger.info(f"Candle range: {candle_range:.5f}, ATR: {atr:.5f}, Ratio: {candle_range/atr:.2f}x")
        logger.info(f"SMA distance ratio: {ma_distance_ratio:.2f} (std: {std_dist_sma1:.5f})")
        logger.info(f"H4 ATR values (last 5 completed): {atr_values}")
        logger.info(f"ATR trend slope: {atr_slope:.2f}, Slope %: {slope_percentage:.2f}%, ATR reducing: {atr_reducing}")
        logger.info(f"Short slope: {short_slope:.2f}, long slope: {long_slope:.2f}")
        logger.info('=' * 50)

        # Check ATR condition
        atr_ratio = candle_range / atr
        if not (self.atr_multiplier_min <= atr_ratio <= self.atr_multiplier_max):
            return None
        
        # Check SMA distance condition
        if ma_distance_ratio > self.max_sma_distance_std:
            return None

        #Check ATR slope condition
        if not atr_reducing:
            logger.info(f"ATR consolidation is not met: {atr_values}")
            return None
        
        # Determine direction: 0 = buy (long), 1 = sell (short)
        direction = 0 if current_candle['close'] > current_candle['open'] else 1
        # Check slope condition
        if direction == 0 and short_slope <= long_slope:
            logger.info('slope condition not met')
            return None
        if direction == 1 and short_slope>= long_slope:
            logger.info('slope condition not met')
            return None
        
        # Check SMA for long/short condition
        if direction == 0 \
        and not current_candle['long_ema_condition'] \
        and not self._check_sma_condition(current_candle,direction):
            return None
        if direction == 1 \
        and not current_candle['short_ema_condition'] \
        and not self._check_sma_condition(current_candle,direction):
            return None
        
        # Valid signal found
        self.last_signal_times[last_signal_key] = candle_time
        
        return {
            'symbol': symbol,
            'direction': direction,
            'time': candle_time,
            'entry_price': current_candle['close'],
            'signal_candle_open': current_candle['open'],
            'candle_range': candle_range,
            'atr': atr,
            'atr_ratio': atr_ratio,
            'sma_values': [current_candle['sma_1'], current_candle['sma_2'], current_candle['sma_3']],
            'sma_distance_std': ma_distance_ratio
        }
    
    def _check_sma_condition(self, candle: pd.Series, direction: int) -> bool:
        """Check SMA alignment condition
        
        Args:
            candle: Current candle data
            direction: 0 for buy, 1 for sell
        """
        sma1 = candle['sma_1']
        sma2 = candle['sma_2']
        sma3 = candle['sma_3']
        price_close = candle['close']
        price_open = candle['open']
        
        if direction == 0:  # Buy
            return sma1 > sma2 
        else:  # Sell
            return sma1 < sma2 
    
    def get_market_status(self, symbol: str) -> str:
        """Get current market status for a symbol"""
        df_price = self.mt5_core.get_price_data(symbol, count=3000)
        df = self.mt5_core.get_enhanced_price_data(df_price)
        if df is None:
            return f"❌ No data available for {symbol}"
        
        current_candle = df.iloc[-1]
        atr = self.mt5_core.calculate_atr(df, self.atr_period)
        current_range = current_candle['high'] - current_candle['low']
        
        symbol_info = self.mt5_core.get_symbol_info(symbol)
        digits = symbol_info.digits if symbol_info else 5
        
        status = f"<b>{symbol}:</b>\n"
        status += f"  Current Price: {current_candle['close']:.{digits}f}\n"
        status += f"  Range: {current_range:.{digits}f}\n"
        status += f"  ATR({self.atr_period}): {atr:.{digits}f}\n"
        status += f"  Ratio: {current_range/atr:.2f}x\n"
        
        # SMA status
        price = current_candle['close']
        sma_1 = current_candle['sma_1']
        sma_2 = current_candle['sma_2']
        sma_3 = current_candle['sma_3']
        
        status += f"  SMAs:\n"
        status += f"    SMA1: {sma_1:.{digits}f}\n"
        status += f"    SMA2: {sma_2:.{digits}f}\n"
        status += f"    SMA3: {sma_3:.{digits}f}\n"
        status += f"  Price vs SMAs:\n"
        status += f"    vs SMA1: {'Above' if price > sma_1 else 'Below'} ({((price/sma_1-1)*100):+.2f}%)\n"
        status += f"    vs SMA2: {'Above' if price > sma_2 else 'Below'} ({((price/sma_2-1)*100):+.2f}%)\n"
        status += f"    vs SMA3: {'Above' if price > sma_3 else 'Below'} ({((price/sma_3-1)*100):+.2f}%)\n"
        
        return status