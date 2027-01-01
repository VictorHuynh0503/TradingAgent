"""Live trading CLI."""

from __future__ import annotations

import argparse
import logging
import os
import sys

from dotenv import load_dotenv

from tradingbot.adapters.mt5 import MT5Core
from tradingbot.adapters.telegram import TelegramBot
from tradingbot.logging_config import setup_logging
from tradingbot.runtime.live_bot import LiveTradingBot
from tradingbot.runtime.portfolio import PortfolioManager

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
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Hybrid ATR+ML loop; simulate SL/TP only — never sends MT5 orders",
    )
    mode.add_argument(
        "--hybrid-live",
        action="store_true",
        help="Hybrid ATR+ML data-science pipeline with REAL MT5 orders + SL/TP adjustments",
    )
    parser.add_argument(
        "--hybrid",
        action="store_true",
        help="Alias: with --dry-run = paper hybrid; alone implies --hybrid-live",
    )
    parser.add_argument(
        "--artifact-dir",
        default=None,
        help="Classifier artifact directory for hybrid modes "
        "(default: models/{symbol}_{timeframe} lowercased)",
    )
    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=5.0,
        help="Hybrid continuous-watch poll interval (seconds). Lower = faster BUY/SELL reaction",
    )
    parser.add_argument(
        "--ml-threshold",
        type=float,
        default=None,
        help="Override classifier probability threshold (lower = more/faster entries, e.g. 0.55)",
    )
    parser.set_defaults(continuous=True, flip=False)
    parser.add_argument(
        "--continuous",
        dest="continuous",
        action="store_true",
        help="Keep scanning for next BUY/SELL after each close (default on)",
    )
    parser.add_argument(
        "--no-continuous",
        dest="continuous",
        action="store_false",
        help="Stop continuous re-entry scanning (still manages open trade)",
    )
    parser.add_argument(
        "--flip",
        dest="flip",
        action="store_true",
        help="Close and reverse when opposite ML side is strongly favored",
    )
    parser.add_argument(
        "--no-flip",
        dest="flip",
        action="store_false",
        help="Disable reverse-on-opposite-edge (default)",
    )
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
    dry_run = bool(args.dry_run)
    # --hybrid alone (no --dry-run) means real hybrid live orders
    hybrid_live = bool(args.hybrid_live) or (bool(args.hybrid) and not dry_run)
    if dry_run:
        hybrid_live = False
    logger.info(
        "MT5 LIVE TRADING SYSTEM | %s | tf=%s | risk=$%.2f | lots=%s | side=%s | buy_now=%s | "
        "close_now=%s | close=%s | monitor=%s | dry_run=%s | hybrid_live=%s",
        args.symbol,
        args.timeframe,
        args.risk,
        args.lots,
        args.side,
        args.buy_now,
        args.close_now,
        close_target,
        args.monitor,
        dry_run,
        hybrid_live,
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
        if dry_run or hybrid_live:
            from tradingbot.domain.models import StrategyParams
            from tradingbot.research.artifacts import default_artifact_dir, require_artifact_dir
            from tradingbot.runtime.hybrid_bot import HybridTradingBot

            if not args.symbol:
                logger.error("symbol required for hybrid dry-run / hybrid-live")
                return 1
            artifact_dir = args.artifact_dir or str(
                default_artifact_dir(args.symbol, args.timeframe)
            )
            try:
                require_artifact_dir(artifact_dir, symbol=args.symbol, timeframe=args.timeframe)
            except FileNotFoundError as exc:
                logger.error("%s", exc)
                print(f"\nFAILED: {exc}\n")
                return 1
            live_orders = bool(hybrid_live)
            print("")
            print("=" * 60)
            if live_orders:
                print("MT5 HYBRID LIVE — REAL ORDERS via ATR gate + ML classifier")
                print("Process trail: wait → reason → plan (entry/SL/TP) → order → stages → close")
            else:
                print("MT5 HYBRID DRY-RUN — NO ORDERS will be sent")
            print(f"Symbol={args.symbol} tf={args.timeframe} artifact={artifact_dir}")
            stem = f"logs/hybrid_{'live' if live_orders else 'dry'}_{args.symbol.lower()}_{args.timeframe.lower()}"
            print(f"Process log (text):  {stem}_process.log")
            print(f"Process log (JSONL): {stem}_process.jsonl")
            print("=" * 60)
            print(
                f"Continuous watch={'ON' if args.continuous else 'OFF'} | "
                f"flip={'ON' if args.flip else 'OFF'} | poll={args.poll_seconds}s"
            )
            print("Each poll prints: bid/ask | BUY_p/SELL_p | ENTER/HOLD/WAIT")
            bot = HybridTradingBot(
                symbol=args.symbol,
                artifact_dir=artifact_dir,
                risk_amount=args.risk,
                timeframe=args.timeframe,
                params=StrategyParams(
                    atr_period=args.atr_period,
                    atr_multiplier_min=args.atr_min,
                    atr_multiplier_max=args.atr_max,
                    atr_multiplier_sl=args.atr_sl,
                    max_sma_distance_std=args.max_sma_std,
                    sma_periods=(48, 96, 192),
                    tp_multipliers=(args.tp1_mult, args.tp2_mult, args.tp3_mult, args.tp4_mult),
                ),
                telegram_bot=telegram_bot,
                live_orders=live_orders,
                fixed_lots=args.lots,
                poll_seconds=float(args.poll_seconds),
                continuous=bool(args.continuous),
                flip=bool(args.flip),
            )
            if args.ml_threshold is not None:
                bot.artifact.threshold = float(args.ml_threshold)
                print(f"ML threshold override: {bot.artifact.threshold}")
            bot.run()
            return 0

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
        logger.error("Failed to start trading bot: %s", e, exc_info=True)
        print(f"\nFAILED: {e}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
