"""Hybrid live bot: process trail + live vs dry order behavior."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

from tradingbot.research.classifier import train_classifier
from tradingbot.research.features import FEATURE_COLUMNS
from tradingbot.runtime.hybrid_bot import HybridTradingBot, ProcessTrail


@pytest.fixture
def artifact_dir(tmp_path: Path) -> Path:
    pytest.importorskip("xgboost")
    pytest.importorskip("joblib")
    rng = np.random.default_rng(0)
    X = rng.normal(size=(80, len(FEATURE_COLUMNS)))
    y = (X[:, 0] > 0).astype(int)
    y[0], y[1] = 0, 1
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


def test_process_trail_records_steps():
    trail = ProcessTrail()
    trail.step("signal", "ATR gate passed", {"atr_ratio": 2.1})
    assert len(trail.events) == 1
    assert trail.events[0]["kind"] == "signal"
    text = trail.format_latest()
    assert "ATR gate passed" in text


def test_dry_mode_never_sends_order(artifact_dir: Path):
    core = MagicMock()
    core.ensure_trading_ready.return_value = (True, "ok")
    core.resolve_timeframe.side_effect = lambda tf: tf
    core.send_order = MagicMock()
    bot = HybridTradingBot(
        symbol="BTCUSD",
        artifact_dir=artifact_dir,
        mt5_core=core,
        live_orders=False,
        telegram_bot=None,
    )
    assert bot.live_orders is False
    assert not core.send_order.called


def test_live_mode_calls_send_order_on_accept(artifact_dir: Path, monkeypatch):
    import MetaTrader5 as mt5
    from tradingbot.domain.models import Signal, StrategyParams
    from tradingbot.domain.strategy.hybrid_signal import HybridDecision

    core = MagicMock()
    core.ensure_trading_ready.return_value = (True, "ok")
    core.resolve_timeframe.side_effect = lambda tf: tf
    core.get_tick.return_value = MagicMock(ask=100.5, bid=100.4)
    core.get_symbol_info.return_value = MagicMock(digits=2, volume_min=0.01)
    core.normalize_volume.side_effect = lambda s, v: v
    core.calc_lot_from_risk.return_value = 0.01
    core.fit_volume_to_margin.side_effect = lambda *a, **k: 0.01
    result = MagicMock()
    result.retcode = mt5.TRADE_RETCODE_DONE
    result.order = 12345
    result.price = 100.5
    result.volume = 0.01
    core.send_order.return_value = result
    core.find_position_ticket.return_value = 12345
    core.modify_position.return_value = True

    n = 120
    times = pd.date_range("2024-01-01", periods=n, freq="5min")
    close = np.linspace(100, 110, n)
    primary = pd.DataFrame(
        {
            "time": times,
            "open": close - 0.05,
            "high": close + 0.1,
            "low": close - 0.1,
            "close": close,
            "tick_volume": np.full(n, 200.0),
        }
    )
    h4 = primary.iloc[::12].copy().reset_index(drop=True)

    sig = Signal(
        symbol="BTCUSD",
        direction=0,
        time=times[-2],
        entry_price=110.0,
        signal_candle_open=108.0,
        candle_range=2.0,
        atr=1.0,
        atr_ratio=2.0,
        rvol=2.5,
        sma_values=[100.0, 101.0, 102.0],
        sma_distance_std=1.0,
        trend_slope_pct=0.05,
    )

    bot = HybridTradingBot(
        symbol="BTCUSD",
        artifact_dir=artifact_dir,
        mt5_core=core,
        live_orders=True,
        telegram_bot=None,
        params=StrategyParams(sma_periods=(5, 10, 20)),
        poll_seconds=0.01,
    )
    bot._feature_row_for_closed_bar = lambda p, h: np.zeros(len(FEATURE_COLUMNS))  # type: ignore
    monkeypatch.setattr(
        "tradingbot.runtime.hybrid_bot.evaluate_hybrid_signal",
        lambda *a, **k: HybridDecision(signal=sig, reason="accept", p_up=0.9, gate_signal=sig),
    )

    bot._maybe_open(primary, h4)
    assert core.send_order.called
    kinds = [e["kind"] for e in bot.trail.events]
    assert "reason" in kinds
    assert "order_open" in kinds


def test_continuous_defaults_and_side_scores(artifact_dir: Path):
    core = MagicMock()
    core.ensure_trading_ready.return_value = (True, "ok")
    core.get_tick.return_value = MagicMock(bid=100.0, ask=100.2)
    bot = HybridTradingBot(
        symbol="BTCUSD",
        artifact_dir=artifact_dir,
        mt5_core=core,
        live_orders=False,
        telegram_bot=None,
        continuous=True,
        flip=True,
        poll_seconds=5.0,
    )
    assert bot.continuous is True
    assert bot.flip is True
    row = np.zeros(len(FEATURE_COLUMNS))
    scores = bot._side_scores(row)
    assert "p_up" in scores and "p_down" in scores
    assert scores["p_down"] == pytest.approx(1.0 - scores["p_up"])


def test_print_watch_line_emits_console(artifact_dir: Path, capsys):
    from tradingbot.domain.strategy.hybrid_signal import HybridDecision

    core = MagicMock()
    core.get_tick.return_value = MagicMock(bid=101.0, ask=101.2)
    bot = HybridTradingBot(
        symbol="BTCUSD",
        artifact_dir=artifact_dir,
        mt5_core=core,
        live_orders=False,
        telegram_bot=None,
        continuous=True,
    )
    n = 40
    times = pd.date_range("2024-01-01", periods=n, freq="5min")
    close = np.linspace(100, 105, n)
    primary = pd.DataFrame(
        {
            "time": times,
            "open": close - 0.05,
            "high": close + 0.1,
            "low": close - 0.1,
            "close": close,
            "tick_volume": np.full(n, 150.0),
        }
    )
    h4 = primary.iloc[::8].copy().reset_index(drop=True)
    bot._feature_row_for_closed_bar = lambda p, h: np.zeros(len(FEATURE_COLUMNS))  # type: ignore

    def _gate(*_a, **_k):
        return HybridDecision(signal=None, reason="atr_gate", p_up=0.4, gate_signal=None)

    import tradingbot.runtime.hybrid_bot as hb

    original = hb.evaluate_hybrid_signal
    hb.evaluate_hybrid_signal = _gate  # type: ignore
    try:
        bot._print_watch_line(primary, h4)
    finally:
        hb.evaluate_hybrid_signal = original  # type: ignore
    out = capsys.readouterr().out
    assert "[watch]" in out
    assert "BUY_p=" in out
    assert "SELL_p=" in out


def test_flip_closes_then_clears_position(artifact_dir: Path, monkeypatch):
    from tradingbot.domain.models import Signal, StrategyParams
    from tradingbot.domain.risk.levels import build_trade_levels, open_trade_state
    from tradingbot.domain.risk.stages import StageSimulator

    core = MagicMock()
    core.get_tick.return_value = MagicMock(bid=100.0, ask=100.2)
    core.close_position.return_value = True
    bot = HybridTradingBot(
        symbol="BTCUSD",
        artifact_dir=artifact_dir,
        mt5_core=core,
        live_orders=True,
        telegram_bot=None,
        continuous=True,
        flip=True,
        params=StrategyParams(sma_periods=(5, 10, 20)),
    )
    sig = Signal(
        symbol="BTCUSD",
        direction=0,
        time=pd.Timestamp("2024-01-01 00:00"),
        entry_price=100.0,
        signal_candle_open=99.0,
        candle_range=1.0,
        atr=1.0,
        atr_ratio=2.0,
        rvol=2.0,
        sma_values=[100.0, 101.0, 102.0],
        sma_distance_std=1.0,
        trend_slope_pct=0.01,
    )
    levels = build_trade_levels(sig, bot.params)
    state = open_trade_state(sig, bot.params, lot_size=0.01)
    bot.open_sim = StageSimulator(state)
    bot.active_ticket = 42
    bot.active_trade = {
        "direction": 0,
        "entry_price": 100.0,
        "fills": [{"kind": "entry", "price": 100.0, "lot": 0.01}],
    }
    bot._feature_row_for_closed_bar = lambda p, h: np.zeros(len(FEATURE_COLUMNS))  # type: ignore
    bot._side_scores = lambda row: {  # type: ignore
        "p_up": 0.2,
        "p_down": 0.8,
        "buy_ok": False,
        "sell_ok": True,
        "threshold": 0.55,
    }
    n = 30
    times = pd.date_range("2024-01-01", periods=n, freq="5min")
    close = np.full(n, 100.0)
    primary = pd.DataFrame(
        {
            "time": times,
            "open": close,
            "high": close + 0.1,
            "low": close - 0.1,
            "close": close,
            "tick_volume": np.full(n, 100.0),
        }
    )
    h4 = primary.iloc[::6].copy().reset_index(drop=True)
    bot._maybe_flip(primary, h4)
    assert core.close_position.called
    assert bot.open_sim is None
    assert bot.active_ticket is None
    assert any(e["kind"] == "flip" for e in bot.trail.events)
    assert any(e["kind"] == "ready_next" for e in bot.trail.events)
