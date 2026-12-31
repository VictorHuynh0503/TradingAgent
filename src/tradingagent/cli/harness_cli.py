"""Run harness trade-test against a snapshot and append journal."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tradingagent.data.snapshots import load_snapshot
from tradingagent.domain.models import StrategyParams
from tradingagent.harness.journal import ResearchJournal
from tradingagent.harness.trade_test import run_trade_test


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run trade-test harness on a snapshot")
    parser.add_argument("--snapshot", required=True, help="snapshot_id under data/snapshots")
    parser.add_argument("--snapshots-root", default="data/snapshots")
    parser.add_argument("--hypothesis-id", default="adhoc")
    parser.add_argument("--journal", default="data/research_journal.jsonl")
    parser.add_argument("--atr-min", type=float, default=1.75)
    parser.add_argument("--atr-max", type=float, default=4.0)
    parser.add_argument("--sma-fast", type=int, default=432)
    parser.add_argument("--sma-mid", type=int, default=864)
    parser.add_argument("--sma-slow", type=int, default=1728)
    args = parser.parse_args(argv)

    bars, meta = load_snapshot(args.snapshot, root=args.snapshots_root)
    if not meta.get("usable", True):
        print("Snapshot failed QC / not usable:", meta.get("quality"), file=sys.stderr)
        return 2

    params = StrategyParams(
        atr_multiplier_min=args.atr_min,
        atr_multiplier_max=args.atr_max,
        sma_periods=(args.sma_fast, args.sma_mid, args.sma_slow),
    )
    result = run_trade_test(
        bars,
        symbol=meta.get("symbol", "TEST"),
        params=params,
        min_bars=meta.get("quality", {}).get("bar_count", 50) and 50,
    )

    journal = ResearchJournal(args.journal)
    disposition = "pass" if result["ok"] and result["metrics"].get("closed_trades", 0) >= 0 else "reject"
    if result.get("rejected"):
        disposition = "reject_qc"
    journal.append_trial(
        hypothesis_id=args.hypothesis_id,
        snapshot_id=args.snapshot,
        params=params.to_dict(),
        metrics=result.get("metrics", {}),
        disposition=disposition,
        reasons=result.get("reasons", []),
    )

    out = Path("data") / "harness_last_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps(result["metrics"], indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
