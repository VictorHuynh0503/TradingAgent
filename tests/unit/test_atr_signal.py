import numpy as np
import pandas as pd

from tradingagent.domain.models import StrategyParams
from tradingagent.domain.strategy.atr_signal import evaluate_atr_signal


def _make_frames(n=200, spike_at=-2):
    """Synthetic primary + H4 frames with a large bullish candle on the closed bar."""
    times = pd.date_range("2024-01-01", periods=n, freq="5min")
    close = np.linspace(100, 110, n)
    open_ = close - 0.05
    high = close + 0.1
    low = close - 0.1
    vol = np.full(n, 100.0)

    # Completed bar (iloc[-2] when use_closed_bar): large bullish range + high volume
    idx = n + spike_at if spike_at < 0 else spike_at
    open_[idx] = 110.0
    close[idx] = 116.0  # range 6
    high[idx] = 116.5
    low[idx] = 109.5
    vol[idx] = 5000

    # Forming bar (ignored when use_closed_bar=True)
    open_[-1] = 116.0
    close[-1] = 116.05
    high[-1] = 116.1
    low[-1] = 115.9
    vol[-1] = 100

    primary = pd.DataFrame(
        {
            "time": times,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "tick_volume": vol,
        }
    )

    # Mild uptrend H4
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


def test_evaluate_signal_finds_spike():
    primary, h4 = _make_frames()
    params = StrategyParams(
        atr_period=14,
        atr_multiplier_min=1.5,
        atr_multiplier_max=20.0,
        max_sma_distance_std=50.0,
        trend_slope_threshold=0.0,
        volume_ma_mult=1.5,
        sma_periods=(5, 10, 20),
    )
    sig = evaluate_atr_signal("TEST", primary, h4, params, seen_keys=set(), use_closed_bar=True)
    assert sig is not None
    assert sig.direction == 0
    assert sig.atr_ratio >= params.atr_multiplier_min


def test_closed_bar_not_forming_bar():
    primary, h4 = _make_frames()
    # Make forming bar the only huge candle — should NOT signal with use_closed_bar
    primary.loc[primary.index[-1], ["open", "close", "high", "low", "tick_volume"]] = [
        110.0,
        120.0,
        121.0,
        109.0,
        9000,
    ]
    # Flatten closed bar
    primary.loc[primary.index[-2], ["open", "close", "high", "low", "tick_volume"]] = [
        110.0,
        110.1,
        110.2,
        109.9,
        100,
    ]
    params = StrategyParams(
        atr_period=14,
        atr_multiplier_min=1.5,
        atr_multiplier_max=20.0,
        max_sma_distance_std=50.0,
        sma_periods=(5, 10, 20),
        volume_ma_mult=1.5,
    )
    sig = evaluate_atr_signal("TEST", primary, h4, params, use_closed_bar=True)
    assert sig is None
