"""Bar-replay trade test using shared domain strategy + stage simulator."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Dict, List, Optional

import pandas as pd

from tradingagent.data.quality import check_bars_quality
from tradingagent.domain.models import StrategyParams
from tradingagent.domain.risk.levels import calculate_lot_size, open_trade_state
from tradingagent.domain.risk.stages import StageSimulator
from tradingagent.domain.strategy.atr_signal import evaluate_atr_signal


def _resample_h4(df: pd.DataFrame) -> pd.DataFrame:
    indexed = df.set_index(pd.to_datetime(df["time"]))
    h4 = indexed.resample("4h").agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "tick_volume": "sum",
        }
    ).dropna()
    h4 = h4.reset_index().rename(columns={"index": "time"})
    if "time" not in h4.columns:
        h4 = h4.rename(columns={h4.columns[0]: "time"})
    return h4


def run_trade_test(
    bars: pd.DataFrame,
    symbol: str = "TEST",
    params: Optional[StrategyParams] = None,
    risk_amount: float = 100.0,
    min_bars: int = 50,
    h4_bars: Optional[pd.DataFrame] = None,
) -> Dict[str, Any]:
    """
    Replay bars: on each closed bar, evaluate signal; if open, simulate stages on subsequent closes.
    One position at a time for Phase 1 harness simplicity.
    """
    params = params or StrategyParams()
    qc = check_bars_quality(bars, min_bars=min_bars)
    if not qc.ok:
        return {
            "ok": False,
            "rejected": True,
            "reasons": qc.issues,
            "metrics": {},
            "trades": [],
        }

    df = bars.copy().reset_index(drop=True)
    df["time"] = pd.to_datetime(df["time"])
    h4 = h4_bars if h4_bars is not None else _resample_h4(df)

    trades: List[Dict[str, Any]] = []
    open_sim: Optional[StageSimulator] = None
    seen = set()
    # Need enough history for SMAs — warm-up uses full prefix when evaluating at i
    start_i = max(params.atr_period + 2, max(params.sma_periods) + 2, 40)

    for i in range(start_i, len(df) - 1):
        window = df.iloc[: i + 1].copy()
        # H4 available up to current time
        h4_window = h4[h4["time"] <= window["time"].iloc[-1]].copy()
        if len(h4_window) < 25:
            continue

        if open_sim is not None and not open_sim.trade.closed:
            # Advance with the just-closed bar close (window.iloc[-1] is closed when we are at i
            # and next forming bar exists — use close of bar i)
            px = float(df.iloc[i]["close"])
            open_sim.step(px)
            if open_sim.trade.closed:
                trades.append(asdict(open_sim.trade))
                open_sim = None
            continue

        signal = evaluate_atr_signal(
            symbol=symbol,
            df_primary=window,
            df_h4=h4_window,
            params=params,
            seen_keys=seen,
            use_closed_bar=True,
        )
        if signal is None:
            continue

        state = open_trade_state(signal, params, lot_size=0.0)
        lot = calculate_lot_size(signal.entry_price, state.stop_loss, risk_amount)
        if lot < 0.01:
            continue
        state.original_lot_size = lot
        state.remaining_lot_size = lot
        open_sim = StageSimulator(state)

    if open_sim is not None:
        trades.append(asdict(open_sim.trade))

    closed = [t for t in trades if t.get("closed")]
    metrics = {
        "signals_or_trades": len(trades),
        "closed_trades": len(closed),
        "sl_exits": sum(1 for t in closed if t.get("close_reason") == "sl"),
        "tp_exits": sum(1 for t in closed if str(t.get("close_reason", "")).startswith("tp")),
        "bars": len(df),
    }
    return {
        "ok": True,
        "rejected": False,
        "reasons": [],
        "metrics": metrics,
        "trades": trades,
        "params": params.to_dict(),
    }
