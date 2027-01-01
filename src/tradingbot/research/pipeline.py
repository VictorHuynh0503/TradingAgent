"""Orchestrate research CLI commands: train / tune / backtest."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pandas as pd

from tradingbot.data.quality import check_bars_quality
from tradingbot.data.snapshots import load_snapshot
from tradingbot.domain.models import StrategyParams
from tradingbot.harness.journal import ResearchJournal
from tradingbot.research.backtest import run_hybrid_backtest
from tradingbot.research.classifier import SignalClassifierArtifact
from tradingbot.research.tuning import tune_hybrid, walk_forward_train_artifact


def _resample_h4(df: pd.DataFrame) -> pd.DataFrame:
    indexed = df.set_index(pd.to_datetime(df["time"]))
    h4 = (
        indexed.resample("4h")
        .agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "tick_volume": "sum",
            }
        )
        .dropna()
        .reset_index()
    )
    if "time" not in h4.columns:
        h4 = h4.rename(columns={h4.columns[0]: "time"})
    return h4


def load_research_bars(args) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Load bars from snapshot or MT5 ingest into memory."""
    if args.snapshot_id:
        bars, _meta = load_snapshot(args.snapshot_id)
        bars = pd.DataFrame(bars)
        bars["time"] = pd.to_datetime(bars["time"])
        return bars, _resample_h4(bars), str(args.snapshot_id)

    # Prefer parquet lake if present
    from tradingbot.data.store import MarketStore

    store = MarketStore()
    bars = store.read_bars(args.symbol, args.timeframe)

    if bars is None or bars.empty or len(bars) < 100:
        from tradingbot.data.ingest_mt5 import ingest_symbol

        ingest_symbol(symbol=args.symbol, timeframe=args.timeframe, count=int(args.bars))
        bars = store.read_bars(args.symbol, args.timeframe)

    if bars is None or bars.empty:
        raise RuntimeError(
            f"No bars for {args.symbol} {args.timeframe}. Run ingest with MT5 connected."
        )
    bars = bars.copy()
    bars["time"] = pd.to_datetime(bars["time"])
    qc = check_bars_quality(bars, min_bars=100)
    if not qc.ok:
        raise RuntimeError(f"QC failed: {qc.issues}")
    return bars, _resample_h4(bars), f"lake:{args.symbol}:{args.timeframe}"


def run_research_command(args) -> Dict[str, Any]:
    bars, h4, source_id = load_research_bars(args)
    artifact_dir = Path(args.artifact_dir)
    journal = ResearchJournal()

    if args.command == "train":
        # Default research SMAs shorter than live mega-SMAs so short histories train
        params = StrategyParams(sma_periods=(48, 96, 192))
        artifact = walk_forward_train_artifact(
            bars,
            h4,
            params,
            horizon=int(args.horizon),
            label_threshold=float(args.label_threshold),
            threshold=0.6,
        )
        artifact.params.setdefault("strategy", params.to_dict())
        artifact.save(artifact_dir)
        journal.append_trial(
            hypothesis_id=args.hypothesis_id,
            snapshot_id=source_id,
            params=artifact.params,
            metrics=artifact.metadata,
            disposition="train",
            reasons=["artifact_saved"],
        )
        return {
            "ok": True,
            "summary": f"Trained artifact saved to {artifact_dir} | meta={artifact.metadata}",
            "artifact_dir": str(artifact_dir),
        }

    if args.command == "tune":
        result = tune_hybrid(
            bars,
            h4,
            symbol=args.symbol,
            n_trials=int(args.n_trials),
            horizon=int(args.horizon),
            label_threshold=float(args.label_threshold),
            round_trip_cost=float(args.round_trip_cost),
            hypothesis_id=args.hypothesis_id,
            journal=journal,
            base_sma_periods=(48, 96, 192),
        )
        artifact: SignalClassifierArtifact = result["artifact"]
        artifact.save(artifact_dir)
        return {
            "ok": True,
            "summary": (
                f"Tune complete | best_value={result['best_value']:.4f} | "
                f"metrics={result['metrics']} | saved={artifact_dir}"
            ),
            "metrics": result["metrics"],
            "best_params": result["best_params"],
        }

    if args.command == "backtest":
        if not (artifact_dir / "model.joblib").exists():
            raise FileNotFoundError(f"No artifact at {artifact_dir}; run train or tune first")
        artifact = SignalClassifierArtifact.load(artifact_dir)
        strat = (artifact.params or {}).get("strategy") or {}
        params = StrategyParams(
            atr_period=int(strat.get("atr_period", 14)),
            atr_multiplier_min=float(strat.get("atr_multiplier_min", 1.75)),
            atr_multiplier_max=float(strat.get("atr_multiplier_max", 4.0)),
            atr_multiplier_sl=float(strat.get("atr_multiplier_sl", 3.0)),
            max_sma_distance_std=float(strat.get("max_sma_distance_std", 3.0)),
            volume_ma_mult=float(strat.get("volume_ma_mult", 1.5)),
            sma_periods=tuple(strat.get("sma_periods") or (48, 96, 192)),
            tp_multipliers=tuple(strat.get("tp_multipliers") or (3.0, 8.0, 12.0, 20.0)),
        )
        bt = run_hybrid_backtest(
            bars,
            artifact,
            symbol=args.symbol,
            params=params,
            round_trip_cost=float(args.round_trip_cost),
            h4_bars=h4,
        )
        journal.append_trial(
            hypothesis_id=args.hypothesis_id,
            snapshot_id=source_id,
            params=artifact.params,
            metrics=bt.get("metrics") or {},
            disposition="backtest",
            reasons=bt.get("reasons") or [],
        )
        return {
            "ok": bool(bt.get("ok")),
            "summary": f"Backtest metrics={bt.get('metrics')}",
            "metrics": bt.get("metrics"),
        }

    raise ValueError(f"Unknown command {args.command}")
