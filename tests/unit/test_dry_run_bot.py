"""Dry-run bot must never call MT5 order APIs."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

from tradingbot.research.classifier import train_classifier
from tradingbot.research.features import FEATURE_COLUMNS
from tradingbot.runtime.dry_run_bot import DryRunBot


@pytest.fixture
def artifact_dir(tmp_path: Path) -> Path:
    pytest.importorskip("xgboost")
    pytest.importorskip("joblib")
    rng = np.random.default_rng(0)
    X = rng.normal(size=(80, len(FEATURE_COLUMNS)))
    y = (X[:, 0] > 0).astype(int)
    # ensure both classes
    y[0] = 0
    y[1] = 1
    art = train_classifier(
        X,
        y,
        feature_names=list(FEATURE_COLUMNS),
        model_params={"n_estimators": 10, "max_depth": 2},
        threshold=0.55,
        extra_params={"strategy": {"sma_periods": [5, 10, 20], "atr_period": 14}},
    )
    art.save(tmp_path / "art")
    return tmp_path / "art"


def test_dry_run_never_calls_order_send(artifact_dir: Path):
    core = MagicMock()
    core.ensure_trading_ready.return_value = (True, "ok")
    core.resolve_timeframe.side_effect = lambda tf: tf
    n = 120
    times = pd.date_range("2024-01-01", periods=n, freq="5min")
    close = np.linspace(100, 105, n)
    primary = pd.DataFrame(
        {
            "time": times,
            "open": close - 0.1,
            "high": close + 0.2,
            "low": close - 0.2,
            "close": close,
            "tick_volume": np.full(n, 200.0),
        }
    )
    h4 = primary.iloc[::12].copy().reset_index(drop=True)
    core.get_price_data.side_effect = [primary, h4, primary, h4]
    core.order_send = MagicMock()
    core.place_order = MagicMock()

    bot = DryRunBot(
        symbol="BTCUSD",
        artifact_dir=artifact_dir,
        mt5_core=core,
        telegram_bot=None,
        poll_seconds=0.01,
    )
    # Single iteration manually
    p, h = bot._fetch_frames()
    assert p is not None
    bot._maybe_open(p, h)
    bot._maybe_manage(p)

    assert not core.order_send.called
    assert not getattr(core, "place_order").called
    # DryRunBot must not expose an execute path that hits broker
    assert not hasattr(bot, "execute_trade")
