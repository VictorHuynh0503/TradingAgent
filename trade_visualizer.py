import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
import numpy as np
from datetime import datetime


class CandlestickPlotter:
    """
    A class to plot OHLC candlestick charts with trade execution markers using matplotlib.
    
    Attributes:
        ohlc_df (pd.DataFrame): DataFrame containing OHLC data
        trades_df (pd.DataFrame): DataFrame containing trade execution data
    """
    
    def __init__(self, ohlc_df, trades_df=None):
        """
        Initialize the plotter with OHLC and optional trades data.
        
        Args:
            ohlc_df (pd.DataFrame): DataFrame with columns: time, open, high, low, close
            trades_df (pd.DataFrame): Optional DataFrame with trade data
        """
        self.ohlc_df = ohlc_df.copy()
        self.trades_df = trades_df.copy() if trades_df is not None else None
        
        # Ensure time column is datetime
        if 'time' in self.ohlc_df.columns:
            self.ohlc_df['time'] = pd.to_datetime(self.ohlc_df['time'])
        
        if self.trades_df is not None and 'entry_time' in self.trades_df.columns:
            self.trades_df['entry_time'] = pd.to_datetime(self.trades_df['entry_time'])
            self.trades_df['exit_time'] = pd.to_datetime(self.trades_df['exit_time'])
    
    def plot(self, title="Candlestick Chart with Trades", 
             figsize=(16, 10), 
             show_volume=True,
             show_trades=True,
             style='classic'):
        """
        Plot candlestick chart with optional trade markers.
        
        Args:
            title (str): Chart title
            figsize (tuple): Figure size (width, height) in inches
            show_volume (bool): Whether to show volume subplot
            show_trades (bool): Whether to show trade markers
            style (str): Matplotlib style ('classic', 'seaborn', 'dark_background', etc.)
        
        Returns:
            tuple: (fig, axes) matplotlib figure and axes objects
        """
        # Set style
        plt.style.use(style if style != 'classic' else 'default')
        
        # Create figure and subplots
        if show_volume and 'tick_volume' in self.ohlc_df.columns:
            fig, (ax1, ax2) = plt.subplots(2, 1, figsize=figsize, 
                                           gridspec_kw={'height_ratios': [3, 1]},
                                           sharex=True)
            axes = (ax1, ax2)
        else:
            fig, ax1 = plt.subplots(1, 1, figsize=figsize)
            ax2 = None
            axes = (ax1,)
        
        # Plot candlesticks
        self._plot_candlesticks(ax1)
        
        # Plot volume if requested
        if ax2 is not None and 'tick_volume' in self.ohlc_df.columns:
            self._plot_volume(ax2)
        
        # Add trade markers if trades data exists
        if show_trades and self.trades_df is not None and len(self.trades_df) > 0:
            self._add_trade_markers(ax1)
        
        # Format the main price chart
        ax1.set_ylabel('Price', fontsize=12, fontweight='bold')
        ax1.set_title(title, fontsize=14, fontweight='bold', pad=20)
        ax1.grid(True, alpha=0.3, linestyle='--', linewidth=0.5)
        ax1.legend(loc='upper left', framealpha=0.9)
        
        # Format x-axis
        bottom_ax = ax2 if ax2 is not None else ax1
        bottom_ax.set_xlabel('Time', fontsize=12, fontweight='bold')
        
        # Format date display
        if len(self.ohlc_df) > 100:
            bottom_ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
        else:
            bottom_ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d %H:%M'))
        
        fig.autofmt_xdate(rotation=45, ha='right')
        
        plt.tight_layout()
        
        return fig, axes
    
    def _plot_candlesticks(self, ax):
        """
        Plot candlestick chart on the given axes.
        
        Args:
            ax: matplotlib axes object
        """
        # Colors
        up_color = '#26A69A'  # Green
        down_color = '#EF5350'  # Red
        
        # Convert dates to matplotlib format
        dates = mdates.date2num(self.ohlc_df['time'])
        
        # Calculate candle width (80% of the average time interval)
        if len(dates) > 1:
            avg_interval = np.mean(np.diff(dates))
            width = avg_interval * 0.8
        else:
            width = 0.0003  # Default width for single candle
        
        for i, (idx, row) in enumerate(self.ohlc_df.iterrows()):
            date = dates[i]
            open_price = row['open']
            high_price = row['high']
            low_price = row['low']
            close_price = row['close']
            
            # Determine color
            color = up_color if close_price >= open_price else down_color
            
            # Draw high-low line (wick)
            ax.plot([date, date], [low_price, high_price], 
                   color=color, linewidth=1, solid_capstyle='round')
            
            # Draw open-close rectangle (body)
            height = abs(close_price - open_price)
            bottom = min(open_price, close_price)
            
            rect = Rectangle((date - width/2, bottom), width, height,
                           facecolor=color, edgecolor=color, linewidth=1,
                           alpha=0.8)
            ax.add_patch(rect)
        
        # Set limits
        ax.set_xlim(dates[0] - width*2, dates[-1] + width*2)
        
        # Add padding to y-axis
        price_min = self.ohlc_df['low'].min()
        price_max = self.ohlc_df['high'].max()
        padding = (price_max - price_min) * 0.1
        ax.set_ylim(price_min - padding, price_max + padding)
    
    def _plot_volume(self, ax):
        """
        Plot volume bars on the given axes.
        
        Args:
            ax: matplotlib axes object
        """
        dates = mdates.date2num(self.ohlc_df['time'])
        
        # Calculate bar width
        if len(dates) > 1:
            width = np.mean(np.diff(dates)) * 0.8
        else:
            width = 0.0003
        
        # Color bars based on price movement
        colors = [('#26A69A' if close >= open else '#EF5350')
                 for close, open in zip(self.ohlc_df['close'], self.ohlc_df['open'])]
        
        ax.bar(dates, self.ohlc_df['tick_volume'], width=width, 
              color=colors, alpha=0.5, edgecolor='none')
        
        ax.set_ylabel('Volume', fontsize=11, fontweight='bold')
        ax.grid(True, alpha=0.3, linestyle='--', linewidth=0.5)
        ax.ticklabel_format(axis='y', style='plain')
    
    def _add_trade_markers(self, ax):
        """
        Add trade entry and exit markers to the chart.
        
        Args:
            ax: matplotlib axes object
        """
        entry_long_x = []
        entry_long_y = []
        entry_short_x = []
        entry_short_y = []
        
        exit_profit_x = []
        exit_profit_y = []
        exit_loss_x = []
        exit_loss_y = []
        
        for idx, trade in self.trades_df.iterrows():
            # Determine if trade was profitable
            is_profitable = trade['pnl'] > 0
            
            # Collect entry points
            if trade['direction'] == 'long':
                entry_long_x.append(mdates.date2num(trade['entry_time']))
                entry_long_y.append(trade['entry_price'])
            else:
                entry_short_x.append(mdates.date2num(trade['entry_time']))
                entry_short_y.append(trade['entry_price'])
            
            # Collect exit points
            if is_profitable:
                exit_profit_x.append(mdates.date2num(trade['exit_time']))
                exit_profit_y.append(trade['exit_price'])
            else:
                exit_loss_x.append(mdates.date2num(trade['exit_time']))
                exit_loss_y.append(trade['exit_price'])
            
            # Draw connection line
            line_color = 'green' if is_profitable else 'red'
            ax.plot([mdates.date2num(trade['entry_time']), mdates.date2num(trade['exit_time'])],
                   [trade['entry_price'], trade['exit_price']],
                   color=line_color, linestyle='--', linewidth=1, alpha=0.4)
            
            # Draw stop loss line
            if pd.notna(trade.get('stop_loss')):
                ax.plot([mdates.date2num(trade['entry_time']), mdates.date2num(trade['exit_time'])],
                       [trade['stop_loss'], trade['stop_loss']],
                       color='red', linestyle=':', linewidth=1, alpha=0.3)
            
            # Add text annotation for PnL
            mid_time = mdates.date2num(trade['entry_time']) + \
                      (mdates.date2num(trade['exit_time']) - mdates.date2num(trade['entry_time'])) / 2
            mid_price = (trade['entry_price'] + trade['exit_price']) / 2
            
            # Only show annotation for significant trades
            if abs(trade['pnl']) > 10:  # Threshold to avoid cluttering
                ax.annotate(f"${trade['pnl']:.1f}", 
                          xy=(mid_time, mid_price),
                          xytext=(5, 5), textcoords='offset points',
                          fontsize=8, alpha=0.7,
                          bbox=dict(boxstyle='round,pad=0.3', 
                                  facecolor=line_color, alpha=0.2, edgecolor='none'))
        
        # Plot entry markers
        if entry_long_x:
            ax.scatter(entry_long_x, entry_long_y, marker='^', s=150, 
                      c='#2196F3', edgecolors='white', linewidths=2, 
                      label='Long Entry', zorder=5)
        
        if entry_short_x:
            ax.scatter(entry_short_x, entry_short_y, marker='v', s=150,
                      c='#FF9800', edgecolors='white', linewidths=2,
                      label='Short Entry', zorder=5)
        
        # Plot exit markers
        if exit_profit_x:
            ax.scatter(exit_profit_x, exit_profit_y, marker='o', s=150,
                      c='#4CAF50', edgecolors='white', linewidths=2,
                      label='Profitable Exit', zorder=5)
        
        if exit_loss_x:
            ax.scatter(exit_loss_x, exit_loss_y, marker='o', s=150,
                      c='#F44336', edgecolors='white', linewidths=2,
                      label='Loss Exit', zorder=5)
    
    def show(self, **kwargs):
        """
        Create and display the plot.
        
        Args:
            **kwargs: Arguments to pass to the plot() method
        """
        fig, axes = self.plot(**kwargs)
        plt.show()
        return fig, axes
    
    def save(self, filename, dpi=300, **kwargs):
        """
        Create and save the plot to a file.
        
        Args:
            filename (str): Output filename (supports .png, .jpg, .pdf, .svg)
            dpi (int): Dots per inch for raster formats
            **kwargs: Arguments to pass to the plot() method
        """
        fig, axes = self.plot(**kwargs)
        fig.savefig(filename, dpi=dpi, bbox_inches='tight')
        plt.close(fig)
        print(f"Chart saved to: {filename}")
        return fig, axes
    
    def add_indicators(self, ax, sma_periods=None, ema_periods=None):
        """
        Add technical indicators to the chart.
        
        Args:
            ax: matplotlib axes object
            sma_periods (list): List of periods for Simple Moving Averages
            ema_periods (list): List of periods for Exponential Moving Averages
        """
        if sma_periods:
            for period in sma_periods:
                if len(self.ohlc_df) >= period:
                    sma = self.ohlc_df['close'].rolling(window=period).mean()
                    dates = mdates.date2num(self.ohlc_df['time'])
                    ax.plot(dates, sma, label=f'SMA {period}', linewidth=1.5, alpha=0.7)
        
        if ema_periods:
            for period in ema_periods:
                if len(self.ohlc_df) >= period:
                    ema = self.ohlc_df['close'].ewm(span=period, adjust=False).mean()
                    dates = mdates.date2num(self.ohlc_df['time'])
                    ax.plot(dates, ema, label=f'EMA {period}', linewidth=1.5, alpha=0.7)

