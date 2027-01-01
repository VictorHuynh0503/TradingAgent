"""Unit tests for research features, labels, walk-forward, classifier."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tradingbot.domain.models import StrategyParams
from tradingbot.research.features import FEATURE_COLUMNS, build_feature_matrix
from tradingbot.research.labels import create_binary_labels
from tradingbot.research.walk_forward import walk_forward_splits


def _ohlc(n: int = 300, start: float = 100.0) -> pd.DataFrame:
    times = pd.date_range("2024-01-01", periods=n, freq="5min")
    close = start + np.cumsum(np.random.default_rng(0).normal(0, 0.2, n))
    open_ = close - 0.05
    high = np.maximum(open_, close) + 0.1
    low = np.minimum(open_, close) - 0.1
    return pd.DataFrame(
        {
            "time": times,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "tick_volume": np.full(n, 200.0),
        }
    )


def _h4(n: int = 80) -> pd.DataFrame:
    times = pd.date_range("2024-01-01", periods=n, freq="4h")
    close = np.linspace(100, 120, n)
    return pd.DataFrame(
        {
            "time": times,
            "open": close - 0.2,
            "high": close + 0.3,
            "low": close - 0.3,
            "close": close,
            "tick_volume": np.full(n, 1000.0),
        }
    )


def test_build_feature_matrix_has_expected_columns():
    params = StrategyParams(sma_periods=(5, 10, 20), atr_period=14, volume_ma_period=20)
    feats = build_feature_matrix(_ohlc(), _h4(), params)
    assert feats is not None
    for col in FEATURE_COLUMNS:
        assert col in feats.columns
    assert len(feats) == len(_ohlc())
    # Early rows may be NaN due to rolling windows; later rows should be finite
    tail = feats[FEATURE_COLUMNS].iloc[-50:]
    assert np.isfinite(tail.to_numpy()).all()


def test_binary_labels_drop_neutral_and_align():
    prices = np.array([100.0, 100.0, 101.5, 99.0, 100.5, 102.0, 98.5, 100.0])
    labels = create_binary_labels(prices, horizon=2, threshold=0.01)
    assert len(labels) == len(prices)
    # Last horizon bars are NaN
    assert np.isnan(labels[-2:]).all()
    # Clear up move 100 -> 101.5 over horizon 2 from idx 0? roll: fwd = prices[i+h]/prices[i]-1
    # idx0: 101.5/100-1 = 0.015 -> 1
    assert labels[0] == 1.0
    # idx2: 100.5/101.5-1 ≈ -0.01 -> borderline; idx3: 102/99-1 > 0.01 -> 1
    assert labels[3] == 1.0


def test_walk_forward_splits_respect_gap():
    splits = list(walk_forward_splits(n_samples=200, train_size=50, test_size=10, step_size=10, gap=5))
    assert splits
    for train_idx, test_idx in splits:
        assert train_idx[-1] + 1 + 5 == test_idx[0]
        assert len(train_idx) == 50
        assert len(test_idx) == 10


def test_classifier_save_load_roundtrip(tmp_path: Path):
    pytest.importorskip("xgboost")
    pytest.importorskip("joblib")
    from tradingbot.research.classifier import SignalClassifierArtifact, train_classifier

    rng = np.random.default_rng(42)
    X = rng.normal(size=(200, len(FEATURE_COLUMNS)))
    y = (X[:, 0] + X[:, 1] > 0).astype(int)
    artifact = train_classifier(
        X,
        y,
        feature_names=list(FEATURE_COLUMNS),
        model_params={"n_estimators": 20, "max_depth": 2},
    )
    assert 0.0 <= artifact.threshold <= 1.0
    out = tmp_path / "bundle"
    artifact.save(out)
    assert (out / "model.joblib").exists()
    assert (out / "threshold.json").exists()
    assert (out / "params.yaml").exists()
    assert (out / "features.json").exists()
    loaded = SignalClassifierArtifact.load(out)
    probs = loaded.predict_proba(X[:5])
    assert probs.shape == (5,)
    assert np.all((probs >= 0) & (probs <= 1))
