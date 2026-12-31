import numpy as np
import pandas as pd

from tradingagent.domain.features import calculate_lsr_slope
from tradingagent.domain.models import Signal, StrategyParams
from tradingagent.domain.risk.levels import build_trade_levels, calculate_lot_size
from tradingagent.domain.risk.stages import StageSimulator, apply_price_tick
from tradingagent.domain.risk.levels import open_trade_state


def test_lsr_slope_positive():
    y = np.arange(10, dtype=float)
    assert calculate_lsr_slope(y, 10) > 0


def test_lot_size():
    assert calculate_lot_size(100.0, 90.0, 100.0) == 10.0
    assert calculate_lot_size(100.0, 100.0, 100.0) == 0.0


def test_build_trade_levels_buy():
    params = StrategyParams(atr_multiplier_sl=2.0, tp_multipliers=(1.0, 2.0, 3.0, 4.0))
    sig = Signal(
        symbol="X",
        direction=0,
        time=None,
        entry_price=110.0,
        signal_candle_open=100.0,
        candle_range=10.0,
        atr=5.0,
        atr_ratio=2.0,
        rvol=2.0,
        sma_values=[100, 99, 98],
        sma_distance_std=1.0,
    )
    levels = build_trade_levels(sig, params)
    assert levels.stop_loss == 100.0 - 10.0
    assert levels.tp_1 == 120.0


def test_stage_tp1_moves_sl_to_be():
    params = StrategyParams(atr_multiplier_sl=2.0, tp_multipliers=(1.0, 2.0, 3.0, 4.0))
    sig = Signal(
        symbol="X",
        direction=0,
        time=None,
        entry_price=100.0,
        signal_candle_open=100.0,
        candle_range=10.0,
        atr=5.0,
        atr_ratio=2.0,
        rvol=2.0,
        sma_values=[],
        sma_distance_std=0.0,
    )
    trade = open_trade_state(sig, params, lot_size=1.0)
    events = apply_price_tick(trade, 110.0)  # hits TP1
    assert any(e.kind == "tp1" for e in events)
    assert trade.tp_1_hit
    assert trade.stop_loss == 100.0
    assert trade.remaining_lot_size == 0.5


def test_stage_simulator_sl():
    params = StrategyParams(atr_multiplier_sl=1.0, tp_multipliers=(10, 20, 30, 40))
    sig = Signal(
        symbol="X",
        direction=0,
        time=None,
        entry_price=100.0,
        signal_candle_open=100.0,
        candle_range=1.0,
        atr=5.0,
        atr_ratio=2.0,
        rvol=2.0,
        sma_values=[],
        sma_distance_std=0.0,
    )
    trade = open_trade_state(sig, params, lot_size=1.0)
    sim = StageSimulator(trade)
    sim.run_prices([99.0, 90.0])
    assert trade.closed
    assert trade.close_reason == "sl"
