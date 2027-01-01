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
<<<<<<< HEAD:src/tradingagent/cli/live.py
=======
from tradingagent.adapters.telegram import TelegramBot
from tradingagent.logging_config import setup_logging
from tradingagent.runtime.live_agent import LiveTradingAgent
>>>>>>> Stashed changes:src/tradingagent/cli/live.py
=======
from tradingbot.runtime.portfolio import PortfolioManager
>>>>>>> ede4195f52c87767557e17713af22db598478bdc:src/tradingbot/cli/live.py

load_dotenv()
logger = logging.getLogger(__name__)


def side_to_direction(side: str) -> int:
    """Map CLI side string to strategy direction (0 BUY, 1 SELL)."""
    normalized = (side or "buy").strip().lower()
    if normalized == "buy":
        return 0
    if normalized == "sell":
        return 1
    raise ValueError(f"Invalid side: {side!r} (expected buy|sell)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="MT5 Live Trading System",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "symbol",
        nargs="?",
        default=None,
        help="Trading symbol (e.g., BTCUSD, XAUUSD). Optional for --close/--monitor",
    )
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
        "--side",
        choices=("buy", "sell"),
        default="buy",
        help="Direction when opening immediately with --buy-now",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--buy-now",
        action="store_true",
        help="Open a market order immediately (--side), then monitor SL/TP in MT5",
    )
    mode.add_argument(
        "--close",
        nargs="?",
        const="",
        default=None,
        help="Close MT5 positions: all | ticket | SYMBOL (omit value to use positional symbol or all)",
    )
    mode.add_argument("--close-now", action="store_true", help="Alias for --close all")
    mode.add_argument("--monitor", action="store_true", help="Watch portfolio; SL/TP/trail interactively")
    return parser


def _close_target_from_args(args: argparse.Namespace) -> str | None:
    """Map --close / --close-now onto a portfolio close target."""
    if args.close_now and not args.close:
        return "all"
    if args.close is not None:
        return args.close if args.close != "" else (args.symbol or "all")
    return None


def _connect_portfolio(core: MT5Core, symbol: str | None) -> tuple[bool, str]:
    """Symbol path uses trading preflight. No symbol: initialize and require a login."""
    if symbol:
        return core.ensure_trading_ready(symbol)
    if not core.initialize():
        return False, "MT5 initialize() failed — is MetaTrader 5 Desktop open and logged in?"
    account = core.get_account_info()
    if not account:
        return False, "No account_info() — log into an account in MT5 Desktop"
    return True, f"Ready | account logged in | balance={account.get('balance')}"


def _print_close_summary(result: dict) -> None:
    print(f"Closed: {result.get('closed') or []}")
    print(f"Failed: {result.get('failed') or []}")
    if result.get("error"):
        print(f"Error: {result['error']}")


def _close_exit_code(result: dict) -> int:
    if result.get("error") or result.get("failed"):
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    setup_logging(logfile=os.getenv("LOG_FILE", "logs/trading.log"))
    args = build_parser().parse_args(argv)

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not bot_token or not chat_id:
        logger.error("Missing TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID in .env")
        return 1

    close_target = _close_target_from_args(args)
    portfolio_mode = close_target is not None or args.monitor
    logger.info(
        "MT5 LIVE TRADING SYSTEM | %s | tf=%s | risk=$%.2f | lots=%s | side=%s | buy_now=%s | close_now=%s | close=%s | monitor=%s",
        args.symbol,
        args.timeframe,
        args.risk,
        args.lots,
        args.side,
        args.buy_now,
        args.close_now,
        close_target,
        args.monitor,
    )
    if not portfolio_mode and not args.symbol:
        logger.error("symbol required unless --close/--monitor")
        return 1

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
        if portfolio_mode:
            ready, reason = _connect_portfolio(core, args.symbol)
            print("")
            print("=" * 60)
            print("MT5 PREFLIGHT")
            print(reason)
            print("=" * 60)
            if not ready:
                core.shutdown()
                return 2
            try:
                pm = PortfolioManager(core)
                if close_target is not None:
                    result = pm.close_target(close_target)
                    _print_close_summary(result)
                    logger.info("Portfolio close %s | %s", close_target, result)
                    return _close_exit_code(result)
                pm.run_monitor(telegram_bot=telegram_bot)
                return 0
            finally:
                core.shutdown()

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
            print(f"  run.bat {args.symbol} {args.risk:g} {args.timeframe}{lots_hint} buy")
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
        bot.run(side=args.side, open_now=args.buy_now, close_now=False)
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
