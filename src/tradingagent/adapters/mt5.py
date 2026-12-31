# ==================== mt5_core.py ====================
"""
Core MT5 functionality - handles all MetaTrader 5 operations
Single responsibility: MT5 data and trading operations
"""

import MetaTrader5 as mt5
import pandas as pd
import logging
import math
import os
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)

# Magic number so positions are easy to spot / filter in MT5
MAGIC_NUMBER = 234567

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

    def __init__(self, terminal_path: Optional[str] = None):
        self.initialized = False
        self.symbol_cache = {}
        # Optional: MT5_PATH in .env if multiple terminals are installed
        self.terminal_path = terminal_path or os.getenv("MT5_PATH") or None

    def initialize(self) -> bool:
        """Initialize connection to the running MetaTrader 5 Desktop terminal."""
        if not self.initialized:
            ok = mt5.initialize(path=self.terminal_path) if self.terminal_path else mt5.initialize()
            if ok:
                self.initialized = True
                terminal = mt5.terminal_info()
                account = mt5.account_info()
                logger.info(
                    "MT5 connected | path=%s | trade_allowed=%s | connected=%s | account=%s | server=%s",
                    getattr(terminal, "path", None),
                    getattr(terminal, "trade_allowed", None),
                    getattr(terminal, "connected", None),
                    getattr(account, "login", None),
                    getattr(account, "server", None),
                )
            else:
                logger.error("MT5 initialize() failed | last_error=%s", mt5.last_error())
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
            return self.normalize_volume(symbol, lot_size)

        except Exception as e:
            logger.error(f"Error calculating lot size: {e}", exc_info=True)
            return 0.0

    def ensure_trading_ready(self, symbol: str) -> tuple[bool, str]:
        """Verify MT5 terminal allows trading and symbol is tradable."""
        if not self.initialize():
            return False, "MT5 initialize() failed — is MetaTrader 5 Desktop open and logged in?"

        terminal = mt5.terminal_info()
        if terminal is None:
            return False, "Cannot read terminal_info()"
        if not terminal.trade_allowed:
            return False, (
                "MT5 AutoTrading is OFF (Python orders are blocked; retcode 10027). "
                "In MetaTrader 5: click the AutoTrading toolbar button so it is green/ON, "
                "and enable Tools → Options → Expert Advisors → Allow algorithmic trading. "
                f"Terminal path: {getattr(terminal, 'path', '?')}"
            )

        account = mt5.account_info()
        if account is None:
            return False, "No account_info() — log into an account in MT5 Desktop"
        # trade_mode is DEMO/CONTEST/REAL (no DISABLED enum in MetaTrader5 package)
        if not getattr(account, "trade_allowed", True):
            return False, "Account trading is disabled (account.trade_allowed=False)"

        info = self.get_symbol_info(symbol)
        if info is None:
            return False, f"Symbol {symbol} not found — check Market Watch spelling (e.g. BTCUSDm / XAUUSDm)"
        if info.trade_mode == mt5.SYMBOL_TRADE_MODE_DISABLED:
            return False, f"Symbol {symbol} is not tradable (SYMBOL_TRADE_MODE_DISABLED)"

        return True, (
            f"Ready | account={account.login} | {account.server} | "
            f"balance={account.balance} | symbol={symbol}"
        )

    def _filling_mode(self, symbol_info: Any) -> int:
        """Pick a filling mode the broker accepts."""
        filling = getattr(symbol_info, "filling_mode", 0) or 0
        if filling & 1:  # FOK
            return mt5.ORDER_FILLING_FOK
        if filling & 2:  # IOC
            return mt5.ORDER_FILLING_IOC
        return mt5.ORDER_FILLING_RETURN

    def normalize_volume(self, symbol: str, volume: float) -> float:
        """Clamp/round volume to broker volume_min / volume_max / volume_step."""
        info = self.get_symbol_info(symbol)
        if info is None:
            return round(volume, 2)

        step = info.volume_step or 0.01
        vmin = info.volume_min or step
        vmax = info.volume_max or volume

        if step <= 0:
            return max(vmin, min(vmax, volume))

        steps = math.floor(volume / step + 1e-12)
        normalized = round(steps * step, 8)
        if normalized < vmin:
            # keep below-min as 0 so callers can reject instead of bumping up
            if volume < vmin:
                return 0.0
            normalized = vmin
        if normalized > vmax:
            normalized = vmax
        return float(normalized)

    def calc_lot_from_risk(
        self,
        symbol: str,
        entry_price: float,
        stop_loss: float,
        risk_amount: float,
    ) -> float:
        """Risk-based lots using broker tick_value (not naive risk/price_diff)."""
        info = self.get_symbol_info(symbol)
        if info is None:
            return 0.0

        price_diff = abs(entry_price - stop_loss)
        tick_size = info.trade_tick_size or 0.0
        tick_value = info.trade_tick_value or 0.0
        if price_diff <= 0 or tick_size <= 0 or tick_value <= 0:
            return 0.0

        loss_per_lot = (price_diff / tick_size) * tick_value
        if loss_per_lot <= 0:
            return 0.0

        raw = risk_amount / loss_per_lot
        return self.normalize_volume(symbol, raw)

    def fit_volume_to_margin(
        self,
        symbol: str,
        order_type: int,
        volume: float,
        price: float,
        margin_fraction: float = 0.7,
    ) -> float:
        """Shrink volume until required margin fits free margin (avoids retcode 10019)."""
        if not self.initialize() or volume <= 0:
            return 0.0

        account = mt5.account_info()
        info = self.get_symbol_info(symbol)
        if account is None or info is None:
            return 0.0

        free = float(account.margin_free)
        budget = max(0.0, free * margin_fraction)
        step = info.volume_step or 0.01
        vmin = info.volume_min or step

        volume = self.normalize_volume(symbol, volume)
        while volume >= vmin - 1e-12:
            margin = mt5.order_calc_margin(order_type, symbol, volume, price)
            if margin is None:
                logger.warning("order_calc_margin failed for %s vol=%s", symbol, volume)
                return 0.0
            if margin <= budget:
                logger.info(
                    "Lot OK for margin | vol=%.4f margin=%.2f budget=%.2f free=%.2f",
                    volume,
                    margin,
                    budget,
                    free,
                )
                return volume
            volume = self.normalize_volume(symbol, volume - step)

        logger.error(
            "No affordable lot for %s | free_margin=%.2f min_lot=%s",
            symbol,
            free,
            vmin,
        )
        return 0.0

    def get_tick(self, symbol: str) -> Optional[Any]:
        if not self.initialize():
            return None
        return mt5.symbol_info_tick(symbol)

    def find_position_ticket(
        self,
        symbol: str,
        magic: int = MAGIC_NUMBER,
        preferred_order: Optional[int] = None,
    ) -> Optional[int]:
        """Resolve the open position ticket after a market deal."""
        positions = self.get_positions(symbol)
        if not positions:
            return preferred_order

        if preferred_order:
            for pos in positions:
                if pos.ticket == preferred_order:
                    return pos.ticket

        ours = [p for p in positions if getattr(p, "magic", None) == magic]
        pool = ours or list(positions)
        pool.sort(key=lambda p: p.time, reverse=True)
        return pool[0].ticket

    def send_order(
        self,
        symbol: str,
        order_type: int,
        volume: float,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        **kwargs,
    ) -> Optional[Any]:
        """Send a market order that appears in MT5 Desktop Trade/History.

        Args:
            symbol: Trading symbol
            order_type: 0 BUY / 1 SELL (mt5.ORDER_TYPE_*)
            volume: Lot size
            stop_loss: Optional SL set on the deal (visible on chart)
            take_profit: Optional TP (usually left None; bot manages multi-TP)
            **kwargs: comment, deviation, magic
        """
        if not self.initialize():
            return None

        ready, reason = self.ensure_trading_ready(symbol)
        if not ready:
            logger.error("Cannot send order: %s", reason)
            return None

        info = self.get_symbol_info(symbol)
        tick = self.get_tick(symbol)
        if info is None or tick is None:
            logger.error("Missing symbol_info/tick for %s", symbol)
            return None

        volume = self.normalize_volume(symbol, volume)
        if volume <= 0:
            logger.error("Volume normalized to 0 for %s", symbol)
            return None

        price = tick.ask if order_type == mt5.ORDER_TYPE_BUY else tick.bid
        magic = kwargs.get("magic", MAGIC_NUMBER)
        comment = kwargs.get("comment", "ATR_Strategy")[:31]

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": volume,
            "type": order_type,
            "price": price,
            "deviation": kwargs.get("deviation", 50),
            "magic": magic,
            "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_mode(info),
        }
        if stop_loss is not None:
            request["sl"] = stop_loss
        if take_profit is not None:
            request["tp"] = take_profit

        logger.info(
            "Sending MT5 order: %s %s vol=%.4f price=%s sl=%s comment=%s",
            "BUY" if order_type == 0 else "SELL",
            symbol,
            volume,
            price,
            stop_loss,
            comment,
        )
        result = mt5.order_send(request)
        if result is None:
            logger.error("order_send returned None | last_error=%s", mt5.last_error())
            return None

        if result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(
                "Order rejected retcode=%s comment=%s request_id=%s last_error=%s",
                result.retcode,
                result.comment,
                getattr(result, "request_id", None),
                mt5.last_error(),
            )
        else:
            logger.info(
                "Order filled: order=%s deal=%s price=%s volume=%s",
                result.order,
                result.deal,
                result.price,
                result.volume,
            )
        return result
    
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
                "sl": stop_loss if stop_loss is not None else 0.0,
                "tp": take_profit if take_profit is not None else 0.0,
            }
            
            result = mt5.order_send(request)
            if result and result.retcode == mt5.TRADE_RETCODE_DONE:
                logger.info("Modified position %s SL=%s TP=%s", ticket, stop_loss, take_profit)
                return True
            logger.error(
                "modify_position failed ticket=%s retcode=%s comment=%s",
                ticket,
                getattr(result, "retcode", None),
                getattr(result, "comment", None),
            )
            return False
        except Exception as e:
            logger.error(f"Error modifying position: {e}", exc_info=True)
            return False
    
    def close_position(self, ticket: int, symbol: str, volume: float) -> bool:
        """Close position (full or partial) — shows as a deal in MT5."""
        if not self.initialize():
            return False
            
        try:
            positions = mt5.positions_get(symbol=symbol)
            position = None
            
            for pos in positions or []:
                if pos.ticket == ticket:
                    position = pos
                    break
            
            if position is None:
                logger.warning("close_position: ticket %s not found for %s", ticket, symbol)
                return False
            
            info = self.get_symbol_info(symbol)
            tick = self.get_tick(symbol)
            if info is None or tick is None:
                return False

            volume = self.normalize_volume(symbol, min(volume, position.volume))
            order_type = mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
            price = tick.bid if order_type == mt5.ORDER_TYPE_SELL else tick.ask
            
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": volume,
                "type": order_type,
                "position": ticket,
                "price": price,
                "deviation": 50,
                "magic": MAGIC_NUMBER,
                "comment": "ATR_Close",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": self._filling_mode(info),
            }
            
            result = mt5.order_send(request)
            ok = bool(result and result.retcode == mt5.TRADE_RETCODE_DONE)
            if not ok:
                logger.error(
                    "close_position failed ticket=%s retcode=%s comment=%s last_error=%s",
                    ticket,
                    getattr(result, "retcode", None),
                    getattr(result, "comment", None),
                    mt5.last_error(),
                )
            return ok

        except Exception as e:
            logger.error(f"Error closing position: {e}", exc_info=True)
            return False
    
    def get_positions(self, symbol: Optional[str] = None) -> List[Any]:
        """Get current positions"""
        if not self.initialize():
            return []
            
        positions = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
        return list(positions) if positions else []