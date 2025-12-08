import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
import warnings
from utils import calculate_lsr_slope
warnings.filterwarnings('ignore')

class Backtester:
    """Core backtesting engine with configurable stop loss and take profit levels"""
    
    def __init__(self, df: pd.DataFrame,
                 symbol: str = 'BTCUSD',
                 initial_balance: float = 1000.0,
                 risk_amount: float = 80.0,
                 atr_period: int = 14,
                 atr_multiplier_sl: float = 3.0,
                 tp_multipliers: Tuple[float, float, float, float] = (3, 8, 12, 20),
                 atr_multiplier_min: float = 1.75,
                 atr_multiplier_max: float = 3,
                 max_sma_distance_std: float = 3.0,
                 sl_method: str = 'atr',
                 atr_h4_slope_threshold: float = 0.0):
        """
        Initialize backtester with configurable parameters.
        
        Parameters:
        -----------
        df : pd.DataFrame
            OHLCV data with columns: time, open, high, low, close
        symbol : str
            Trading symbol (e.g., 'BTCUSD')
        initial_balance : float
            Starting capital
        risk_amount : float
            Dollar amount to risk per trade
        atr_period : int
            ATR calculation period
        atr_multiplier_sl : float
            Multiplier for ATR-based stop loss
        tp_multipliers : Tuple[float, float, float]
            Take profit multipliers (TP1, TP2, TP3) as multiples of candle range
        atr_multiplier_min : float
            Minimum ATR ratio for signal candles
        atr_multiplier_max : float
            Maximum ATR ratio for signal candles
        max_sma_distance_std : float
            Maximum distance from SMA in standard deviations (volatility filter)
        sl_method : str
            Stop loss method:
            - 'ema9_distance': Distance from signal open to EMA9
            - 'atr': ATR-based stop loss
            - 'fixed_pct': Fixed percentage from entry
            - 'candle_range': Signal candle range
        atr_h4_slope_threshold : float
            Threshold for ATR slope on 4H timeframe (consolidation filter)
        """
        self.df = df.copy()
        self.symbol = symbol
        self.initial_capital = initial_balance
        self.risk_per_trade = risk_amount
        self.atr_period = atr_period
        self.atr_multiplier_sl = atr_multiplier_sl
        self.tp1_multiplier = tp_multipliers[0]
        self.tp2_multiplier = tp_multipliers[1]
        self.tp3_multiplier = tp_multipliers[2]
        self.tp4_multiplier = tp_multipliers[3]
        self.atr_multiplier_min = atr_multiplier_min
        self.atr_multiplier_max = atr_multiplier_max
        self.max_sma_distance_std = max_sma_distance_std
        self.sl_method = sl_method
        self.atr_h4_slope_threshold = atr_h4_slope_threshold
        self.trades = []
        
    def calculate_atr(self, df: pd.DataFrame, period: int) -> pd.Series:
        """Calculate ATR"""
        high = df['high']
        low = df['low']
        close = df['close']
        
        tr1 = high - low
        tr2 = abs(high - close.shift())
        tr3 = abs(low - close.shift())
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        
        return tr.rolling(window=period).mean()
    
    def calculate_ema(self, series: pd.Series, period: int) -> pd.Series:
        """Calculate SMA"""
        return series.rolling(window=period).mean()

    def prepare_4h_data(self):
        """Prepare 4H data from 5M data for slope calculations"""
        # Resample 5M data to 4H (assuming 'time' column exists and is datetime)
        df_4h = self.df.set_index('time').resample('4H').agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'tick_volume': 'sum'
        }).dropna()

        # Calculate ATR on 4H data
        df_4h['atr'] = self.calculate_atr(df_4h.reset_index(), self.atr_period).values

        return df_4h

    def prepare_data(self):
        """Prepare data with indicators"""
        # Calculate ATR
        self.df['atr'] = self.calculate_atr(self.df, self.atr_period)

        # Calculate SMAs (simulating 4H on 5M data: multiply periods by 48)
        self.df['sma_1'] = self.calculate_ema(self.df['close'], 9 * 48)
        self.df['sma_2'] = self.calculate_ema(self.df['close'], 25 * 48)
        self.df['sma_3'] = self.calculate_ema(self.df['close'], 50 * 48)

        # Calculate candle range
        self.df['candle_range'] = abs(self.df['close'] - self.df['open'])

        # Calculate distance vs SMA1
        self.df['distance_vs_sma1'] = self.df['close'] - self.df['sma_1']

        # Calculate std of distance
        self.df['std_dist_sma1'] = self.df['distance_vs_sma1'].rolling(window=100).std()
        self.df['ma_distance_ratio'] = (self.df['distance_vs_sma1'] + self.df['candle_range']) / self.df['std_dist_sma1']

        # Identify signals
        self.df['atr_ratio'] = self.df['candle_range'] / self.df['atr']
        self.df['is_bullish'] = self.df['close'] > self.df['open']

        # Use dynamic ATR multiplier range
        self.df['meets_atr_threshold'] = (
            (self.df['atr_ratio'] >= self.atr_multiplier_min) &
            (self.df['atr_ratio'] <= self.atr_multiplier_max)
            &(self.df['tick_volume']>300)
        )

        # SMA conditions (matching signal_analyzer.py)
        self.df['long_ema_condition'] = (
            (self.df['open'] > self.df['sma_1']) &
            (self.df['close'] > self.df['sma_1']) &
            (self.df['open'].shift(1) > self.df['sma_1'].shift(1)) &
            (self.df['close'].shift(1) > self.df['sma_1'].shift(1)) &
            (self.df['open'].shift(2) > self.df['sma_1'].shift(2)) &
            (self.df['close'].shift(2) > self.df['sma_1'].shift(2))
        )

        self.df['short_ema_condition'] = (
            (self.df['open'] < self.df['sma_1']) &
            (self.df['close'] < self.df['sma_1']) &
            (self.df['open'].shift(1) < self.df['sma_1'].shift(1)) &
            (self.df['close'].shift(1) < self.df['sma_1'].shift(1)) &
            (self.df['open'].shift(2) < self.df['sma_1'].shift(2)) &
            (self.df['close'].shift(2) < self.df['sma_1'].shift(2))
        )

        # Distance filter (avoid extreme volatility) - use dynamic max_sma_distance_std
        self.df['distance_filter'] = self.df['ma_distance_ratio'].abs() <= self.max_sma_distance_std

        # Prepare 4H data for slope calculations
        self.df_4h = self.prepare_4h_data()

        #Volume condition: 1st percentile over last 3 days (866 5M bars)
        self.df['volume_1pct_threshold'] = self.df['tick_volume'].rolling(window=866).apply(
            lambda x: np.nanpercentile(x, 85), raw=True
        )

        return self.df


    def check_ema_condition(self, row: pd.Series, direction: str) -> bool:
        """Check EMA alignment"""
        #BTCUSD
        if direction == 0:
            return row['long_ema_condition']
        else:
            return row['short_ema_condition']
        #XAUUSD
        # ema9 = row['ema_9']
        # ema25 = row['ema_25']
        # ema50 = row['ema_50']
        # price = row['close']

        # if direction == 0:
        #     return ema9 > ema50 or price > ema25
        # else:  # short
        #     return ema9 < ema50 or price < ema25

    def _check_sma_condition(self, candle: pd.Series, direction: int) -> bool:
        """Check SMA alignment condition (matching signal_analyzer.py)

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

    def check_atr_slope_condition(self, current_time: pd.Timestamp) -> bool:
        """Check if ATR is reducing based on 4H slope (matching signal_analyzer.py)

        Args:
            current_time: Current candle timestamp

        Returns:
            True if ATR slope condition is met
        """
        # Get 4H candles up to current time
        df_4h_up_to_now = self.df_4h[self.df_4h.index <= current_time]

        if len(df_4h_up_to_now) < 6:
            return False

        # Get last 5 completed ATR values
        atr_values = df_4h_up_to_now['atr'].iloc[-6:-1].values

        if len(atr_values) < 5:
            return False

        # Calculate slope
        atr_slope = calculate_lsr_slope(atr_values, 5)

        # Normalize slope by average ATR
        avg_atr = np.mean(atr_values)
        slope_percentage = (atr_slope / avg_atr) * 100 if avg_atr != 0 else 0

        # ATR is reducing if slope percentage is below threshold
        return slope_percentage < self.atr_h4_slope_threshold

    def check_price_slope_condition(self, current_time: pd.Timestamp, direction: int) -> bool:
        """Check price slope condition (matching signal_analyzer.py)

        Args:
            current_time: Current candle timestamp
            direction: 0 for buy, 1 for sell

        Returns:
            True if price slope condition is met
        """
        # Get 4H candles up to current time
        df_4h_up_to_now = self.df_4h[self.df_4h.index <= current_time]

        if len(df_4h_up_to_now) < 36:
            return False

        # Calculate short and long slopes
        short_slope = calculate_lsr_slope(df_4h_up_to_now['close'].values, 9)
        long_slope = calculate_lsr_slope(df_4h_up_to_now['close'].values, 36)

        # Check slope condition based on direction
        if direction == 0:  # Buy
            return short_slope > long_slope
        else:  # Sell
            return short_slope < long_slope

    def calculate_stop_loss(self, entry_row: pd.Series, direction: str) -> float:
        """
        Calculate stop loss based on configured method

        Returns:
        --------
        float: Stop loss price
        """
        signal_open = entry_row['open']
        entry_price = entry_row['close']
        sma1 = entry_row['sma_1']
        atr = entry_row['atr']
        candle_range = entry_row['candle_range']

        if self.sl_method == 'ema9_distance':
            # Original method: distance from signal open to SMA1
            stop_range = abs(signal_open - sma1)
            
        elif self.sl_method == 'atr':
            # ATR-based stop loss - use atr_multiplier_sl
            stop_range = atr * self.atr_multiplier_sl
            
        elif self.sl_method == 'fixed_pct':
            # Fixed percentage from entry
            stop_range = entry_price * (self.atr_multiplier_sl / 100)
            
        elif self.sl_method == 'candle_range':
            # Signal candle range
            stop_range = candle_range * self.atr_multiplier_sl
            
        else:
            raise ValueError(f"Unknown sl_method: {self.sl_method}")
        
        # Calculate stop loss price based on direction
        if direction == 0:
            stop_loss = signal_open - stop_range
        else:
            stop_loss = signal_open + stop_range
            
        return stop_loss
    
    def run_backtest(self):
        """Run backtest with given parameters (matching signal_analyzer.py logic)"""

        self.prepare_data()
        self.trades = []

        capital = self.initial_capital
        equity_curve = [capital]

        i = self.atr_period + 1
        while i < len(self.df) - 1:
            row = self.df.iloc[i]
            volume_threshold = row['volume_1pct_threshold']
            # Check for signal
            if (row['meets_atr_threshold'] and
                # row['distance_filter'] and
                not pd.isna(row['atr']) and
                row['tick_volume'] > 1500):

                # Determine direction: 0 = buy (long), 1 = sell (short)
                direction = 0 if row['is_bullish'] else 1
                # direction_str = 'long' if direction == 0 else 'short'

                # Check ATR slope condition (consolidation filter)
                if not self.check_atr_slope_condition(row['time']):
                    i += 1
                    continue

                # Check price slope condition
                # if not self.check_price_slope_condition(row['time'], direction):
                #     i += 1
                #     continue

                # Check SMA condition: EMA condition OR SMA alignment condition
                # (matching signal_analyzer.py lines 192-199)
                ema_condition_met = (direction == 0 and row['long_ema_condition']) or \
                                   (direction == 1 and row['short_ema_condition'])
                sma_condition_met = self._check_sma_condition(row, direction)

                if ema_condition_met:
                # ema_condition_met or sma_condition_met:
                    # Execute trade
                    trade_result = self.execute_trade(i, direction)

                    if trade_result:
                        self.trades.append(trade_result)
                        capital += trade_result['pnl']
                        equity_curve.append(capital)

                        # Skip to exit bar
                        i = trade_result['exit_idx']

            i += 1

        self.equity_curve = equity_curve
        return self.analyze_results()
    
    def execute_trade(self, entry_idx: int, direction: int) -> Optional[Dict]:
        """Execute a single trade with partial take profits"""
        entry_row = self.df.iloc[entry_idx]
        entry_price = entry_row['close']
        
        # Calculate stop loss
        stop_loss = self.calculate_stop_loss(entry_row, direction)
        risk_distance = abs(entry_price - stop_loss)
        
        # Calculate position size based on risk
        position_size = self.risk_per_trade / risk_distance
        candle_range = entry_row['candle_range']
        
            # Calculate take profit levels (using dynamic tp_multipliers)
        if direction == 0:
            tp1 = entry_price + (candle_range * self.tp1_multiplier)
            tp2 = entry_price + (candle_range * self.tp2_multiplier)
            tp3 = entry_price + (candle_range * self.tp3_multiplier)
            tp4 = entry_price + (candle_range * self.tp4_multiplier)
        else:
            tp1 = entry_price - (candle_range * self.tp1_multiplier)
            tp2 = entry_price - (candle_range * self.tp2_multiplier)
            tp3 = entry_price - (candle_range * self.tp3_multiplier)
            tp4 = entry_price - (candle_range * self.tp4_multiplier)        # Track trade execution
        remaining_size = position_size
        realized_pnl = 0
        tp1_hit = False
        tp2_hit = False
        tp3_hit = False
        tp4_hit = False
        current_sl = stop_loss
        
        max_favorable = 0
        max_adverse = 0
        
        # Look forward to find exit
        for j in range(entry_idx + 1, len(self.df)):
            bar = self.df.iloc[j]
            
            if direction == 0:
                adverse = min(0, bar['low'] - entry_price)
                favorable = max(0, bar['high'] - entry_price)
                
                # Check stop loss
                if bar['low'] <= current_sl:
                    realized_pnl += (current_sl - entry_price) * remaining_size
                    return {
                        'entry_idx': entry_idx,
                        'exit_idx': j,
                        'entry_time': entry_row['time'],
                        'exit_time': bar['time'],
                        'direction': direction,
                        'entry_price': entry_price,
                        'exit_price': current_sl,
                        'stop_loss': stop_loss,
                        'position_size': position_size,
                        'pnl': realized_pnl,
                        'return_pct': (realized_pnl / self.risk_per_trade) * 100,
                        'bars_held': j - entry_idx,
                        'exit_reason': 'stop_loss',
                        'tp_level': 'tp1' if not tp1_hit else ('tp2' if not tp2_hit else 'tp3'),
                        'mfe': max_favorable,
                        'mae': max_adverse,
                        'atr_ratio': entry_row['atr_ratio']
                    }
                
                # Check TP levels
                if not tp1_hit and bar['high'] >= tp1:
                    close_size = remaining_size / 2
                    realized_pnl += (tp1 - entry_price) * close_size
                    remaining_size -= close_size
                    current_sl = entry_price
                    tp1_hit = True
                
                elif tp1_hit and not tp2_hit and bar['high'] >= tp2:
                    close_size = remaining_size / 2
                    realized_pnl += (tp2 - entry_price) * close_size
                    remaining_size -= close_size
                    current_sl = tp1
                    tp2_hit = True
                
                elif tp2_hit and not tp3_hit and bar['high'] >= tp3:
                    close_size = remaining_size / 2
                    realized_pnl += (tp3 - entry_price) * close_size
                    remaining_size -= close_size 
                    current_sl = tp2
                    tp3_hit = True

                elif tp3_hit and not tp4_hit and bar['high'] >= tp4:
                    realized_pnl += (tp4 - entry_price) * remaining_size
                    return {
                        'entry_idx': entry_idx,
                        'exit_idx': j,
                        'entry_time': entry_row['time'],
                        'exit_time': bar['time'],
                        'direction': direction,
                        'entry_price': entry_price,
                        'exit_price': tp4,
                        'stop_loss': stop_loss,
                        'position_size': position_size,
                        'pnl': realized_pnl,
                        'return_pct': (realized_pnl / self.risk_per_trade) * 100,
                        'bars_held': j - entry_idx,
                        'exit_reason': 'tp4',
                        'tp_level': 'tp4',
                        'mfe': max_favorable,
                        'mae': max_adverse,
                        'atr_ratio': entry_row['atr_ratio']
                    }
            
            else:  # short
                adverse = max(0, bar['high'] - entry_price)
                favorable = min(0, bar['low'] - entry_price)
                
                # Check stop loss
                if bar['high'] >= current_sl:
                    realized_pnl += (entry_price - current_sl) * remaining_size
                    return {
                        'entry_idx': entry_idx,
                        'exit_idx': j,
                        'entry_time': entry_row['time'],
                        'exit_time': bar['time'],
                        'direction': direction,
                        'entry_price': entry_price,
                        'exit_price': current_sl,
                        'stop_loss': stop_loss,
                        'position_size': position_size,
                        'pnl': realized_pnl,
                        'return_pct': (realized_pnl / self.risk_per_trade) * 100,
                        'bars_held': j - entry_idx,
                        'exit_reason': 'stop_loss',
                        'tp_level': 'tp1' if not tp1_hit else ('tp2' if not tp2_hit else 'tp3'),
                        'mfe': abs(max_favorable),
                        'mae': abs(max_adverse),
                        'atr_ratio': entry_row['atr_ratio']
                    }
                
                # Check TP levels
                if not tp1_hit and bar['low'] <= tp1:
                    close_size = remaining_size / 2
                    realized_pnl += (entry_price - tp1) * close_size
                    remaining_size -= close_size
                    current_sl = entry_price
                    tp1_hit = True
                
                elif tp1_hit and not tp2_hit and bar['low'] <= tp2:
                    close_size = remaining_size / 2
                    realized_pnl += (entry_price - tp2) * close_size
                    remaining_size -= close_size
                    current_sl = tp1 
                    tp2_hit = True
                
                elif tp2_hit and not tp3_hit and bar['low'] <= tp3:
                    close_size = remaining_size / 2
                    realized_pnl += (entry_price - tp3) * close_size
                    remaining_size -= close_size
                    current_sl = tp2
                    tp3_hit = True

                elif tp3_hit and not tp4_hit and bar['low'] <= tp4:
                    realized_pnl += (entry_price - tp4) * remaining_size
                    return {
                        'entry_idx': entry_idx,
                        'exit_idx': j,
                        'entry_time': entry_row['time'],
                        'exit_time': bar['time'],
                        'direction': direction,
                        'entry_price': entry_price,
                        'exit_price': tp4,
                        'stop_loss': stop_loss,
                        'position_size': position_size,
                        'pnl': realized_pnl,
                        'return_pct': (realized_pnl / self.risk_per_trade) * 100,
                        'bars_held': j - entry_idx,
                        'exit_reason': 'tp4',
                        'tp_level': 'tp4',
                        'mfe': abs(max_favorable),
                        'mae': abs(max_adverse),
                        'atr_ratio': entry_row['atr_ratio']
                    }
            
            # Update MAE/MFE
            max_adverse = min(max_adverse, adverse) if direction == 0 else max(max_adverse, adverse)
            max_favorable = max(max_favorable, favorable) if direction == 0 else min(max_favorable, favorable)
        
        return None  # Trade didn't complete
    
    def analyze_results(self) -> Dict:
        """Analyze backtest results"""
        if not self.trades:
            return {
                'symbol': self.symbol,
                'total_trades': 0,
                'final_capital': self.initial_capital,
                'total_return': 0,
                'win_rate': 0,
                'profit_factor': 0,
                'sharpe_ratio': 0,
                'max_drawdown': 0
            }
        
        trades_df = pd.DataFrame(self.trades)

        # Basic metrics
        total_trades = len(trades_df)
        winning_trades = trades_df[trades_df['pnl'] > 0]
        losing_trades = trades_df[trades_df['pnl'] < 0]
        
        win_rate = len(winning_trades) / total_trades if total_trades > 0 else 0
        
        total_profit = winning_trades['pnl'].sum() if len(winning_trades) > 0 else 0
        total_loss = abs(losing_trades['pnl'].sum()) if len(losing_trades) > 0 else 0
        profit_factor = total_profit / total_loss if total_loss > 0 else np.inf
        
        # Returns
        final_capital = self.equity_curve[-1]
        total_return = ((final_capital - self.initial_capital) / self.initial_capital) * 100
        
        # Calculate equity-based returns for Sharpe
        equity_series = pd.Series(self.equity_curve)
        returns = equity_series.pct_change().dropna()
        sharpe_ratio = (returns.mean() / returns.std() * np.sqrt(252)) if returns.std() > 0 else 0
        
        # Maximum drawdown
        peak = equity_series.expanding().max()
        drawdown = (equity_series - peak) / peak
        max_drawdown = drawdown.min() * 100
        
        # Average metrics
        avg_win = winning_trades['pnl'].mean() if len(winning_trades) > 0 else 0
        avg_loss = losing_trades['pnl'].mean() if len(losing_trades) > 0 else 0
        avg_bars_held = trades_df['bars_held'].mean()
        
        return {
            'symbol': self.symbol,
            'total_trades': total_trades,
            'winning_trades': len(winning_trades) if winning_trades is not None else 0,
            'losing_trades': len(losing_trades) if losing_trades is not None else 0,
            'win_rate': win_rate * 100,
            'profit_factor': profit_factor,
            'total_profit': total_profit,
            'total_loss': total_loss,
            'net_profit': total_profit - total_loss,
            'final_capital': final_capital,
            'total_return': total_return,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'sharpe_ratio': sharpe_ratio,
            'max_drawdown': max_drawdown,
            'avg_bars_held': avg_bars_held,
            'trades_df': trades_df
        }