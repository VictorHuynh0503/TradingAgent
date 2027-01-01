"""Hybrid entry: ATR domain gate, then ML probability threshold."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Protocol, Sequence, Set

import numpy as np
import pandas as pd

from tradingbot.domain.models import Signal, StrategyParams
from tradingbot.domain.strategy.atr_signal import evaluate_atr_signal


class SupportsMlAccept(Protocol):
    threshold: float

    def accept(self, X_row: Any, direction: int) -> tuple[bool, float]:
        ...


@dataclass
class HybridDecision:
    signal: Optional[Signal]
    reason: str
    p_up: Optional[float] = None
    gate_signal: Optional[Signal] = None


def evaluate_hybrid_signal(
    symbol: str,
    df_primary: pd.DataFrame,
    df_h4: pd.DataFrame,
    params: StrategyParams,
    artifact: SupportsMlAccept,
    feature_row: Optional[Sequence[float] | np.ndarray] = None,
    seen_keys: Optional[Set[str]] = None,
    use_closed_bar: bool = True,
) -> HybridDecision:
    """
    Run ATR gate first; if it fires, require ML probability for that direction.
    """
    gate = evaluate_atr_signal(
        symbol,
        df_primary,
        df_h4,
        params,
        seen_keys=None,  # defer de-dupe until ML accept
        use_closed_bar=use_closed_bar,
    )
    if gate is None:
        return HybridDecision(signal=None, reason="gate_reject")

    if feature_row is None:
        return HybridDecision(
            signal=None,
            reason="missing_features",
            gate_signal=gate,
        )

    accepted, p_up = artifact.accept(feature_row, gate.direction)
    if not accepted:
        return HybridDecision(
            signal=None,
            reason="ml_reject",
            p_up=p_up,
            gate_signal=gate,
        )

    if seen_keys is not None:
        key = f"{symbol}_{gate.time}"
        if key in seen_keys:
            return HybridDecision(signal=None, reason="duplicate", p_up=p_up, gate_signal=gate)
        seen_keys.add(key)

    return HybridDecision(signal=gate, reason="accept", p_up=p_up, gate_signal=gate)
