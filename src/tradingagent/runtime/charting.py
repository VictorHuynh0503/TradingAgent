import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import os
import logging
from typing import List
from tradingagent.adapters.mt5 import MT5Core
from tradingagent.adapters.telegram import TelegramBot

logger = logging.getLogger(__name__)

class ChartGenerator:
    def __init__(self, mt5_core: MT5Core, telegram_bot: TelegramBot):
        self.mt5_core = mt5_core
        self.telegram_bot = telegram_bot
    
    def _get_sma_distances(self, symbol: str, sma_period: int = 50):
        """Get distances between price and SMA for a given period"""
        try:
            df = self.mt5_core.get_price_data(symbol, timeframe=16388, count=600)  # 4H timeframe
            if df is None or len(df) < sma_period:
                return None
            
            df[f'sma{sma_period}'] = df['close'].rolling(window=sma_period).mean()
            df['dist'] = df['close'] - df[f'sma{sma_period}']
            
            last_3m = df.iloc[-540:] if len(df) > 540 else df
            return last_3m['dist'].dropna()
        except Exception as e:
            logger.error(f"Error calculating SMA{sma_period} distances for {symbol}: {e}", exc_info=True)
            return None
    
    def _plot_distance_histogram(self, distances, current_dist, symbol: str, sma_period: int, save_path: str):
        """Plot histogram with standard deviation lines"""
        # Calculate statistics
        mean_dist = distances.mean()
        std_dist = distances.std()
        
        # Create figure
        plt.figure(figsize=(10, 6))
        
        # Plot histogram
        plt.hist(distances, bins=30, color="skyblue", edgecolor="black", alpha=0.7, label='Distribution')
        
        # Add mean line
        plt.axvline(mean_dist, color="blue", linestyle="-", linewidth=2,
                   label=f"Mean = {mean_dist:.2f}")
        
        # Add standard deviation lines
        colors = ['green', 'yellow', 'orange', 'red']
        for i in range(1, 5):
            # Positive side
            plt.axvline(mean_dist + i * std_dist, color=colors[i-1], linestyle=":", linewidth=2,
                       label=f"+{i}σ = {mean_dist + i * std_dist:.2f}", alpha=0.8)
            # Negative side
            plt.axvline(mean_dist - i * std_dist, color=colors[i-1], linestyle=":", linewidth=2,
                       label=f"-{i}σ = {mean_dist - i * std_dist:.2f}", alpha=0.8)
        
        # Add current distance line
        plt.axvline(current_dist, color="red", linestyle="--", linewidth=3,
                   label=f"Current = {current_dist:.2f}")
        
        # Calculate how many standard deviations away
        sigma_away = (current_dist - mean_dist) / std_dist if std_dist > 0 else 0
        
        plt.title(f"{symbol} | Price - SMA{sma_period} (4H, last 3M)\nCurrent: {sigma_away:+.2f}σ from mean")
        plt.xlabel(f"Distance from SMA{sma_period}")
        plt.ylabel("Frequency")
        plt.legend(loc='upper left', fontsize=8, ncol=2)
        plt.grid(True, alpha=0.3)
        
        plt.savefig(save_path, bbox_inches="tight", dpi=100)
        plt.close()
    
    def generate_sma50_distance_chart(self, symbols: List[str], caption: str = "Price vs SMA50 Distances"):
        """Generate and send SMA50 distance charts"""
        try:
            for symbol in symbols:
                dists = self._get_sma_distances(symbol, sma_period=50)
                if dists is None or dists.empty:
                    continue

                current_dist = dists.iloc[-1]
                img_path = f"{symbol}_sma50_hist.png"
                
                self._plot_distance_histogram(dists, current_dist, symbol, 50, img_path)
                
                # Send chart
                self.telegram_bot.send_photo(img_path, f"{caption}\n{symbol}")
                
                # Cleanup
                try:
                    os.remove(img_path)
                except:
                    pass

        except Exception as e:
            self.telegram_bot.send_message(f"Error generating SMA50 chart: {str(e)}")
    
    def generate_sma9_distance_chart(self, symbols: List[str], caption: str = "Price vs SMA9 Distances"):
        """Generate and send SMA9 distance charts"""
        try:
            for symbol in symbols:
                dists = self._get_sma_distances(symbol, sma_period=9)
                if dists is None or dists.empty:
                    continue

                current_dist = dists.iloc[-1]
                img_path = f"{symbol}_sma9_hist.png"
                
                self._plot_distance_histogram(dists, current_dist, symbol, 9, img_path)
                logger.info(f"Generated SMA9 distance chart for {symbol}")
                # Send chart
                self.telegram_bot.send_photo(img_path, f"{caption}\n{symbol}")
                
                # Cleanup
                try:
                    os.remove(img_path)
                except:
                    pass

        except Exception as e:
            self.telegram_bot.send_message(f"Error generating SMA9 chart: {str(e)}")
    
    def generate_sma25_distance_chart(self, symbols: List[str], caption: str = "Price vs SMA25 Distances"):
        """Generate and send SMA25 distance charts"""
        try:
            for symbol in symbols:
                dists = self._get_sma_distances(symbol, sma_period=25)
                if dists is None or dists.empty:
                    continue

                current_dist = dists.iloc[-1]
                img_path = f"{symbol}_sma25_hist.png"
                
                self._plot_distance_histogram(dists, current_dist, symbol, 25, img_path)
                
                # Send chart
                self.telegram_bot.send_photo(img_path, f"{caption}\n{symbol}")
                
                # Cleanup
                try:
                    os.remove(img_path)
                except:
                    pass

        except Exception as e:
            self.telegram_bot.send_message(f"Error generating SMA25 chart: {str(e)}")
    
    def generate_all_sma_charts(self, symbols: List[str]):
        """Generate all SMA distance charts (9, 25, 50)"""
        self.telegram_bot.send_message("Generating SMA distance charts...")
        self.generate_sma9_distance_chart(symbols, "Price vs SMA9 (4H)")
        self.generate_sma25_distance_chart(symbols, "Price vs SMA25 (4H)")
        self.generate_sma50_distance_chart(symbols, "Price vs SMA50 (4H)")
        self.telegram_bot.send_message("All charts generated!")