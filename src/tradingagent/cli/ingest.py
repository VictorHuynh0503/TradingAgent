"""Ingest MT5 bars into the Parquet lake / optional snapshot."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone

from tradingagent.data.ingest_mt5 import ingest_symbol
from tradingagent.data.snapshots import create_snapshot
from tradingagent.data.store import MarketStore
from tradingagent.logging_config import setup_logging

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    setup_logging(logfile="logs/ingest.log")
    parser = argparse.ArgumentParser(description="Ingest MT5 OHLC to Parquet lake")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--timeframe", default="M5")
    parser.add_argument("--count", type=int, default=5000)
    parser.add_argument("--snapshot", action="store_true", help="Also write a dated snapshot")
    parser.add_argument("--data-root", default="data")
    args = parser.parse_args(argv)

    store = MarketStore(args.data_root)
    try:
        path = ingest_symbol(args.symbol, args.timeframe, count=args.count, store=store)
        print(f"Wrote {path}")
        if args.snapshot:
            bars = store.read_bars(args.symbol, args.timeframe)
            snap_id = (
                f"{datetime.now(timezone.utc).strftime('%Y%m%d')}_"
                f"{args.symbol.upper()}_{args.timeframe.upper()}"
            )
            snap_dir, report = create_snapshot(
                bars,
                snapshot_id=snap_id,
                symbol=args.symbol,
                timeframe=args.timeframe,
                root=f"{args.data_root}/snapshots",
            )
            print(f"Snapshot {snap_dir} usable={report.ok} issues={report.issues}")
            if not report.ok:
                return 2
        return 0
    except Exception as e:
        logger.error("Ingest failed: %s", e, exc_info=True)
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
