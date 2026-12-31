"""Multi-stage TP / SL state machine shared by live monitoring and harness sim."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from tradingagent.domain.models import TradeState


@dataclass
class StageEvent:
    kind: str  # sl | tp1 | tp2 | tp3 | tp4
    price: float
    lot_closed: float
    new_sl: Optional[float]


def _tp_action(trade: TradeState, tp_level: int) -> Tuple[float, Optional[float]]:
    """Return (lot_to_close, new_sl)."""
    if tp_level == 1:
        return round(trade.remaining_lot_size / 2, 2), trade.entry_price
    if tp_level == 2:
        return round(trade.remaining_lot_size / 2, 2), trade.tp_1
    if tp_level == 3:
        return round(trade.remaining_lot_size / 2, 2), trade.tp_2
    # tp 4 — close remainder
    return trade.remaining_lot_size, None


def apply_price_tick(trade: TradeState, price: float) -> List[StageEvent]:
    """
    Advance trade state for one price observation.
    Mutates trade in place. Returns events that fired this tick.
    """
    if trade.closed:
        return []

    events: List[StageEvent] = []
    buy = trade.direction == 0

    # Stop loss
    if (buy and price <= trade.stop_loss) or (not buy and price >= trade.stop_loss):
        lot = trade.remaining_lot_size
        trade.remaining_lot_size = 0.0
        trade.closed = True
        trade.close_reason = "sl"
        ev = StageEvent(kind="sl", price=price, lot_closed=lot, new_sl=None)
        events.append(ev)
        trade.events.append({"kind": ev.kind, "price": price, "lot_closed": lot})
        return events

    def hit_tp(level: int, level_price: float, already: bool) -> bool:
        if already:
            return False
        if buy:
            return price >= level_price
        return price <= level_price

    for level, attr, hit_attr in (
        (1, "tp_1", "tp_1_hit"),
        (2, "tp_2", "tp_2_hit"),
        (3, "tp_3", "tp_3_hit"),
        (4, "tp_4", "tp_4_hit"),
    ):
        # Only allow sequential TP progression
        if level == 2 and not trade.tp_1_hit:
            break
        if level == 3 and not trade.tp_2_hit:
            break
        if level == 4 and not trade.tp_3_hit:
            break

        if hit_tp(level, getattr(trade, attr), getattr(trade, hit_attr)):
            lot_to_close, new_sl = _tp_action(trade, level)
            setattr(trade, hit_attr, True)
            trade.remaining_lot_size = round(trade.remaining_lot_size - lot_to_close, 4)
            trade.current_stage = level
            if new_sl is not None:
                trade.stop_loss = new_sl
            if level == 4 or trade.remaining_lot_size <= 0:
                trade.remaining_lot_size = 0.0
                trade.closed = True
                trade.close_reason = f"tp{level}"
            ev = StageEvent(kind=f"tp{level}", price=price, lot_closed=lot_to_close, new_sl=new_sl)
            events.append(ev)
            trade.events.append(
                {"kind": ev.kind, "price": price, "lot_closed": lot_to_close, "new_sl": new_sl}
            )
            # Only one TP stage per tick (matches live sequential checks)
            break

    return events


class StageSimulator:
    """Bar-by-bar replay helper for harness trade-tests."""

    def __init__(self, trade: TradeState):
        self.trade = trade

    def step(self, price: float) -> List[StageEvent]:
        return apply_price_tick(self.trade, price)

    def run_prices(self, prices: List[float]) -> TradeState:
        for px in prices:
            self.step(px)
            if self.trade.closed:
                break
        return self.trade
