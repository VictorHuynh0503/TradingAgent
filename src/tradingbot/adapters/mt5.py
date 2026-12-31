# ==================== mt5_core.py ====================
"""
Core MT5 functionality - handles all MetaTrader 5 operations
Single responsibility: MT5 data and trading operations
"""

import MetaTrader5 as mt5
import pandas as pd
import logging
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)

class MT5Core:
    """Core MetaTrader 5 interface with optimized operations"""

    # Mapping of timeframe strings to MT5 constants
    # https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesfrom_py#timeframe 
    TIMEFRAME_MAP = {
        "M1": mt5.TIMEFRAME_M1,
        "M2": mt5.TIMEFRAME_M2,
        "M3": mt5.TIMEFRAME_M3,
        "M4": mt5.TIMEFRAME_M4,
        "M5": mt5.TIMEFRAME_M5,
        "M6": mt5.TIMEFRAME_M6,
        "M10": mt5.TIMEFRAME_M10,
        "M12": mt5.TIMEFRAME_M12,
        "M15": mt5.TIMEFRAME_M15,
        "M20": mt5.TIMEFRAME_M20,
        "M30": mt5.TIMEFRAME_M30,
        "H1": mt5.TIMEFRAME_H1,
        "H2": mt5.TIMEFRAME_H2,
        "H3": mt5.TIMEFRAME_H3,
        "H4": mt5.TIMEFRAME_H4,
        "H6": mt5.TIMEFRAME_H6,
        "H8": mt5.TIMEFRAME_H8,
        "H12": mt5.TIMEFRAME_H12,
        "D1": mt5.TIMEFRAME_D1,
        "W1": mt5.TIMEFRAME_W1,
        "MN1": mt5.TIMEFRAME_MN1,
    }

    def __init__(self):
        self.initialized = False
        self.symbol_cache = {}
        
    def initialize(self) -> bool:
        """Initialize MT5 connection"""
        if not self.initialized:
            if mt5.initialize():
                self.initialized = True
                logger.info("MT5 initialized successfully")
            else:
                logger.error("MT5 initialization failed")
                return False
        return True
    
    def shutdown(self):
        """Shutdown MT5 connection"""
        if self.initialized:
            mt5.shutdown()
            self.initialized = False
            logger.info("MT5 connection closed")
    
    def get_symbol_info(self, symbol: str) -> Optional[Any]:
        """Get symbol information with caching"""
        if symbol not in self.symbol_cache:
            if not self.initialize():
                return None
                
            info = mt5.symbol_info(symbol)
            if info is None:
                return None
                
            if not info.visible:
                if not mt5.symbol_select(symbol, True):
                    return None
                    
            self.symbol_cache[symbol] = info
            
        return self.symbol_cache[symbol]
    
    def get_price_data(self, symbol: str, timeframe: int = mt5.TIMEFRAME_M5, count: int = 200) -> Optional[pd.DataFrame]:
        """Get OHLC data for a symbol"""
        if not self.initialize():
            return None
            
        try:
            rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
            if rates is None:
                return None
            
            df = pd.DataFrame(rates)
            df['time'] = pd.to_datetime(df['time'], unit='s')
            return df
        except Exception as e:
            logger.error(f"Error getting data for {symbol}: {e}", exc_info=True)
            return None

    def resolve_timeframe(self, timeframe_str: str) -> int:
        """Convert timeframe string (e.g., 'M5') to MT5 constant; default to M5."""
        if not timeframe_str:
            return mt5.TIMEFRAME_M5
        return self.TIMEFRAME_MAP.get(timeframe_str.upper(), mt5.TIMEFRAME_M5)
    
    def get_price_data_4h(self, symbol: str, timeframe: int = mt5.TIMEFRAME_H4, count: int = 200) -> Optional[pd.DataFrame]:
        """Get OHLC data for a symbol"""
        if not self.initialize():
            return None
            
        try:
            rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
            if rates is None:
                return None
            
            df = pd.DataFrame(rates)
            df['time'] = pd.to_datetime(df['time'], unit='s')
            return df
        except Exception as e:
            logger.error(f"Error getting data for {symbol}: {e}", exc_info=True)
            return None    
    def get_enhanced_price_data(self, df: pd.DataFrame, sma_periods: List[int] = [432, 864, 1728]) -> Optional[pd.DataFrame]:

        if df is None:
            return None
        
        # Calculate SMAs
        for i, period in enumerate(sma_periods, start=1):
            df[f'sma_{i}'] = df['close'].rolling(window=period).mean()
        
        # Calculate distance vs first SMA
        df['distance_vs_sma1'] = df['close'] - df['sma_1']
        df = self.calculate_atrs(df)

        #calculate moving average of volume
        df['volume_ma'] = df['tick_volume'].rolling(window=20).mean()
        
        return df
    
    def calculate_atr(self, df: pd.DataFrame, period: int = 14) -> Optional[float]:
        """Calculate Average True Range"""
        if df is None or len(df) < period + 1:
            return None
        
        df_copy = df.copy()
        df_copy['high_low'] = df_copy['high'] - df_copy['low']
        df_copy['high_close_prev'] = abs(df_copy['high'] - df_copy['close'].shift(1))
        df_copy['low_close_prev'] = abs(df_copy['low'] - df_copy['close'].shift(1))
        df_copy['true_range'] = df_copy[['high_low', 'high_close_prev', 'low_close_prev']].max(axis=1)
        df_copy['atr'] = df_copy['true_range'].rolling(window=period).mean()
        
        return df_copy['atr'].iloc[-1]

    def calculate_atrs(self, df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
        """
        Calculate ATR for the given dataframe
        
        Parameters:
            df: DataFrame with 'high', 'low', 'close' columns
            period: ATR period (default 14)
        
        Returns:
            DataFrame with original data plus 'atr' column
        """
        df_copy = df.copy()
        
        # Calculate true range components
        df_copy['high_low'] = df_copy['high'] - df_copy['low']
        df_copy['high_close_prev'] = abs(df_copy['high'] - df_copy['close'].shift(1))
        df_copy['low_close_prev'] = abs(df_copy['low'] - df_copy['close'].shift(1))
        
        # True range is the maximum of the three
        df_copy['true_range'] = df_copy[['high_low', 'high_close_prev', 'low_close_prev']].max(axis=1)
        
        # Calculate ATR as rolling mean of true range
        df_copy['atr'] = df_copy['true_range'].rolling(window=period).mean()
        
        # Drop intermediate calculation columns
        df_copy.drop(columns=['high_low', 'high_close_prev', 'low_close_prev', 'true_range'], inplace=True)
        
        return df_copy

        
    def get_account_info(self) -> Optional[Dict[str, float]]:
        """Get account information"""
        if not self.initialize():
            return None
            
        account_info = mt5.account_info()
        if account_info:
            return {
                'balance': account_info.balance,
                'equity': account_info.equity,
                'margin': account_info.margin,
                'free_margin': account_info.margin_free
            }
        return None

    def calculate_lot_size(self, symbol: str, entry_price: float, stop_loss: float, risk_amount: float) -> float:
        """Calculate lot size based on risk amount"""
        try:
            price_diff = abs(entry_price - stop_loss)
            if price_diff == 0:
                return 0.0
            
            lot_size = round(risk_amount / price_diff, 2)
            return lot_size

        except Exception as e:
            logger.error(f"Error calculating lot size: {e}", exc_info=True)
            return 0.0
    
    def send_order(self, symbol: str, order_type: int, volume: float, **kwargs) -> Optional[Any]:
        """Send trading order
        
        Args:
            symbol: Trading symbol
            order_type: 0 for BUY, 1 for SELL
            volume: Lot size
            **kwargs: Additional parameters (comment, deviation, magic)
        """
        if not self.initialize():
            return None
            
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": volume,
            "type": order_type,
            "deviation": kwargs.get('deviation', 20),
            "magic": kwargs.get('magic', 234567),
            "comment": kwargs.get('comment', 'AutoTrade'),
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        return mt5.order_send(request)
    
    def modify_position(self, ticket: int, symbol: str, stop_loss: Optional[float] = None, 
                       take_profit: Optional[float] = None) -> bool:
        """Modify position stop loss and take profit"""
        if not self.initialize():
            return False
            
        try:
            request = {
                "action": mt5.TRADE_ACTION_SLTP,
                "symbol": symbol,
                "position": ticket,
                "sl": stop_loss,
                "tp": take_profit,
            }
            
            result = mt5.order_send(request)
            if result and result.retcode == mt5.TRADE_RETCODE_DONE:
                logger.info(f"Modified position {ticket}")
                return True
            return False
        except Exception as e:
            logger.error(f"Error modifying position: {e}", exc_info=True)
            return False
    
    def close_position(self, ticket: int, symbol: str, volume: float) -> bool:
        """Close position (full or partial)"""
        if not self.initialize():
            return False
            
        try:
            positions = mt5.positions_get(symbol=symbol)
            position = None
            
            for pos in positions:
                if pos.ticket == ticket:
                    position = pos
                    break
            
            if position is None:
                return False
            
            # Reverse order type for closing
            order_type = 1 if position.type == 0 else 0  # SELL to close BUY, BUY to close SELL
            
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": volume,
                "type": order_type,
                "position": ticket,
                "deviation": 20,
                "magic": 234567,
                "comment": "Close_Position",
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            
            result = mt5.order_send(request)
            return result and result.retcode == mt5.TRADE_RETCODE_DONE

        except Exception as e:
            logger.error(f"Error closing position: {e}", exc_info=True)
            return False
    
    def get_positions(self, symbol: Optional[str] = None) -> List[Any]:
        """Get current positions"""
        if not self.initialize():
            return []
            
        positions = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
        return list(positions) if positions else []