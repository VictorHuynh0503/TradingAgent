"""Tests for ATR-gate + ML hybrid signal decisions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from tradingbot.domain.models import Signal, StrategyParams
from tradingbot.domain.strategy.hybrid_signal import HybridDecision, evaluate_hybrid_signal
from tradingbot.research.features import FEATURE_COLUMNS


def _make_frames(n=200, spike_at=-2):
    times = pd.date_range("2024-01-01", periods=n, freq="5min")
    close = np.linspace(100, 110, n)
    open_ = close - 0.05
    high = close + 0.1
    low = close - 0.1
    vol = np.full(n, 100.0)
    idx = n + spike_at if spike_at < 0 else spike_at
    open_[idx] = 110.0
    close[idx] = 116.0
    high[idx] = 116.5
    low[idx] = 109.5
    vol[idx] = 5000
    open_[-1] = 116.0
    close[-1] = 116.05
    high[-1] = 116.1
    low[-1] = 115.9
    vol[-1] = 100
    primary = pd.DataFrame(
        {"time": times, "open": open_, "high": high, "low": low, "close": close, "tick_volume": vol}
    )
    h4_n = 40
    h4_times = pd.date_range("2024-01-01", periods=h4_n, freq="4h")
    h4_close = np.linspace(100, 112, h4_n)
    h4 = pd.DataFrame(
        {
            "time": h4_times,
            "open": h4_close - 0.2,
            "high": h4_close + 0.3,
            "low": h4_close - 0.3,
            "close": h4_close,
            "tick_volume": np.full(h4_n, 1000.0),
        }
    )
    return primary, h4


@dataclass
class FakeArtifact:
    threshold: float = 0.6
    feature_names: list = None
    p_up: float = 0.8

    def __post_init__(self):
        if self.feature_names is None:
            self.feature_names = list(FEATURE_COLUMNS)

    def accept(self, X_row, direction: int):
        p_up = self.p_up
        if direction == 0:
            return p_up >= self.threshold, p_up
        return (1.0 - p_up) >= self.threshold, p_up


def _params() -> StrategyParams:
    return StrategyParams(
        atr_period=14,
        atr_multiplier_min=1.5,
        atr_multiplier_max=20.0,
        max_sma_distance_std=50.0,
        trend_slope_threshold=0.0,
        volume_ma_mult=1.5,
        sma_periods=(5, 10, 20),
    )


def test_hybrid_rejects_when_gate_fails():
    primary, h4 = _make_frames()
    # Remove spike so ATR gate fails
    primary.loc[primary.index[-2], ["open", "close", "high", "low", "tick_volume"]] = [
        110.0,
        110.05,
        110.1,
        109.9,
        100.0,
    ]
    decision = evaluate_hybrid_signal(
        "TEST",
        primary,
        h4,
        _params(),
        FakeArtifact(p_up=0.99),
        feature_row=np.zeros(len(FEATURE_COLUMNS)),
        seen_keys=set(),
    )
    assert decision.signal is None
    assert decision.reason == "gate_reject"


def test_hybrid_rejects_low_probability():
    primary, h4 = _make_frames()
    decision = evaluate_hybrid_signal(
        "TEST",
        primary,
        h4,
        _params(),
        FakeArtifact(p_up=0.4, threshold=0.6),
        feature_row=np.zeros(len(FEATURE_COLUMNS)),
        seen_keys=set(),
    )
    assert decision.signal is None
    assert decision.reason == "ml_reject"
    assert decision.p_up == 0.4


def test_hybrid_accepts_when_gate_and_ml_agree():
    primary, h4 = _make_frames()
    decision = evaluate_hybrid_signal(
        "TEST",
        primary,
        h4,
        _params(),
        FakeArtifact(p_up=0.85, threshold=0.6),
        feature_row=np.zeros(len(FEATURE_COLUMNS)),
        seen_keys=set(),
    )
    assert decision.signal is not None
    assert isinstance(decision.signal, Signal)
    assert decision.signal.direction == 0
    assert decision.reason == "accept"
    assert decision.p_up == 0.85


def test_hybrid_rejects_direction_disagreement():
    primary, h4 = _make_frames()
    # Bullish gate (direction 0) but model strongly favors down
    decision = evaluate_hybrid_signal(
        "TEST",
        primary,
        h4,
        _params(),
        FakeArtifact(p_up=0.1, threshold=0.6),
        feature_row=np.zeros(len(FEATURE_COLUMNS)),
        seen_keys=set(),
    )
    assert decision.signal is None
    assert decision.reason == "ml_reject"
