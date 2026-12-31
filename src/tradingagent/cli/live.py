"""Live trading CLI."""

from __future__ import annotations

import argparse
import logging
import os
import sys

from dotenv import load_dotenv

<<<<<<< Updated upstream:src/tradingbot/cli/live.py
from tradingbot.adapters.mt5 import MT5Core
from tradingbot.adapters.telegram import TelegramBot
from tradingbot.logging_config import setup_logging
from tradingbot.runtime.live_bot import LiveTradingBot
=======
from tradingagent.adapters.telegram import TelegramBot
from tradingagent.logging_config import setup_logging
from tradingagent.runtime.live_agent import LiveTradingAgent
>>>>>>> Stashed changes:src/tradingagent/cli/live.py

load_dotenv()
logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="MT5 Live Trading System",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("symbol", help="Trading symbol (e.g., BTCUSD, XAUUSD)")
    parser.add_argument("--risk", type=float, default=100.0, help="Risk amount per trade in dollars")
    parser.add_argument("--atr-period", type=int, default=14, help="ATR calculation period")
    parser.add_argument("--atr-min", type=float, default=1.75, help="Minimum ATR multiplier for entry")
    parser.add_argument("--atr-max", type=float, default=4.0, help="Maximum ATR multiplier for entry")
    parser.add_argument("--atr-sl", type=float, default=3.0, help="ATR multiplier for stop loss")
    parser.add_argument("--max-sma-std", type=float, default=3.0, help="Max SMA distance in std")
    parser.add_argument("--tp1-mult", type=float, default=3.0)
    parser.add_argument("--tp2-mult", type=float, default=8.0)
    parser.add_argument("--tp3-mult", type=float, default=12.0)
    parser.add_argument("--tp4-mult", type=float, default=20.0)
    parser.add_argument("--timeframe", type=str, default="M5")
    parser.add_argument(
        "--lots",
        type=float,
        default=None,
        help="Fixed lot size (e.g. 0.01). If omitted, size from --risk and cap by free margin",
    )
    parser.add_argument(
        "--buy-now",
        action="store_true",
        help="Open a market BUY immediately, then monitor SL/TP in MT5",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    setup_logging(logfile=os.getenv("LOG_FILE", "logs/trading.log"))
    args = build_parser().parse_args(argv)

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not bot_token or not chat_id:
        logger.error("Missing TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID in .env")
        return 1

    logger.info(
        "MT5 LIVE TRADING SYSTEM | %s | tf=%s | risk=$%.2f | lots=%s | buy_now=%s",
        args.symbol,
        args.timeframe,
        args.risk,
        args.lots,
        args.buy_now,
    )
    telegram_bot = TelegramBot(bot_token, chat_id)
    signal_params = {
        "atr_period": args.atr_period,
        "atr_multiplier_min": args.atr_min,
        "atr_multiplier_max": args.atr_max,
        "max_sma_distance_std": args.max_sma_std,
    }
    try:
<<<<<<< Updated upstream:src/tradingbot/cli/live.py
        core = MT5Core()
        ready, reason = core.ensure_trading_ready(args.symbol)
        print("")
        print("=" * 60)
        print("MT5 PREFLIGHT")
        print(reason)
        if not ready:
            print("")
            print("NO ORDERS will reach MetaTrader until this is fixed.")
            print("After enabling AutoTrading, re-run:")
            lots_hint = f" {args.lots:g}" if args.lots is not None else " 0.01"
            print(f"  run.bat {args.symbol} {args.risk:g} {args.timeframe}{lots_hint}")
            print("=" * 60)
            core.shutdown()
            return 2
        print("Connection OK — orders will appear under Toolbox → Trade")
        if args.lots is not None:
            print(f"Lot size: {args.lots} (fixed, margin-capped)")
        else:
            print(f"Lot size: auto from risk=${args.risk:g} (margin-capped)")
        print("=" * 60)
        print("")

        bot = LiveTradingBot(
=======
        bot = LiveTradingAgent(
>>>>>>> Stashed changes:src/tradingagent/cli/live.py
            symbol=args.symbol,
            risk_amount=args.risk,
            atr_multiplier_sl=args.atr_sl,
            tp_multipliers=(args.tp1_mult, args.tp2_mult, args.tp3_mult, args.tp4_mult),
            timeframe=args.timeframe,
            telegram_bot=telegram_bot,
            fixed_lots=args.lots,
            **signal_params,
        )
        bot.run(buy_now=args.buy_now)
        return 0
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
        return 0
    except Exception as e:
<<<<<<< Updated upstream:src/tradingbot/cli/live.py
        logger.error("Failed to start trading bot: %s", e, exc_info=True)
        print(f"\nFAILED: {e}\n")
=======
        logger.error("Failed to start trading agent: %s", e, exc_info=True)
>>>>>>> Stashed changes:src/tradingagent/cli/live.py
        return 1


if __name__ == "__main__":
    sys.exit(main())
