"""Hybrid backtest smoke test with a tiny synthetic series + fake ML."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from tradingbot.domain.models import StrategyParams
from tradingbot.research.backtest import run_hybrid_backtest
from tradingbot.research.features import FEATURE_COLUMNS


@dataclass
class AlwaysAccept:
    threshold: float = 0.5
    feature_names: list = None

    def __post_init__(self):
        if self.feature_names is None:
            self.feature_names = list(FEATURE_COLUMNS)

    def accept(self, X_row, direction: int):
        return True, 0.9 if direction == 0 else 0.1

    # duck-type unused predict
    def predict_proba(self, X):
        return np.full(len(np.asarray(X)), 0.9)


def _bars(n=250):
    times = pd.date_range("2024-06-01", periods=n, freq="5min")
    rng = np.random.default_rng(1)
    close = 100 + np.cumsum(rng.normal(0, 0.15, n))
    # inject a few ATR spikes
    for idx in (80, 120, 180, 220):
        close[idx] = close[idx - 1] + 3.0
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    high = np.maximum(open_, close) + 0.05
    low = np.minimum(open_, close) - 0.05
    vol = np.full(n, 150.0)
    for idx in (80, 120, 180, 220):
        vol[idx] = 2000.0
    return pd.DataFrame(
        {"time": times, "open": open_, "high": high, "low": low, "close": close, "tick_volume": vol}
    )


def test_hybrid_backtest_runs():
    params = StrategyParams(
        atr_period=14,
        atr_multiplier_min=1.0,
        atr_multiplier_max=50.0,
        max_sma_distance_std=100.0,
        trend_slope_threshold=0.0,
        volume_ma_mult=1.2,
        sma_periods=(5, 10, 20),
        tp_multipliers=(1.5, 3.0, 5.0, 8.0),
        atr_multiplier_sl=2.0,
    )
    result = run_hybrid_backtest(
        _bars(),
        AlwaysAccept(),
        symbol="TEST",
        params=params,
        min_bars=50,
        round_trip_cost=0.0001,
    )
    assert result["ok"] is True
    assert "metrics" in result
    assert "trades" in result.get("metrics") or result["metrics"]["trades"] >= 0
