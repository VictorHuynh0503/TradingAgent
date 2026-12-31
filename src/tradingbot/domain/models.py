"""Shared domain models — no I/O."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class StrategyParams:
    """Canonical strategy / risk parameters (live == harness)."""

    atr_period: int = 14
    atr_multiplier_min: float = 1.75
    atr_multiplier_max: float = 4.0
    atr_multiplier_sl: float = 3.0
    max_sma_distance_std: float = 3.0
    atr_h4_slope_threshold: float = 0.0
    trend_slope_threshold: float = 0.02
    volume_ma_mult: float = 1.5
    volume_ma_period: int = 20
    sma_periods: Tuple[int, int, int] = (432, 864, 1728)
    tp_multipliers: Tuple[float, float, float, float] = (3.0, 8.0, 12.0, 20.0)
    h4_slope_lookback: int = 20
    h4_atr_slope_lookback: int = 5

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Signal:
    symbol: str
    direction: int  # 0 BUY, 1 SELL
    time: Any
    entry_price: float
    signal_candle_open: float
    candle_range: float
    atr: float
    atr_ratio: float
    rvol: float
    sma_values: List[float]
    sma_distance_std: float
    trend_slope_pct: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TradeLevels:
    stop_loss: float
    tp_1: float
    tp_2: float
    tp_3: float
    tp_4: float


@dataclass
class TradeState:
    direction: int
    entry_price: float
    original_lot_size: float
    remaining_lot_size: float
    stop_loss: float
    tp_1: float
    tp_2: float
    tp_3: float
    tp_4: float
    current_stage: int = 0
    tp_1_hit: bool = False
    tp_2_hit: bool = False
    tp_3_hit: bool = False
    tp_4_hit: bool = False
    atr: float = 0.0
    closed: bool = False
    close_reason: Optional[str] = None
    events: List[Dict[str, Any]] = field(default_factory=list)
