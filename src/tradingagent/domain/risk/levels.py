"""Stop-loss / take-profit level construction and simple lot sizing."""

from __future__ import annotations

from tradingagent.domain.models import Signal, StrategyParams, TradeLevels, TradeState


def build_trade_levels(signal: Signal, params: StrategyParams) -> TradeLevels:
    stop_range = params.atr_multiplier_sl * signal.atr
    entry = signal.entry_price
    open_px = signal.signal_candle_open
    cr = signal.candle_range
    m = params.tp_multipliers

    if signal.direction == 0:  # BUY
        return TradeLevels(
            stop_loss=open_px - stop_range,
            tp_1=entry + cr * m[0],
            tp_2=entry + cr * m[1],
            tp_3=entry + cr * m[2],
            tp_4=entry + cr * m[3],
        )
    return TradeLevels(
        stop_loss=open_px + stop_range,
        tp_1=entry - cr * m[0],
        tp_2=entry - cr * m[1],
        tp_3=entry - cr * m[2],
        tp_4=entry - cr * m[3],
    )


def calculate_lot_size(entry_price: float, stop_loss: float, risk_amount: float) -> float:
    """Simple risk / price-distance lot size (matches legacy MT5Core behaviour)."""
    price_diff = abs(entry_price - stop_loss)
    if price_diff == 0:
        return 0.0
    return round(risk_amount / price_diff, 2)


def open_trade_state(signal: Signal, params: StrategyParams, lot_size: float) -> TradeState:
    levels = build_trade_levels(signal, params)
    return TradeState(
        direction=signal.direction,
        entry_price=signal.entry_price,
        original_lot_size=lot_size,
        remaining_lot_size=lot_size,
        stop_loss=levels.stop_loss,
        tp_1=levels.tp_1,
        tp_2=levels.tp_2,
        tp_3=levels.tp_3,
        tp_4=levels.tp_4,
        atr=signal.atr,
    )
