"""
STATN - Stationarity Test Program
Direct Python translation of Timothy Masters' STATN.CPP program
from "Testing and Tuning Market Trading Systems" (Apress, 2018)
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from typing import Tuple, Dict
import argparse


NGAPS = 11  # Number of gap bins in analysis


def find_slope(lookback: int, x: np.ndarray, position: int) -> float:
    """
    Compute linear regression slope (trend indicator).
    Direct translation of Masters' find_slope() function.
    
    Parameters:
    -----------
    lookback : int
        Window length for computing slope
    x : np.ndarray
        Array of log prices
    position : int
        Current position in array (pointing to most recent price)
    
    Returns:
    --------
    float : Slope value
    """
    pptr_start = position - lookback + 1
    slope = 0.0
    denom = 0.0
    
    for i in range(lookback):
        coef = i - 0.5 * (lookback - 1)
        denom += coef * coef
        slope += coef * x[pptr_start + i]
    
    return slope / denom


def atr(lookback: int, high: np.ndarray, low: np.ndarray, 
        close: np.ndarray, position: int) -> float:
    """
    Compute Average True Range (volatility indicator).
    Direct translation of Masters' atr() function.
    
    Parameters:
    -----------
    lookback : int
        Window length for ATR
    high, low, close : np.ndarray
        Price arrays
    position : int
        Current position (pointing to most recent bar)
    
    Returns:
    --------
    float : ATR value
    """
    start = position - lookback + 1
    sum_tr = 0.0
    
    for i in range(lookback):
        bar = start + i
        
        # True Range = max of (high-low, |high-prev_close|, |low-prev_close|)
        range1 = high[bar] - low[bar]
        
        if i > 0:  # Can compare to previous close
            prev_close = close[bar - 1]
            range2 = abs(high[bar] - prev_close)
            range3 = abs(low[bar] - prev_close)
            true_range = max(range1, range2, range3)
        else:
            true_range = range1
        
        sum_tr += true_range
    
    return sum_tr / lookback


def compute_gaps(x: np.ndarray, thresh: float, gap_size: list) -> np.ndarray:
    """
    Compute gap distribution (regime persistence analysis).
    Direct translation of Masters' compute_gaps() function.
    
    Parameters:
    -----------
    x : np.ndarray
        Indicator values
    thresh : float
        Threshold for above/below classification
    gap_size : list
        Gap bin boundaries [1, 2, 4, 8, 16, 32, 64, 128, 256, 512]
    
    Returns:
    --------
    np.ndarray : Gap counts for each bin
    """
    n = len(x)
    gap_count = np.zeros(NGAPS, dtype=int)
    
    if n == 0:
        return gap_count
    
    # Initialize first state
    above_below = 1 if x[0] >= thresh else 0
    count = 1
    
    for i in range(1, n + 1):
        # Determine new state
        if i == n:
            # Force a transition at end to count final gap
            new_above_below = 1 - above_below
        else:
            new_above_below = 1 if x[i] >= thresh else 0
        
        if new_above_below == above_below:
            count += 1
        else:
            # Gap ended, assign to bin
            for j in range(NGAPS - 1):
                if count <= gap_size[j]:
                    break
            gap_count[j] += 1
            count = 1
            above_below = new_above_below
    
    return gap_count


class STATN:
    """
    STATN - Stationarity Test Program
    Faithful Python translation of Timothy Masters' C++ implementation
    """
    
    def __init__(self, lookback: int, fractile: float, version: int):
        """
        Initialize STATN program.
        
        Parameters:
        -----------
        lookback : int
            Indicator lookback period (minimum 2)
        fractile : float
            Fractile for threshold (e.g., 0.5 for median)
        version : int
            Indicator version:
            0 = Simple indicator
            1 = Difference between adjacent periods  
            2+ = Difference between short and long periods
        """
        if lookback < 2:
            raise ValueError("Lookback must be at least 2")
        if fractile <= 0 or fractile >= 1:
            raise ValueError("Fractile must be between 0 and 1")
        if version < 0:
            raise ValueError("Version must be non-negative")
        
        self.lookback = lookback
        self.fractile = fractile
        self.version = version
        
        # Calculate full lookback requirement based on version
        if version == 0:
            self.full_lookback = lookback
        elif version == 1:
            self.full_lookback = 2 * lookback
        else:
            self.full_lookback = version * lookback
        
        # Gap bin sizes (powers of 2)
        self.gap_size = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512]
        
        # Results storage
        self.nprices = 0
        self.nind = 0
        self.log_close = None
        self.log_high = None
        self.log_low = None
        self.trend = None
        self.volatility = None
        self.trend_quantile = None
        self.volatility_quantile = None
        self.trend_gaps = None
        self.volatility_gaps = None
        
    def load_data(self, df: pd.DataFrame) -> None:
        """
        Load OHLC price data.
        
        Parameters:
        -----------
        df : pd.DataFrame
            DataFrame with columns: ['open', 'high', 'low', 'close']
        """
        required_cols = ['open', 'high', 'low', 'close']
        if not all(col in df.columns for col in required_cols):
            raise ValueError(f"DataFrame must contain: {required_cols}")
        
        self.nprices = len(df)
        
        # Convert to log prices (Masters always uses log prices)
        self.log_close = np.log(df['close'].values)
        self.log_high = np.log(df['high'].values)
        self.log_low = np.log(df['low'].values)
        
        # Number of valid indicator values
        self.nind = self.nprices - self.full_lookback + 1
        
        if self.nind <= 0:
            raise ValueError(
                f"Insufficient data: need at least {self.full_lookback} bars, "
                f"got {self.nprices}"
            )
        
        print(f"Loaded {self.nprices} price bars")
        print(f"Full lookback requirement: {self.full_lookback} bars")
        print(f"Valid indicator values: {self.nind}")
        
    def compute_indicators(self) -> None:
        """
        Compute trend and volatility indicators exactly as Masters does.
        """
        if self.log_close is None:
            raise ValueError("Must load data first")
        
        self.trend = np.zeros(self.nind)
        self.volatility = np.zeros(self.nind)
        
        trend_min = float('inf')
        trend_max = float('-inf')
        volatility_min = float('inf')
        volatility_max = float('-inf')
        
        print(f"\nComputing indicators (version {self.version})...")
        
        for i in range(self.nind):
            k = self.full_lookback - 1 + i
            
            # Compute TREND indicator
            if self.version == 0:
                # Simple slope
                self.trend[i] = find_slope(self.lookback, self.log_close, k)
            elif self.version == 1:
                # Slope acceleration (current - previous period)
                current_slope = find_slope(self.lookback, self.log_close, k)
                previous_slope = find_slope(self.lookback, self.log_close, 
                                           k - self.lookback)
                self.trend[i] = current_slope - previous_slope
            else:
                # Relative trend (short - long)
                short_slope = find_slope(self.lookback, self.log_close, k)
                long_slope = find_slope(self.full_lookback, self.log_close, k)
                self.trend[i] = short_slope - long_slope
            
            # Track min/max
            if self.trend[i] < trend_min:
                trend_min = self.trend[i]
            if self.trend[i] > trend_max:
                trend_max = self.trend[i]
            
            # Compute VOLATILITY indicator (ATR-based)
            if self.version == 0:
                # Simple ATR
                self.volatility[i] = atr(self.lookback, self.log_high, 
                                        self.log_low, self.log_close, k)
            elif self.version == 1:
                # ATR change (current - previous period)
                current_atr = atr(self.lookback, self.log_high, 
                                 self.log_low, self.log_close, k)
                previous_atr = atr(self.lookback, self.log_high, 
                                  self.log_low, self.log_close, 
                                  k - self.lookback)
                self.volatility[i] = current_atr - previous_atr
            else:
                # Relative volatility (short - long)
                short_atr = atr(self.lookback, self.log_high, 
                               self.log_low, self.log_close, k)
                long_atr = atr(self.full_lookback, self.log_high, 
                              self.log_low, self.log_close, k)
                self.volatility[i] = short_atr - long_atr
            
            # Track min/max
            if self.volatility[i] < volatility_min:
                volatility_min = self.volatility[i]
            if self.volatility[i] > volatility_max:
                volatility_max = self.volatility[i]
        
        print(f"  Trend range: [{trend_min:.6f}, {trend_max:.6f}]")
        print(f"  Volatility range: [{volatility_min:.6f}, {volatility_max:.6f}]")
        
    def compute_thresholds(self) -> None:
        """
        Compute fractile thresholds exactly as Masters does.
        Uses empirical quantile method.
        """
        if self.trend is None:
            raise ValueError("Must compute indicators first")
        
        print(f"\nComputing {self.fractile} fractile thresholds...")
        
        # Sort arrays for quantile calculation
        trend_sorted = np.sort(self.trend)
        volatility_sorted = np.sort(self.volatility)
        
        # Masters' quantile formula: k = (fractile * (n+1)) - 1
        k = int(self.fractile * (self.nind + 1)) - 1
        if k < 0:
            k = 0
        if k >= self.nind:
            k = self.nind - 1
        
        self.trend_quantile = trend_sorted[k]
        self.volatility_quantile = volatility_sorted[k]
        
        print(f"  Trend threshold: {self.trend_quantile:.6f}")
        print(f"  Volatility threshold: {self.volatility_quantile:.6f}")
        
    def compute_gap_analysis(self) -> None:
        """
        Perform gap analysis exactly as Masters does.
        """
        if self.trend_quantile is None:
            raise ValueError("Must compute thresholds first")
        
        print("\nPerforming gap analysis...")
        
        self.trend_gaps = compute_gaps(self.trend, self.trend_quantile, 
                                       self.gap_size)
        self.volatility_gaps = compute_gaps(self.volatility, 
                                            self.volatility_quantile, 
                                            self.gap_size)
        
        print("  ✓ Gap distributions computed")
        
    def print_results(self) -> None:
        """
        Print results in Masters' format.
        """
        if self.trend_gaps is None:
            raise ValueError("Must run full analysis first")
        
        print("\n" + "="*70)
        print("STATN RESULTS")
        print("="*70)
        
        print(f"\nParameters:")
        print(f"  Lookback: {self.lookback}")
        print(f"  Fractile: {self.fractile}")
        print(f"  Version: {self.version}")
        print(f"  Full lookback: {self.full_lookback}")
        
        print(f"\nData:")
        print(f"  Price bars: {self.nprices}")
        print(f"  Indicator values: {self.nind}")
        
        print(f"\nTrend Indicator:")
        print(f"  Minimum: {np.min(self.trend):.6f}")
        print(f"  Maximum: {np.max(self.trend):.6f}")
        print(f"  Threshold ({self.fractile} fractile): {self.trend_quantile:.6f}")
        
        print(f"\nTrend Gap Distribution:")
        total_trend_gaps = np.sum(self.trend_gaps)
        for i in range(NGAPS):
            if i < NGAPS - 1:
                print(f"  <={self.gap_size[i]:4d}: {self.trend_gaps[i]:6d} "
                      f"({100.0 * self.trend_gaps[i] / total_trend_gaps:5.1f}%)")
            else:
                print(f"  >{self.gap_size[-1]:4d}: {self.trend_gaps[i]:6d} "
                      f"({100.0 * self.trend_gaps[i] / total_trend_gaps:5.1f}%)")
        
        print(f"\nVolatility Indicator:")
        print(f"  Minimum: {np.min(self.volatility):.6f}")
        print(f"  Maximum: {np.max(self.volatility):.6f}")
        print(f"  Threshold ({self.fractile} fractile): {self.volatility_quantile:.6f}")
        
        print(f"\nVolatility Gap Distribution:")
        total_vol_gaps = np.sum(self.volatility_gaps)
        for i in range(NGAPS):
            if i < NGAPS - 1:
                print(f"  <={self.gap_size[i]:4d}: {self.volatility_gaps[i]:6d} "
                      f"({100.0 * self.volatility_gaps[i] / total_vol_gaps:5.1f}%)")
            else:
                print(f"  >{self.gap_size[-1]:4d}: {self.volatility_gaps[i]:6d} "
                      f"({100.0 * self.volatility_gaps[i] / total_vol_gaps:5.1f}%)")
        
        print("\n" + "="*70 + "\n")
        
    def run_analysis(self) -> None:
        """
        Run complete STATN analysis.
        """
        self.compute_indicators()
        self.compute_thresholds()
        self.compute_gap_analysis()
        self.print_results()
        
    def plot_results(self, figsize=(14, 10)):
        """
        Visualize STATN results.
        """
        if self.trend_gaps is None:
            raise ValueError("Must run analysis first")
        
        fig, axes = plt.subplots(2, 2, figsize=figsize)
        
        # Plot 1: Trend indicator time series
        ax = axes[0, 0]
        ax.plot(self.trend, linewidth=0.5, label='Trend')
        ax.axhline(self.trend_quantile, color='r', linestyle='--', 
                  label=f'{self.fractile} fractile')
        ax.axhline(0, color='k', linestyle='-', linewidth=0.5, alpha=0.3)
        ax.set_title(f'Trend Indicator (Version {self.version})', fontweight='bold')
        ax.set_xlabel('Bar')
        ax.set_ylabel('Trend Value')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        # Plot 2: Trend gap distribution
        ax = axes[0, 1]
        gap_labels = [f'<={s}' for s in self.gap_size] + [f'>{self.gap_size[-1]}']
        x_pos = np.arange(NGAPS)
        bars = ax.bar(x_pos, self.trend_gaps, alpha=0.7)
        # Color code: green for short, yellow for medium, red for long
        for i, bar in enumerate(bars):
            if i < 3:
                bar.set_color('green')
            elif i < 7:
                bar.set_color('orange')
            else:
                bar.set_color('red')
        ax.set_xticks(x_pos)
        ax.set_xticklabels(gap_labels, rotation=45, ha='right')
        ax.set_title('Trend Gap Distribution', fontweight='bold')
        ax.set_ylabel('Count')
        ax.grid(True, alpha=0.3, axis='y')
        
        # Plot 3: Volatility indicator time series
        ax = axes[1, 0]
        ax.plot(self.volatility, linewidth=0.5, label='Volatility')
        ax.axhline(self.volatility_quantile, color='r', linestyle='--', 
                  label=f'{self.fractile} fractile')
        ax.axhline(0, color='k', linestyle='-', linewidth=0.5, alpha=0.3)
        ax.set_title(f'Volatility Indicator (Version {self.version})', fontweight='bold')
        ax.set_xlabel('Bar')
        ax.set_ylabel('Volatility Value')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        # Plot 4: Volatility gap distribution
        ax = axes[1, 1]
        bars = ax.bar(x_pos, self.volatility_gaps, alpha=0.7)
        for i, bar in enumerate(bars):
            if i < 3:
                bar.set_color('red')  # For volatility, short gaps = bad
            elif i < 7:
                bar.set_color('orange')
            else:
                bar.set_color('green')
        ax.set_xticks(x_pos)
        ax.set_xticklabels(gap_labels, rotation=45, ha='right')
        ax.set_title('Volatility Gap Distribution', fontweight='bold')
        ax.set_ylabel('Count')
        ax.grid(True, alpha=0.3, axis='y')
        
        plt.suptitle(f'STATN Analysis - Lookback: {self.lookback}, '
                    f'Fractile: {self.fractile}, Version: {self.version}',
                    fontsize=14, fontweight='bold')
        plt.tight_layout()
        return fig



