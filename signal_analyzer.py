# ==================== signal_analyzer.py ====================
"""
Signal analysis logic - detects trading signals
Single responsibility: Market signal detection and analysis
Integrates: 
1. MT5 Price Action (ATR & SMA)
2. H4 Trend Slope (Linear Regression)
3. Binance Order Book (Liquidity & Walls)
4. Binance Volume (RVOL & Taker Delta)
"""

import pandas as pd
import logging
import requests
import numpy as np
from typing import Optional, Dict, Any

import MetaTrader5 as mt5
from mt5_core import MT5Core
from utils import calculate_lsr_slope 

logger = logging.getLogger(__name__)

class SignalAnalyzer:
    """Analyzes market data for trading signals with configurable parameters"""
    
    def __init__(self, mt5_core: MT5Core, atr_period: int = 14, 
                 atr_multiplier_min: float = 1.75, atr_multiplier_max: float = 4,
                 max_sma_distance_std: float = 3.0,
                 atr_h4_slope_threshold: float = 0.0,
                 timeframe: int = mt5.TIMEFRAME_M5,
                 # --- LIQUIDITY & TREND CONFIG ---
                #  obi_threshold: float = 0.20,        # Min 20% order book imbalance
                #  wall_size_multiplier: float = 5.0,  # A wall is 5x larger than avg level
                #  min_room_to_atr_ratio: float = 0.5, # Must have room equal to 0.5x ATR
                 trend_slope_threshold: float = 0.02, # Min H4 slope % to define a trend
                #  aggregation_interval: float = 100
                 ):
        
        self.mt5_core = mt5_core
        self.atr_period = atr_period
        self.atr_multiplier_min = atr_multiplier_min
        self.atr_multiplier_max = atr_multiplier_max
        self.max_sma_distance_std = max_sma_distance_std
        self.atr_h4_slope_threshold = atr_h4_slope_threshold
        self.last_signal_times = {}
        self.timeframe = timeframe
        
        # # New Parameters
        # self.obi_threshold = obi_threshold
        # self.wall_size_multiplier = wall_size_multiplier
        # self.min_room_to_atr_ratio = min_room_to_atr_ratio
        self.trend_slope_threshold = trend_slope_threshold
        # self.aggregation_interval = aggregation_interval


    def _analyze_orderbook_liquidity(self, symbol: str, direction: int, current_atr: float) -> Dict[str, Any]:
        """
        Fetches Binance Depth and AGGREGATES it to find:
        1. Imbalance (OBI) on specific depth (e.g. $250)
        2. Structural Walls (based on aggregated liquidity)
        """
        url = "https://api.binance.com/api/v3/depth"
        
        result = {
            "valid": False, "obi": 0.0, 
            "wall_distance": float('inf'), "has_room": True, "reason": ""
        }

        try:
            # Limit 1000 gives us enough raw data to aggregate deeply
            params = {"symbol": symbol, "limit": 5000} 
            response = requests.get(url, params=params, timeout=2)
            
            if response.status_code != 200:
                logger.error(f"Binance Liquidity API Error: {response.status_code}")
                return result

            data = response.json()
            
            # --- 1. AGGREGATION LOGIC ---
            interval = self.aggregation_interval

            # Process Bids
            bids = pd.DataFrame(data["bids"], columns=["price", "quantity"], dtype=float)
            bids["bucket"] = (bids["price"] // interval) * interval
            bids_agg = bids.groupby("bucket")["quantity"].sum().reset_index().sort_values("bucket", ascending=False)

            # Process Asks
            asks = pd.DataFrame(data["asks"], columns=["price", "quantity"], dtype=float)
            asks["bucket"] = (asks["price"] // interval) * interval
            asks_agg = asks.groupby("bucket")["quantity"].sum().reset_index().sort_values("bucket", ascending=True)

            if bids_agg.empty or asks_agg.empty:
                return result

            # Determine Mid Price (based on aggregated best levels)
            best_bid = bids_agg["bucket"].iloc[0]
            best_ask = asks_agg["bucket"].iloc[0]
            mid_price = (best_bid + best_ask) / 2

            # --- 2. OBI CALCULATION (Smart Depth) ---
            # We want to check Imbalance for the next $250 of price movement.
            # If interval is $25, that is the top 10 rows.
            depth_to_check = 250.0 
            levels_to_check = int(depth_to_check / interval)
            levels_to_check = max(3, levels_to_check) # Ensure we check at least 3 levels

            top_bids_vol = bids_agg["quantity"].head(levels_to_check).sum()
            top_asks_vol = asks_agg["quantity"].head(levels_to_check).sum()
            total_vol = top_bids_vol + top_asks_vol
            
            if total_vol > 0:
                result["obi"] = (top_bids_vol - top_asks_vol) / total_vol

            # --- 3. WALL DETECTION (On Aggregated Data) ---
            # If Buying (0), we fear Sell Walls (Asks). If Selling (1), we fear Buy Walls (Bids).
            opposing_book = asks_agg if direction == 0 else bids_agg
            
            # Dynamic Threshold: 3x the average volume of the near-term book
            avg_level_size = opposing_book["quantity"].head(10).mean()
            wall_threshold = avg_level_size * self.wall_size_multiplier
            
            nearest_wall_dist = float('inf')
            
            # Scan the aggregated book for walls
            # We skip the very first bucket as it's the current active price
            for index, row in opposing_book.iloc[1:].iterrows():
                if row["quantity"] > wall_threshold:
                    nearest_wall_dist = abs(row["bucket"] - mid_price)
                    
                    # Stop scanning if we are excessively far away (e.g. > 5x ATR) to save time
                    if nearest_wall_dist > (current_atr * 5):
                        break
                    
                    # Found a valid nearby wall, stop scanning
                    break
            
            result["wall_distance"] = nearest_wall_dist
            
            # Require room = 0.5 * ATR before hitting a wall
            min_required_room = current_atr * self.min_room_to_atr_ratio
            
            if nearest_wall_dist < min_required_room:
                result["has_room"] = False
                result["reason"] = f"Agg Wall ({interval}$) at {nearest_wall_dist:.2f} < Min Room {min_required_room:.2f}"
            
            result["valid"] = True
            return result
            
        except Exception as e:
            logger.error(f"Liquidity Check Exception: {e}")
            return result
    # def _analyze_volume_momentum(self, symbol: str, direction: int) -> Dict[str, Any]:
    #     """
    #     Analyzes Real Volume to check:
    #     1. RVOL > 1.5 (Burst Validation)
    #     2. Taker Buy Ratio (Aggression check)
    #     """
    #     url = "https://api.binance.com/api/v3/klines"
        
    #     result = {
    #         "valid": False, "rvol": 0.0, "taker_buy_ratio": 0.5, 
    #         "is_burst": False, "reason": ""
    #     }

    #     try:
    #         # Fetch last 25 candles (M5 interval) for SMA-20 calculation
    #         params = {"symbol": symbol, "interval": "5m", "limit": 25}
    #         response = requests.get(url, params=params, timeout=2)
            
    #         if response.status_code != 200:
    #             logger.error(f"Binance Vol API Error: {response.status_code}")
    #             return result

    #         data = response.json()
    #         # Index 5 = Total Volume, Index 9 = Taker Buy Vol
    #         df_vol = pd.DataFrame(data, columns=['time', 'open', 'high', 'low', 'close', 'volume', 
    #                                              'close_time', 'q_vol', 'trades', 'taker_buy_vol', 'ig1', 'ig2'])
            
    #         df_vol['volume'] = df_vol['volume'].astype(float)
    #         df_vol['taker_buy_vol'] = df_vol['taker_buy_vol'].astype(float)
            
    #         # --- 1. RVOL ---
    #         current_vol = df_vol['volume'].iloc[-1]
    #         avg_vol = df_vol['volume'].iloc[-21:-1].mean()
            
    #         if avg_vol == 0: return result
    #         rvol = current_vol / avg_vol
    #         result["rvol"] = rvol
            
    #         # --- 2. TAKER DELTA ---
    #         taker_buy_vol = df_vol['taker_buy_vol'].iloc[-1]
    #         taker_buy_ratio = taker_buy_vol / current_vol if current_vol > 0 else 0.5
    #         result["taker_buy_ratio"] = taker_buy_ratio
            
    #         # --- 3. DECISION ---
    #         if rvol < 1.5: # Require 1.5x Volume Burst
    #             result["reason"] = f"Low RVOL ({rvol:.2f})"
    #             return result
                
    #         if direction == 0 and taker_buy_ratio < 0.5: # Buy needs Aggressive Buyers
    #             result["reason"] = f"Buy Signal but Sellers Dominate ({1-taker_buy_ratio:.2%})"
    #             return result
                
    #         if direction == 1 and taker_buy_ratio > 0.5: # Sell needs Aggressive Sellers
    #             result["reason"] = f"Sell Signal but Buyers Dominate ({taker_buy_ratio:.2%})"
    #             return result

    #         result["valid"] = True
    #         result["is_burst"] = True
    #         return result
            
    #     except Exception as e:
    #         logger.error(f"Volume Check Exception: {e}")
    #         return result
        
    def _check_volume_condition(self, candle: pd.Series) -> bool:
        """Helper to check basic volume condition"""
        volume_ma = candle["volume_ma"]
        volume_threshold = 1.5 * volume_ma
    
        return candle['tick_volume'] >= volume_threshold

    def _check_sma_condition(self, candle: pd.Series, direction: int) -> bool:
        """Helper to check basic SMA alignment"""
        sma1, sma2 = candle['sma_1'], candle['sma_2']
        return sma1 > sma2 if direction == 0 else sma1 < sma2

    def check_atr_signal(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        MAIN EXECUTION FLOW:
        1. H4 Trend & ATR Consolidation Check
        2. M5 Price Breakout Check (ATR & SMA)
        3. Binance Liquidity Check (OBI & Walls)
        4. Binance Volume Check (RVOL & Delta)
        """
        # 1. FETCH DATA
        df_5M = self.mt5_core.get_price_data(symbol, timeframe=self.timeframe, count=28800)
        df = self.mt5_core.get_enhanced_price_data(df_5M)
        df_4h_raw = self.mt5_core.get_price_data_4h(symbol, count=40)
        df_4h = self.mt5_core.get_enhanced_price_data(df_4h_raw)
        
        if df_4h is None or len(df_4h) < 36 or df is None or len(df) < self.atr_period + 2:
            return None
        # Logging
        # logger.info(f"Analyzing {symbol} | M5 Candles: {len(df)} | H4 Candles: {len(df_4h)}")
        # logger.info(f"Current M5 Price: {df['close'].iloc[-1]:.5f} | H4 Price: {df_4h['close'].iloc[-1]:.5f}")            
        # 2. CHECK H4 ATR CONSOLIDATION
        atr_values = df_4h['atr'].iloc[-6:-1].values
        atr_slope = calculate_lsr_slope(atr_values, 5)
        avg_atr = np.mean(atr_values)
        slope_percentage = (atr_slope / avg_atr) * 100 if avg_atr != 0 else 0
        atr_reducing = 1 if slope_percentage < self.atr_h4_slope_threshold else 0
        
        # if not atr_reducing: return None

        # 3. CHECK H4 TREND SLOPE (Price Direction)
        h4_price_slope = calculate_lsr_slope(df_4h['close'], 20)
        current_price_h4 = df_4h['close'].iloc[-1]
        trend_slope_pct = (h4_price_slope / current_price_h4) * 100

        # 4. PREPARE M5 SIGNAL
        current_candle = df.iloc[-2] # Last completed candle
        candle_time = current_candle['time']
        
        last_signal_key = f"{symbol}_{candle_time}"
        if last_signal_key in self.last_signal_times: return None

        atr = self.mt5_core.calculate_atr(df, self.atr_period)
        if pd.isna(atr) or atr == 0: return None
        
        candle_range = abs(current_candle['close'] - current_candle['open'])
        atr_ratio = candle_range / atr
        
        # SMA Distance Logic
        distances_sma1 = df['distance_vs_sma1'].dropna()
        std_dist_sma1 = distances_sma1.std()
        current_distance = current_candle['distance_vs_sma1']
        ma_distance_ratio = 0 if std_dist_sma1 == 0 else abs((current_distance + candle_range) / std_dist_sma1)
        
        direction = 0 if current_candle['close'] > current_candle['open'] else 1

        # Logging all parameters
        logger.info(f"Analyzing {symbol} | \
                    Candle Time: {candle_time} | Direction: {direction}\
                    ATR: {atr:.5f} | Candle Range: {candle_range:.5f} | ATR Ratio: {atr_ratio:.2f} | SMA Dist Std: {ma_distance_ratio:.2f} | H4 Trend Slope: {trend_slope_pct:.3f}%")
        # 1. LIQUIDITY (OBI & WALLS)
        # liq_analysis = self._analyze_orderbook_liquidity(symbol, direction, atr)
        # logger.info(f"Liquidity Analysis: {liq_analysis}")

        # 2. MOMENTUM (RVOL & TAKER)
        # vol_analysis = self._analyze_volume_momentum(symbol, direction)
        
        # logger.info(f"Volume Analysis: {vol_analysis}")
        volume_condition = self._check_volume_condition(current_candle)
        logger.info(f"Relative volume: {current_candle['tick_volume']/current_candle['volume_ma']:.2f} | Volume Condition Met: {volume_condition}")
        # --- SIGNAL FILTERS ---
        
        # Filter A: ATR Size
        if not (self.atr_multiplier_min <= atr_ratio <= self.atr_multiplier_max): return None
            
        # Filter B: SMA Extension
        if ma_distance_ratio > self.max_sma_distance_std: return None
            
        

        # Filter C: H4 Trend Alignment
        if direction == 0 and trend_slope_pct < -self.trend_slope_threshold:
            logger.info(f"⛔ Blocked: Counter-Trend Buy (H4 Slope: {trend_slope_pct:.3f}%)")
            return None
        if direction == 1 and trend_slope_pct > self.trend_slope_threshold:
            logger.info(f"⛔ Blocked: Counter-Trend Sell (H4 Slope: {trend_slope_pct:.3f}%)")
            return None

        # Filter D: SMA Alignment & Volume
        # if direction == 0:
        #     if not (current_candle['close'] > current_candle['sma_1'] and self._check_sma_condition(current_candle, 0)): return None
        # else:
        #     if not (current_candle['close'] < current_candle['sma_1'] and self._check_sma_condition(current_candle, 1)): return None
                
        # if current_candle['tick_volume'] < 1500: return None

        # ============================================================
        # EXTERNAL VALIDATION: BINANCE ORDER BOOK & VOLUME
        # ============================================================
        
        
        
        # if not liq_analysis["valid"]: return None 
            
        # if not liq_analysis["spread_ok"]:
        #     logger.info(f"⛔ Blocked by Liquidity: {liq_analysis['reason']}")
        #     return None
            
        # obi = liq_analysis["obi"]
        # if (direction == 0 and obi <= self.obi_threshold) or (direction == 1 and obi >= -self.obi_threshold):
        #     logger.info(f"⛔ Blocked: Weak OBI ({obi:.2f})")
        #     return None
            
        # if not liq_analysis["has_room"]:
        #     logger.info(f"🧱 Blocked: {liq_analysis['reason']}")
        #     return None

        if not volume_condition:
            logger.info(f"⛔ Blocked: Low Volume Condition")
            return None

        
        # ============================================================
        # SIGNAL CONFIRMED
        # ============================================================
        
        self.last_signal_times[last_signal_key] = candle_time
        
        logger.info(f"✅ ENTRY: {symbol} | Dir: {direction} | ATR Ratio: {atr_ratio:.2f} ")

        return {
            'symbol': symbol,
            'direction': direction,
            'time': candle_time,
            'entry_price': current_candle['close'],
            'signal_candle_open': current_candle['open'],
            'candle_range': candle_range,
            'atr': atr,
            'atr_ratio': atr_ratio,
            # 'obi': obi,
            # 'wall_distance': liq_analysis['wall_distance'],
            'rvol': current_candle['tick_volume']/current_candle['volume_ma'],
            'sma_values': [current_candle['sma_1'], current_candle['sma_2'], current_candle['sma_3']],
            'sma_distance_std': ma_distance_ratio
        }

    
    def get_market_status(self, symbol: str) -> str:
            """
            Generates a full 'Market Health Report' including:
            1. Price & ATR
            2. H4 Trend Direction (Slope)
            3. Order Book Liquidity (OBI & Walls)
            4. Volume Momentum (RVOL & Taker Delta)
            """
            # 1. FETCH BASIC DATA
            df_5M = self.mt5_core.get_price_data(symbol, count=28800)
            df = self.mt5_core.get_enhanced_price_data(df_5M)
            
            if df is None:
                return f"❌ No data available for {symbol}"
                
            current_candle = df.iloc[-1]
            atr = self.mt5_core.calculate_atr(df, self.atr_period)
            current_range = current_candle['high'] - current_candle['low']
            
            # 2. FETCH H4 TREND DATA
            df_4h_raw = self.mt5_core.get_price_data_4h(symbol, count=40)
            df_4h = self.mt5_core.get_enhanced_price_data(df_4h_raw)
            
            trend_status = "Unknown"
            trend_emoji = "⚪"
            
            if df_4h is not None and len(df_4h) > 20:
                h4_slope = calculate_lsr_slope(df_4h['close'], 20)
                current_price_h4 = df_4h['close'].iloc[-1]
                slope_pct = (h4_slope / current_price_h4) * 100
                
                if slope_pct > self.trend_slope_threshold:
                    trend_status = f"BULLISH (+{slope_pct:.3f}%)"
                    trend_emoji = "🟢"
                elif slope_pct < -self.trend_slope_threshold:
                    trend_status = f"BEARISH ({slope_pct:.3f}%)"
                    trend_emoji = "🔴"
                else:
                    trend_status = f"FLAT ({slope_pct:.3f}%)"
                    trend_emoji = "🟡"

            # 3. FETCH BINANCE LIQUIDITY & VOLUME (Live Check)
            # We assume direction=0 (Buy) to check Ask Walls, but detailed output shows both if needed
            # For status check, we just want raw metrics, so we pass direction=0 as placeholder
            # liq_data = self._analyze_orderbook_liquidity(symbol, direction=0, current_atr=atr)
            # vol_data = self._analyze_volume_momentum(symbol, direction=0)
            # print(f"Liquidity Data: {liq_data}")
            # print(f"Volume Data: {vol_data}")
            # 4. FORMAT OUTPUT STRING
            symbol_info = self.mt5_core.get_symbol_info(symbol)
            digits = symbol_info.digits if symbol_info else 5
            
            status = f"📊 <b>STATUS REPORT: {symbol}</b>\n"
            status += f"─" * 25 + "\n"
            
            # Section A: Price & Trend
            status += f"{trend_emoji} <b>H4 Trend:</b> {trend_status}\n"
            status += f"💰 <b>Price:</b> {current_candle['close']:.{digits}f}\n"
            status += f"📏 <b>ATR({self.atr_period}):</b> {atr:.{digits}f}\n"
            
            # Section B: Liquidity (Order Book)
            # if liq_data:
            #     obi = liq_data["obi"]
            #     obi_icon = "🟢" if obi > 0.1 else ("🔴" if obi < -0.1 else "⚪")
                
            #     status += f"\n💧 <b>LIQUIDITY (Binance):</b>\n"
            #     status += f"   • OBI Imbalance: {obi_icon} {obi:.2f} ({(obi*100):.1f}%)\n"
            #     status += f"   • Wall Dist: {liq_data['wall_distance']:.2f}\n"
            #     # status += f"   • Spread: {'✅ OK' if liq_data['spread_ok'] else '❌ WIDE'}\n"
            # else:
            #     status += f"\n💧 <b>LIQUIDITY:</b> ❌ API Error / No Data\n"
                
            # Section C: Momentum (Volume)
            if current_candle['volume_ma']:
                status += f"\n⛽ <b>MOMENTUM:</b>\n"
                status += f"   • RVOL: {current_candle['tick_volume']/current_candle['volume_ma']:.2f}x\n"
            else:
                status += f"\n⛽ <b>MOMENTUM:</b> ❌ No Data\n"

            
            status += f"─" * 25
            return status