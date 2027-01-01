"""Research CLI: train / tune / backtest hybrid BTCUSD signals."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from tradingbot.logging_config import setup_logging
from tradingbot.research.artifacts import default_artifact_dir

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Hybrid signal research (train / tune / backtest)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "command",
        choices=("train", "tune", "backtest"),
        help="Research command to run",
    )
    parser.add_argument("--symbol", default="BTCUSD")
    parser.add_argument("--timeframe", default="M5")
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=None,
        help="Artifact directory (default: models/{symbol}_{timeframe})",
    )
    parser.add_argument("--snapshot-id", default=None, help="Optional snapshot id under data/snapshots")
    parser.add_argument("--bars", type=int, default=5000, help="Bars to ingest/load when no snapshot")
    parser.add_argument("--n-trials", type=int, default=30, help="Optuna trials for tune")
    parser.add_argument("--horizon", type=int, default=12, help="Forward-return label horizon (bars)")
    parser.add_argument("--label-threshold", type=float, default=0.001, help="Abs return label threshold")
    parser.add_argument("--round-trip-cost", type=float, default=0.0005, help="Assumed friction per trade")
    parser.add_argument("--hypothesis-id", default="hybrid-btc-m5")
    return parser


def main(argv: list[str] | None = None) -> int:
    setup_logging(logfile="logs/research.log")
    args = build_parser().parse_args(argv)
    if args.artifact_dir is None:
        args.artifact_dir = default_artifact_dir(args.symbol, args.timeframe)

    from tradingbot.research.pipeline import run_research_command

    try:
        result = run_research_command(args)
    except Exception as exc:  # noqa: BLE001 — CLI boundary
        logger.exception("Research command failed: %s", exc)
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(result.get("summary", result))
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
