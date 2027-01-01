"""Hybrid bar-replay backtest on shared domain risk stages."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from tradingbot.data.quality import check_bars_quality
from tradingbot.domain.models import StrategyParams
from tradingbot.domain.risk.levels import calculate_lot_size, open_trade_state
from tradingbot.domain.risk.stages import StageSimulator
from tradingbot.domain.strategy.hybrid_signal import evaluate_hybrid_signal
from tradingbot.research.classifier import SignalClassifierArtifact
from tradingbot.research.features import FEATURE_COLUMNS, build_feature_matrix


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


def _trade_pnl(trade: Dict[str, Any], round_trip_cost: float) -> float:
    """Approximate PnL in price*lot units from stage events + residual SL/TP."""
    direction = int(trade["direction"])
    entry = float(trade["entry_price"])
    signed = 1.0 if direction == 0 else -1.0
    pnl = 0.0
    for ev in trade.get("events") or []:
        lot = float(ev.get("lot_closed") or 0.0)
        px = float(ev.get("price") or entry)
        pnl += signed * (px - entry) * lot
    # Friction charged once per opened trade on original size
    pnl -= abs(float(trade.get("original_lot_size") or 0.0)) * entry * round_trip_cost
    return pnl


def compute_metrics(pnls: List[float]) -> Dict[str, Any]:
    if not pnls:
        return {
            "trades": 0,
            "profit_factor": 0.0,
            "expectancy": 0.0,
            "net_pnl": 0.0,
            "max_drawdown": 0.0,
            "win_rate": 0.0,
        }
    arr = np.asarray(pnls, dtype=float)
    wins = arr[arr > 0].sum()
    losses = abs(arr[arr < 0].sum())
    equity = np.cumsum(arr)
    peak = np.maximum.accumulate(equity)
    dd = float((peak - equity).max()) if len(equity) else 0.0
    return {
        "trades": int(len(arr)),
        "profit_factor": float(wins / losses) if losses > 0 else (float("inf") if wins > 0 else 0.0),
        "expectancy": float(arr.mean()),
        "net_pnl": float(arr.sum()),
        "max_drawdown": dd,
        "win_rate": float((arr > 0).mean()),
    }


def run_hybrid_backtest(
    bars: pd.DataFrame,
    artifact: SignalClassifierArtifact,
    symbol: str = "BTCUSD",
    params: Optional[StrategyParams] = None,
    risk_amount: float = 100.0,
    min_bars: int = 50,
    h4_bars: Optional[pd.DataFrame] = None,
    round_trip_cost: float = 0.0005,
) -> Dict[str, Any]:
    params = params or StrategyParams()
    qc = check_bars_quality(bars, min_bars=min_bars)
    if not qc.ok:
        return {"ok": False, "rejected": True, "reasons": qc.issues, "metrics": {}, "trades": []}

    df = bars.copy().reset_index(drop=True)
    df["time"] = pd.to_datetime(df["time"])
    h4 = h4_bars if h4_bars is not None else _resample_h4(df)
    h4["time"] = pd.to_datetime(h4["time"])

    feats = build_feature_matrix(df, h4, params)
    if feats is None:
        return {"ok": False, "rejected": True, "reasons": ["feature_build_failed"], "metrics": {}, "trades": []}

    trades: List[Dict[str, Any]] = []
    pnls: List[float] = []
    open_sim: Optional[StageSimulator] = None
    seen: set = set()
    start_i = max(params.atr_period + 2, max(params.sma_periods) + 2, 40)

    for i in range(start_i, len(df) - 1):
        window = df.iloc[: i + 1].copy()
        h4_window = h4[h4["time"] <= window["time"].iloc[-1]].copy()
        if len(h4_window) < 25:
            continue

        if open_sim is not None and not open_sim.trade.closed:
            open_sim.step(float(df.iloc[i]["close"]))
            if open_sim.trade.closed:
                row = asdict(open_sim.trade)
                trades.append(row)
                pnls.append(_trade_pnl(row, round_trip_cost))
                open_sim = None
            continue

        # Feature row for closed bar (iloc[-2] when window includes forming bar at -1)
        feat_idx = i - 1 if i >= 1 else i
        feat_row = feats.iloc[feat_idx][FEATURE_COLUMNS]
        if feat_row.isna().any():
            continue

        decision = evaluate_hybrid_signal(
            symbol=symbol,
            df_primary=window,
            df_h4=h4_window,
            params=params,
            artifact=artifact,
            feature_row=feat_row.to_numpy(dtype=float),
            seen_keys=seen,
            use_closed_bar=True,
        )
        if decision.signal is None:
            continue

        state = open_trade_state(decision.signal, params, lot_size=0.0)
        lot = calculate_lot_size(decision.signal.entry_price, state.stop_loss, risk_amount)
        if lot < 0.01:
            continue
        state.original_lot_size = lot
        state.remaining_lot_size = lot
        open_sim = StageSimulator(state)

    if open_sim is not None and not open_sim.trade.closed:
        # Force flat at last close for metrics
        open_sim.step(float(df.iloc[-1]["close"]))
        if not open_sim.trade.closed:
            open_sim.trade.closed = True
            open_sim.trade.close_reason = "eod"
            open_sim.trade.events.append(
                {
                    "kind": "eod",
                    "price": float(df.iloc[-1]["close"]),
                    "lot_closed": open_sim.trade.remaining_lot_size,
                }
            )
            open_sim.trade.remaining_lot_size = 0.0
        row = asdict(open_sim.trade)
        trades.append(row)
        pnls.append(_trade_pnl(row, round_trip_cost))

    metrics = compute_metrics(pnls)
    return {"ok": True, "rejected": False, "reasons": [], "metrics": metrics, "trades": trades, "pnls": pnls}
