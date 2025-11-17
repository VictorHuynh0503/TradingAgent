"""
Complete Trading System STATN Analysis
Tests your specific entry conditions for stationarity
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from typing import Dict, Tuple
import seaborn as sns


class TradingSystemSTATN:
    """
    Apply Masters' STATN to your complete trading system:
    - Entry: Candle range > 1.75×ATR(14) AND price vs MA(432)
    - Tests each component + combined signal
    """
    
    def __init__(
        self,
        atr_period: int = 14,
        atr_multiplier: float = 1.75,
        ma_period: int = 432,
        fractile: float = 0.5
    ):
        self.atr_period = atr_period
        self.atr_multiplier = atr_multiplier
        self.ma_period = ma_period
        self.fractile = fractile
        
        self.gap_bins = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512]
        self.n_gaps = 11
        
        self.df = None
        self.results = None
        
    def load_data(self, df: pd.DataFrame):
        """Load OHLC data"""
        required = ['open', 'high', 'low', 'close']
        if not all(col in df.columns for col in required):
            raise ValueError(f"Need columns: {required}")
        
        self.df = df.copy()
        print(f"✓ Loaded {len(df)} bars")
        print(f"  Date range: {df.index[0]} to {df.index[-1]}")
    
    # ==================== MASTERS' CORE FUNCTIONS ====================
    
    def atr(self, lookback: int, high: np.ndarray, low: np.ndarray, 
            close: np.ndarray, position: int) -> float:
        """ATR calculation (Masters' method)"""
        start = position - lookback + 1
        sum_tr = 0.0
        
        for i in range(lookback):
            bar = start + i
            range1 = high[bar] - low[bar]
            
            if i > 0:
                prev_close = close[bar - 1]
                range2 = abs(high[bar] - prev_close)
                range3 = abs(low[bar] - prev_close)
                true_range = max(range1, range2, range3)
            else:
                true_range = range1
            
            sum_tr += true_range
        
        return sum_tr / lookback
    
    def calculate_quantile(self, values: np.ndarray) -> float:
        """Quantile calculation (Masters' method)"""
        sorted_vals = np.sort(values)
        n = len(sorted_vals)
        k = int(self.fractile * (n + 1)) - 1
        k = max(0, min(k, n - 1))
        return sorted_vals[k]
    
    def compute_gaps(self, x: np.ndarray, thresh: float) -> np.ndarray:
        """Gap distribution (Masters' method)"""
        n = len(x)
        gap_count = np.zeros(self.n_gaps, dtype=int)
        
        if n == 0:
            return gap_count
        
        above_below = 1 if x[0] >= thresh else 0
        count = 1
        
        for i in range(1, n + 1):
            if i == n:
                new_above_below = 1 - above_below
            else:
                new_above_below = 1 if x[i] >= thresh else 0
            
            if new_above_below == above_below:
                count += 1
            else:
                for j in range(self.n_gaps - 1):
                    if count <= self.gap_bins[j]:
                        break
                gap_count[j] += 1
                count = 1
                above_below = new_above_below
        
        return gap_count
    
    # ==================== COMPONENT CALCULATIONS ====================
    
    def compute_atr_component(self) -> Tuple[np.ndarray, int]:
        """
        Compute ATR(14) values using Masters' method.
        Returns: (atr_values, start_index)
        """
        log_high = np.log(self.df['high'].values)
        log_low = np.log(self.df['low'].values)
        log_close = np.log(self.df['close'].values)
        
        n_prices = len(log_close)
        start_idx = self.atr_period - 1
        n_valid = n_prices - start_idx
        
        atr_values = np.zeros(n_valid)
        
        for i in range(n_valid):
            current_bar = start_idx + i
            atr_values[i] = self.atr(
                self.atr_period, log_high, log_low, log_close, current_bar
            )
        
        return atr_values, start_idx
    
    def compute_ma_component(self) -> Tuple[np.ndarray, np.ndarray, int]:
        """
        Compute MA(432) and price deviation using Masters' method.
        Returns: (ma_values, price_vs_ma, start_index)
        """
        log_close = np.log(self.df['close'].values)
        
        n_prices = len(log_close)
        ma_start = self.ma_period - 1
        n_valid = n_prices - ma_start
        
        ma_values = np.zeros(n_valid)
        price_vs_ma = np.zeros(n_valid)
        
        for i in range(n_valid):
            current_bar = ma_start + i
            ma_sum = 0.0
            
            for j in range(self.ma_period):
                bar = current_bar - self.ma_period + 1 + j
                ma_sum += log_close[bar]
            
            ma_values[i] = ma_sum / self.ma_period
            price_vs_ma[i] = log_close[current_bar] - ma_values[i]
        
        return ma_values, price_vs_ma, ma_start
    
    def create_entry_signals(self, atr_values: np.ndarray, atr_start: int,
                            ma_values: np.ndarray, price_vs_ma: np.ndarray, 
                            ma_start: int) -> Tuple[np.ndarray, pd.DataFrame]:
        """
        Create actual entry signals based on your trading rules.
        
        Returns:
        - signal_indicator: Composite indicator for STATN testing
        - signal_df: DataFrame with detailed signal information
        """
        log_close = np.log(self.df['close'].values)
        log_open = np.log(self.df['open'].values)
        
        # Align arrays
        offset = ma_start - atr_start
        n_indicators = len(ma_values)
        
        signal_indicator = np.zeros(n_indicators)
        signals_data = []
        
        for i in range(n_indicators):
            bar = ma_start + i
            atr_idx = offset + i
            
            # Get current values
            current_atr = atr_values[atr_idx]
            current_close = log_close[bar]
            current_open = log_open[bar]
            current_high = np.log(self.df['high'].values[bar])
            current_low = np.log(self.df['low'].values[bar])
            
            # Calculate candle range
            candle_range = abs(current_close - current_open)
            
            # Calculate ATR threshold
            atr_threshold = current_atr * self.atr_multiplier
            
            # Check entry conditions
            range_condition = candle_range > atr_threshold
            is_bullish = current_close > current_open
            above_ma = price_vs_ma[i] > 0
            
            # Determine signal
            signal_type = 0  # 0 = no signal
            signal_strength = 0.0
            
            if range_condition:
                if is_bullish and above_ma:
                    # Long signal
                    signal_type = 1
                    signal_strength = candle_range / atr_threshold
                elif not is_bullish and not above_ma:
                    # Short signal
                    signal_type = -1
                    signal_strength = -(candle_range / atr_threshold)
            
            signal_indicator[i] = signal_strength
            
            # Store detailed info
            signals_data.append({
                'bar': bar,
                'date': self.df.index[bar],
                'close': np.exp(current_close),
                'open': np.exp(current_open),
                'candle_range': candle_range,
                'atr': current_atr,
                'atr_threshold': atr_threshold,
                'range_exceeds_atr': range_condition,
                'is_bullish': is_bullish,
                'above_ma': above_ma,
                'signal_type': signal_type,
                'signal_strength': signal_strength
            })
        
        signal_df = pd.DataFrame(signals_data)
        
        return signal_indicator, signal_df
    
    # ==================== STATIONARITY ANALYSIS ====================
    
    def run_full_analysis(self) -> Dict:
        """
        Run complete STATN analysis on trading system.
        Tests all components and combined signal.
        """
        if self.df is None:
            raise ValueError("Load data first")
        
        print("\n" + "="*70)
        print("STATN ANALYSIS FOR YOUR TRADING SYSTEM")
        print("="*70)
        print(f"\nSystem Rules:")
        print(f"  Entry: Candle range > {self.atr_multiplier}×ATR({self.atr_period})")
        print(f"         AND price vs MA({self.ma_period})")
        print(f"  Long:  Bullish candle + close above MA")
        print(f"  Short: Bearish candle + close below MA")
        
        # Step 1: Compute ATR
        print(f"\n[1/4] Computing ATR({self.atr_period})...")
        atr_values, atr_start = self.compute_atr_component()
        print(f"  ✓ ATR range: [{np.min(atr_values):.6f}, {np.max(atr_values):.6f}]")
        
        # STATN test on ATR
        atr_threshold = self.calculate_quantile(atr_values)
        atr_gaps = self.compute_gaps(atr_values, atr_threshold)
        
        total_atr_gaps = np.sum(atr_gaps)
        short_atr_gaps = np.sum(atr_gaps[:3])
        long_atr_gaps = np.sum(atr_gaps[7:])
        
        atr_short_pct = (short_atr_gaps / total_atr_gaps * 100) if total_atr_gaps > 0 else 0
        atr_long_pct = (long_atr_gaps / total_atr_gaps * 100) if total_atr_gaps > 0 else 0
        
        print(f"  ATR Stationarity:")
        print(f"    Short gaps (≤4): {atr_short_pct:.1f}%")
        print(f"    Long gaps (≥128): {atr_long_pct:.1f}%")
        
        atr_stationary = atr_short_pct < 50 and atr_long_pct < 20
        print(f"    Status: {'✓ STATIONARY' if atr_stationary else '✗ NON-STATIONARY'}")
        
        # Step 2: Compute MA
        print(f"\n[2/4] Computing MA({self.ma_period})...")
        ma_values, price_vs_ma, ma_start = self.compute_ma_component()
        print(f"  ✓ Price vs MA range: [{np.min(price_vs_ma):.6f}, {np.max(price_vs_ma):.6f}]")
        
        # STATN test on MA deviation
        ma_threshold = self.calculate_quantile(price_vs_ma)
        ma_gaps = self.compute_gaps(price_vs_ma, ma_threshold)
        
        total_ma_gaps = np.sum(ma_gaps)
        short_ma_gaps = np.sum(ma_gaps[:3])
        long_ma_gaps = np.sum(ma_gaps[7:])
        
        ma_short_pct = (short_ma_gaps / total_ma_gaps * 100) if total_ma_gaps > 0 else 0
        ma_long_pct = (long_ma_gaps / total_ma_gaps * 100) if total_ma_gaps > 0 else 0
        
        print(f"  MA Stationarity:")
        print(f"    Short gaps (≤4): {ma_short_pct:.1f}%")
        print(f"    Long gaps (≥128): {ma_long_pct:.1f}%")
        
        ma_stationary = ma_short_pct < 40 and ma_long_pct < 20
        print(f"    Status: {'✓ STATIONARY' if ma_stationary else '✗ NON-STATIONARY'}")
        
        # Step 3: Create entry signals
        print(f"\n[3/4] Creating entry signals...")
        signal_indicator, signal_df = self.create_entry_signals(
            atr_values, atr_start, ma_values, price_vs_ma, ma_start
        )
        
        n_long = np.sum(signal_df['signal_type'] == 1)
        n_short = np.sum(signal_df['signal_type'] == -1)
        n_no_signal = np.sum(signal_df['signal_type'] == 0)
        total_bars = len(signal_df)
        
        print(f"  ✓ Signals generated:")
        print(f"    Long signals:  {n_long} ({n_long/total_bars*100:.2f}%)")
        print(f"    Short signals: {n_short} ({n_short/total_bars*100:.2f}%)")
        print(f"    No signal:     {n_no_signal} ({n_no_signal/total_bars*100:.2f}%)")
        print(f"    Total signal rate: {(n_long+n_short)/total_bars*100:.2f}%")
        
        # Step 4: STATN test on combined signal
        print(f"\n[4/4] Testing combined signal stationarity...")
        signal_threshold = self.calculate_quantile(signal_indicator)
        signal_gaps = self.compute_gaps(signal_indicator, signal_threshold)
        
        total_signal_gaps = np.sum(signal_gaps)
        short_signal_gaps = np.sum(signal_gaps[:3])
        long_signal_gaps = np.sum(signal_gaps[7:])
        
        signal_short_pct = (short_signal_gaps / total_signal_gaps * 100) if total_signal_gaps > 0 else 0
        signal_long_pct = (long_signal_gaps / total_signal_gaps * 100) if total_signal_gaps > 0 else 0
        
        print(f"  Combined Signal Stationarity:")
        print(f"    Short gaps (≤4): {signal_short_pct:.1f}%")
        print(f"    Long gaps (≥128): {signal_long_pct:.1f}%")
        
        signal_stationary = signal_short_pct < 50 and signal_long_pct < 20
        print(f"    Status: {'✓ STATIONARY' if signal_stationary else '✗ NON-STATIONARY'}")
        
        # Final verdict
        print("\n" + "="*70)
        print("FINAL VERDICT")
        print("="*70)
        
        overall_stationary = atr_stationary and ma_stationary and signal_stationary
        
        if overall_stationary:
            print("\n✅ SYSTEM IS STATIONARY")
            print("\nYou can proceed with:")
            print("  • Parameter optimization (ATR multiplier, MA period)")
            print("  • Walk-forward testing")
            print("  • Monte Carlo simulation")
            print("  • Live trading preparation")
        else:
            print("\n❌ SYSTEM HAS STATIONARITY ISSUES")
            print("\nProblems detected:")
            if not atr_stationary:
                print(f"  • ATR filter unstable (short: {atr_short_pct:.1f}%, long: {atr_long_pct:.1f}%)")
            if not ma_stationary:
                print(f"  • MA filter unstable (short: {ma_short_pct:.1f}%, long: {ma_long_pct:.1f}%)")
            if not signal_stationary:
                print(f"  • Combined signal unstable (short: {signal_short_pct:.1f}%, long: {signal_long_pct:.1f}%)")
            
            print("\nRecommendations:")
            if atr_short_pct > 50:
                print(f"  • Increase ATR period (try 20, 25, or 30)")
            if atr_long_pct > 20:
                print(f"  • ATR shows regime changes - consider adaptive ATR")
            if ma_long_pct > 20:
                print(f"  • MA period {self.ma_period} shows regime changes")
                print(f"    Try: 200, 250, 300, or 350")
            if signal_short_pct > 50:
                print(f"  • Combined signal too choppy - increase both periods")
        
        # Store results
        self.results = {
            'atr_values': atr_values,
            'atr_threshold': atr_threshold,
            'atr_gaps': atr_gaps,
            'atr_stationary': atr_stationary,
            'atr_short_pct': atr_short_pct,
            'atr_long_pct': atr_long_pct,
            
            'price_vs_ma': price_vs_ma,
            'ma_threshold': ma_threshold,
            'ma_gaps': ma_gaps,
            'ma_stationary': ma_stationary,
            'ma_short_pct': ma_short_pct,
            'ma_long_pct': ma_long_pct,
            
            'signal_indicator': signal_indicator,
            'signal_threshold': signal_threshold,
            'signal_gaps': signal_gaps,
            'signal_stationary': signal_stationary,
            'signal_short_pct': signal_short_pct,
            'signal_long_pct': signal_long_pct,
            
            'signal_df': signal_df,
            'n_long': n_long,
            'n_short': n_short,
            'overall_stationary': overall_stationary
        }
        
        return self.results
    
    # ==================== VISUALIZATION ====================
    
    def plot_results(self, figsize=(18, 14)):
        """Comprehensive visualization of STATN analysis"""
        if self.results is None:
            raise ValueError("Run analysis first")
        
        fig = plt.figure(figsize=figsize)
        gs = fig.add_gridspec(5, 3, hspace=0.4, wspace=0.3)
        
        results = self.results
        signal_df = results['signal_df']
        
        # Row 1: Price chart with signals
        ax1 = fig.add_subplot(gs[0, :])
        
        dates = signal_df['date']
        price = signal_df['close']
        
        ax1.plot(dates, price, linewidth=0.8, alpha=0.7, label='Price', color='black')
        
        # Mark long signals
        long_mask = signal_df['signal_type'] == 1
        ax1.scatter(dates[long_mask], price[long_mask], 
                   color='green', s=40, alpha=0.7, marker='^', 
                   label=f'Long ({results["n_long"]})', zorder=5)
        
        # Mark short signals
        short_mask = signal_df['signal_type'] == -1
        ax1.scatter(dates[short_mask], price[short_mask],
                   color='red', s=40, alpha=0.7, marker='v',
                   label=f'Short ({results["n_short"]})', zorder=5)
        
        ax1.set_title('Price Chart with Entry Signals', fontweight='bold', fontsize=12)
        ax1.set_ylabel('Price')
        ax1.legend(loc='best')
        ax1.grid(True, alpha=0.3)
        
        # Row 2: ATR component
        ax2 = fig.add_subplot(gs[1, 0])
        ax2.plot(results['atr_values'], linewidth=0.5, alpha=0.7)
        ax2.axhline(results['atr_threshold'], color='r', linestyle='--', 
                   label=f'Threshold ({self.fractile})')
        ax2.set_title(f'ATR({self.atr_period}) - {"✓" if results["atr_stationary"] else "✗"}',
                     fontweight='bold')
        ax2.set_ylabel('ATR Value')
        ax2.legend()
        ax2.grid(True, alpha=0.3)
        
        # ATR gap distribution
        ax3 = fig.add_subplot(gs[1, 1:])
        gap_labels = [f'≤{s}' for s in self.gap_bins] + [f'>{self.gap_bins[-1]}']
        x_pos = np.arange(self.n_gaps)
        bars = ax3.bar(x_pos, results['atr_gaps'], alpha=0.7)
        
        for i, bar in enumerate(bars):
            if i < 3:
                bar.set_color('red' if results['atr_short_pct'] > 50 else 'orange')
            elif i < 7:
                bar.set_color('orange')
            else:
                bar.set_color('red' if results['atr_long_pct'] > 20 else 'green')
        
        ax3.set_xticks(x_pos)
        ax3.set_xticklabels(gap_labels, rotation=45, ha='right')
        ax3.set_title(f'ATR Gap Distribution (Short: {results["atr_short_pct"]:.1f}%, Long: {results["atr_long_pct"]:.1f}%)',
                     fontweight='bold')
        ax3.set_ylabel('Count')
        ax3.grid(True, alpha=0.3, axis='y')
        
        # Row 3: MA component
        ax4 = fig.add_subplot(gs[2, 0])
        ax4.plot(results['price_vs_ma'], linewidth=0.5, alpha=0.7)
        ax4.axhline(results['ma_threshold'], color='r', linestyle='--',
                   label=f'Threshold ({self.fractile})')
        ax4.axhline(0, color='k', linestyle='-', linewidth=0.5, alpha=0.3)
        ax4.set_title(f'Price vs MA({self.ma_period}) - {"✓" if results["ma_stationary"] else "✗"}',
                     fontweight='bold')
        ax4.set_ylabel('Deviation (log)')
        ax4.legend()
        ax4.grid(True, alpha=0.3)
        
        # MA gap distribution
        ax5 = fig.add_subplot(gs[2, 1:])
        bars = ax5.bar(x_pos, results['ma_gaps'], alpha=0.7)
        
        for i, bar in enumerate(bars):
            if i < 3:
                bar.set_color('red' if results['ma_short_pct'] > 40 else 'orange')
            elif i < 7:
                bar.set_color('orange')
            else:
                bar.set_color('red' if results['ma_long_pct'] > 20 else 'green')
        
        ax5.set_xticks(x_pos)
        ax5.set_xticklabels(gap_labels, rotation=45, ha='right')
        ax5.set_title(f'MA Gap Distribution (Short: {results["ma_short_pct"]:.1f}%, Long: {results["ma_long_pct"]:.1f}%)',
                     fontweight='bold')
        ax5.set_ylabel('Count')
        ax5.grid(True, alpha=0.3, axis='y')
        
        # Row 4: Combined signal
        ax6 = fig.add_subplot(gs[3, 0])
        ax6.plot(results['signal_indicator'], linewidth=0.5, alpha=0.7)
        ax6.axhline(results['signal_threshold'], color='r', linestyle='--',
                   label=f'Threshold ({self.fractile})')
        ax6.axhline(0, color='k', linestyle='-', linewidth=0.5, alpha=0.3)
        ax6.fill_between(range(len(results['signal_indicator'])), 0, results['signal_indicator'],
                        where=results['signal_indicator']>0, alpha=0.3, color='green')
        ax6.fill_between(range(len(results['signal_indicator'])), 0, results['signal_indicator'],
                        where=results['signal_indicator']<0, alpha=0.3, color='red')
        ax6.set_title(f'Combined Signal - {"✓" if results["signal_stationary"] else "✗"}',
                     fontweight='bold')
        ax6.set_ylabel('Signal Strength')
        ax6.legend()
        ax6.grid(True, alpha=0.3)
        
        # Combined signal gap distribution
        ax7 = fig.add_subplot(gs[3, 1:])
        bars = ax7.bar(x_pos, results['signal_gaps'], alpha=0.7)
        
        for i, bar in enumerate(bars):
            if i < 3:
                bar.set_color('red' if results['signal_short_pct'] > 50 else 'orange')
            elif i < 7:
                bar.set_color('orange')
            else:
                bar.set_color('red' if results['signal_long_pct'] > 20 else 'green')
        
        ax7.set_xticks(x_pos)
        ax7.set_xticklabels(gap_labels, rotation=45, ha='right')
        ax7.set_title(f'Combined Signal Gap Distribution (Short: {results["signal_short_pct"]:.1f}%, Long: {results["signal_long_pct"]:.1f}%)',
                     fontweight='bold')
        ax7.set_ylabel('Count')
        ax7.grid(True, alpha=0.3, axis='y')
        
        # Row 5: Summary statistics
        ax8 = fig.add_subplot(gs[4, :])
        ax8.axis('off')
        
        total_bars = len(signal_df)
        signal_rate = (results['n_long'] + results['n_short']) / total_bars * 100
        
        status_symbol = "✅ PASS" if results['overall_stationary'] else "❌ FAIL"
        
        summary_text = f"""
STATIONARITY TEST SUMMARY

Overall Status: {status_symbol}

Components:
  ATR({self.atr_period}):          {"✓ Stationary" if results['atr_stationary'] else "✗ Non-stationary"} (Short: {results['atr_short_pct']:.1f}%, Long: {results['atr_long_pct']:.1f}%)
  MA({self.ma_period}):           {"✓ Stationary" if results['ma_stationary'] else "✗ Non-stationary"} (Short: {results['ma_short_pct']:.1f}%, Long: {results['ma_long_pct']:.1f}%)
  Combined Signal:     {"✓ Stationary" if results['signal_stationary'] else "✗ Non-stationary"} (Short: {results['signal_short_pct']:.1f}%, Long: {results['signal_long_pct']:.1f}%)

Signal Statistics:
  Total Bars:          {total_bars:,}
  Long Signals:        {results['n_long']:,} ({results['n_long']/total_bars*100:.2f}%)
  Short Signals:       {results['n_short']:,} ({results['n_short']/total_bars*100:.2f}%)
  Overall Signal Rate: {signal_rate:.2f}%

Masters' Criteria:
  Short gaps (≤4):     Must be < 50%  (choppy indicator)
  Long gaps (≥128):    Must be < 20%  (regime changes)
        """
        
        ax8.text(0.05, 0.5, summary_text, transform=ax8.transAxes,
                fontsize=10, verticalalignment='center', fontfamily='monospace',
                bbox=dict(boxstyle='round', facecolor='lightblue' if results['overall_stationary'] else 'lightcoral', alpha=0.3))
        
        plt.suptitle(f'Trading System STATN Analysis: Candle > {self.atr_multiplier}×ATR({self.atr_period}) + MA({self.ma_period})',
                    fontsize=14, fontweight='bold')
        
        return fig
    
    def export_signals(self, filename: str = 'trading_signals.csv'):
        """Export signal DataFrame to CSV"""
        if self.results is None:
            raise ValueError("Run analysis first")
        
        self.results['signal_df'].to_csv(filename, index=False)
        print(f"✓ Signals exported to {filename}")



    