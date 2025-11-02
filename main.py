# ==================== main.py ====================
"""
Main entry point - orchestrates the entire application
Single responsibility: Application bootstrap and configuration
"""

import os
import sys
import argparse
from dotenv import load_dotenv
from telegram_bot import TelegramBot
from live_trading_bot import LiveTradingBot

# Load environment variables
load_dotenv()

def main():
    """Main entry point for the trading system"""
    parser = argparse.ArgumentParser(
        description='MT5 Live Trading System',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    # Required arguments
    parser.add_argument('symbol', help='Trading symbol (e.g., BTCUSD, XAUUSD)')
    
    # Trading parameters
    parser.add_argument('--risk', type=float, default=100.0,
                       help='Risk amount per trade in dollars')
    
    # Signal analyzer parameters
    parser.add_argument('--atr-period', type=int, default=14,
                       help='ATR calculation period')
    parser.add_argument('--atr-min', type=float, default=1.75,
                       help='Minimum ATR multiplier for entry signal')
    parser.add_argument('--atr-max', type=float, default=5.0,
                       help='Maximum ATR multiplier for entry signal')
    parser.add_argument('--atr-sl', type=float, default=2.5,
                       help='ATR multiplier for stop loss distance')
    parser.add_argument('--max-sma-std', type=float, default=3.0,
                       help='Maximum SMA distance in standard deviations')
    
    # Take profit parameters
    parser.add_argument('--tp1-mult', type=float, default=1.2,
                       help='TP1 candle range multiplier')
    parser.add_argument('--tp2-mult', type=float, default=2.0,
                       help='TP2 candle range multiplier')
    parser.add_argument('--tp3-mult', type=float, default=4.0,
                       help='TP3 candle range multiplier')
    parser.add_argument('--tp4-mult', type=float, default=8.0,
                       help='TP4 candle range multiplier')    
    args = parser.parse_args()
    
    # Get Telegram credentials
    bot_token = os.environ.get('TELEGRAM_BOT_TOKEN')
    chat_id = os.environ.get('TELEGRAM_CHAT_ID')
    
    if not bot_token or not chat_id:
        print("❌ Missing Telegram credentials. Please set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env file")
        sys.exit(1)
    
    # Display configuration
    print("=" * 60)
    print("🚀 MT5 LIVE TRADING SYSTEM")
    print("=" * 60)
    print(f"\n📊 Trading Configuration:")
    print(f"  Symbol: {args.symbol}")
    print(f"  Risk per Trade: ${args.risk:.2f}")
    print(f"\n📈 Signal Parameters:")
    print(f"  ATR Period: {args.atr_period}")
    print(f"  ATR Entry Range: {args.atr_min}x - {args.atr_max}x")
    print(f"  ATR Stop Loss: {args.atr_sl}x")
    print(f"  Max SMA Distance: {args.max_sma_std} std")
    print(f"\n🎯 Take Profit Multipliers:")
    print(f"  TP1: {args.tp1_mult}x candle range")
    print(f"  TP2: {args.tp2_mult}x candle range")
    print(f"  TP3: {args.tp3_mult}x candle range")
    print(f"  TP4: {args.tp4_mult}x candle range")
    print("=" * 60)
    print()
    
    # Initialize Telegram bot
    telegram_bot = TelegramBot(bot_token, chat_id)
    
    # Prepare signal analyzer parameters
    signal_params = {
        'atr_period': args.atr_period,
        'atr_multiplier_min': args.atr_min,
        'atr_multiplier_max': args.atr_max,
        'max_sma_distance_std': args.max_sma_std
    }
    
    # Initialize and run trading bot
    try:
        bot = LiveTradingBot(
            symbol=args.symbol,
            risk_amount=args.risk,
            atr_multiplier_sl=args.atr_sl,
            tp_multipliers=(args.tp1_mult, args.tp2_mult, args.tp3_mult,args.tp4_mult),
            telegram_bot=telegram_bot,
            **signal_params
        )
        bot.run()
    except KeyboardInterrupt:
        print("\n🛑 Bot stopped by user")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Failed to start trading bot: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()