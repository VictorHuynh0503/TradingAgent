import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
import warnings
warnings.filterwarnings('ignore')

class Backtester:
    """Core backtesting engine with configurable stop loss and take profit levels"""
    
    def __init__(self, df: pd.DataFrame, 
                 symbol: str = 'BTCUSD',
                 initial_balance: float = 1000.0,
                 risk_amount: float = 80.0,
                 atr_period: int = 14,
                 atr_multiplier_sl: float = 3.0,
                 tp_multipliers: Tuple[float, float, float, float] = (1, 2, 3, 5),
                 atr_multiplier_min: float = 1.75,
                 atr_multiplier_max: float = 3,
                 max_sma_distance_std: float = 3.0,
                 sl_method: str = 'atr'):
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
    
    def prepare_data(self):
        """Prepare data with indicators"""
        # Calculate ATR
        self.df['atr'] = self.calculate_atr(self.df, self.atr_period)
        
        # Calculate EMAs (simulating 4H on 5M data: multiply periods by 48)
        self.df['ema_9'] = self.calculate_ema(self.df['close'], 9 * 48)
        self.df['ema_25'] = self.calculate_ema(self.df['close'], 25 * 48)
        self.df['ema_50'] = self.calculate_ema(self.df['close'], 50 * 48)
        
        # Calculate candle range
        self.df['candle_range'] = abs(self.df['close'] - self.df['open'])
        
        # Calculate distance vs EMA9
        self.df['distance_vs_ema9'] = self.df['close'] - self.df['ema_9']
        
        # Calculate std of distance
        self.df['std_dist_ema9'] = self.df['distance_vs_ema9'].rolling(window=100).std()
        self.df['ma_distance_ratio'] = (self.df['distance_vs_ema9'] + self.df['candle_range']) / self.df['std_dist_ema9']
        
        # Identify signals
        self.df['atr_ratio'] = self.df['candle_range'] / self.df['atr']
        self.df['is_bullish'] = self.df['close'] > self.df['open']
        
        # Use dynamic ATR multiplier range
        self.df['meets_atr_threshold'] = (
            (self.df['atr_ratio'] >= self.atr_multiplier_min) & 
            (self.df['atr_ratio'] <= self.atr_multiplier_max)
            &(self.df['tick_volume']>300)
        )
        
        # EMA conditions
        self.df['long_ema_condition'] = (
            (self.df['open'] > self.df['ema_9']) &
            (self.df['close'] > self.df['ema_9']) &
            (self.df['open'].shift(1) > self.df['ema_9'].shift(1)) &
            (self.df['close'].shift(1) > self.df['ema_9'].shift(1)) &
            (self.df['open'].shift(2) > self.df['ema_9'].shift(2)) &
            (self.df['close'].shift(2) > self.df['ema_9'].shift(2))
        )
        
        self.df['short_ema_condition'] = (
            (self.df['open'] < self.df['ema_9']) &
            (self.df['close'] < self.df['ema_9']) &
            (self.df['open'].shift(1) < self.df['ema_9'].shift(1)) &
            (self.df['close'].shift(1) < self.df['ema_9'].shift(1)) &
            (self.df['open'].shift(2) < self.df['ema_9'].shift(2)) &
            (self.df['close'].shift(2) < self.df['ema_9'].shift(2))
        )
        
        # Distance filter (avoid extreme volatility) - use dynamic max_sma_distance_std
        self.df['distance_filter'] = self.df['ma_distance_ratio'].abs() <= self.max_sma_distance_std
        
        return self.df


    def check_ema_condition(self, row: pd.Series, direction: str) -> bool:
        """Check EMA alignment"""
        #BTCUSD
        if direction == 'long':
            return row['long_ema_condition']
        else:
            return row['short_ema_condition']
        #XAUUSD
        # ema9 = row['ema_9']
        # ema25 = row['ema_25']
        # ema50 = row['ema_50']
        # price = row['close']
        
        # if direction == 'long':
        #     return ema9 > ema50 or price > ema25
        # else:  # short
        #     return ema9 < ema50 or price < ema25
    
    def calculate_stop_loss(self, entry_row: pd.Series, direction: str) -> float:
        """
        Calculate stop loss based on configured method
        
        Returns:
        --------
        float: Stop loss price
        """
        signal_open = entry_row['open']
        entry_price = entry_row['close']
        ema9 = entry_row['ema_9']
        atr = entry_row['atr']
        candle_range = entry_row['candle_range']
        
        if self.sl_method == 'ema9_distance':
            # Original method: distance from signal open to EMA9
            stop_range = abs(signal_open - ema9)
            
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
        if direction == 'long':
            stop_loss = signal_open - stop_range
        else:
            stop_loss = signal_open + stop_range
            
        return stop_loss
    
    def run_backtest(self):
        """Run backtest with given parameters"""
            
        self.prepare_data()
        self.trades = []
        
        capital = self.initial_capital
        equity_curve = [capital]
        
        i = self.atr_period + 1
        while i < len(self.df) - 1:
            row = self.df.iloc[i]
            
            # Check for signal
            if (row['meets_atr_threshold'] and 
                row['distance_filter'] and 
                not pd.isna(row['atr'])):
                
                direction = 'long' if row['is_bullish'] else 'short'
                
                if self.check_ema_condition(row, direction):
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
    
    def execute_trade(self, entry_idx: int, direction: str) -> Optional[Dict]:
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
        if direction == 'long':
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
            
            if direction == 'long':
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
            max_adverse = min(max_adverse, adverse) if direction == 'long' else max(max_adverse, adverse)
            max_favorable = max(max_favorable, favorable) if direction == 'long' else min(max_favorable, favorable)
        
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