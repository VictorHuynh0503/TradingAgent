"""Hybrid ATR+ML trading bot: dry-run or live orders with a visible process trail."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import MetaTrader5 as mt5
import pandas as pd

from tradingbot.adapters.mt5 import MAGIC_NUMBER, MT5Core
from tradingbot.adapters.telegram import TelegramBot
from tradingbot.domain.models import Signal, StrategyParams
from tradingbot.domain.risk.levels import build_trade_levels, open_trade_state
from tradingbot.domain.risk.stages import StageSimulator
from tradingbot.domain.strategy.hybrid_signal import evaluate_hybrid_signal
from tradingbot.harness.journal import ResearchJournal
from tradingbot.research.classifier import SignalClassifierArtifact
from tradingbot.research.features import FEATURE_COLUMNS, build_feature_matrix

logger = logging.getLogger(__name__)


@dataclass
class ProcessTrail:
    """In-memory + console + file process log for automation steps after run.bat."""

    events: List[Dict[str, Any]] = field(default_factory=list)
    jsonl_path: Optional[Path] = None
    text_path: Optional[Path] = None

    def __post_init__(self) -> None:
        if self.jsonl_path is not None:
            self.jsonl_path = Path(self.jsonl_path)
            self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        if self.text_path is not None:
            self.text_path = Path(self.text_path)
            self.text_path.parent.mkdir(parents=True, exist_ok=True)

    def step(self, kind: str, message: str, details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        import json

        event = {
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            "kind": kind,
            "message": message,
            "details": details or {},
        }
        self.events.append(event)
        line = self.format_event(event)
        # Immediate console population for the operator watching run.bat
        print(line, flush=True)
        logger.info("[%s] %s | details=%s", kind, message.replace("\n", " | "), event["details"])
        if self.jsonl_path is not None:
            with self.jsonl_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event, default=str) + "\n")
        if self.text_path is not None:
            with self.text_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        return event

    @staticmethod
    def format_event(event: Dict[str, Any]) -> str:
        details = event.get("details") or {}
        extra = ""
        if details:
            pairs = ", ".join(f"{k}={v}" for k, v in details.items())
            extra = f" | {pairs}"
        return f"[{event['ts_utc']}] [{event['kind']}] {event['message']}{extra}"

    def format_latest(self) -> str:
        if not self.events:
            return ""
        return self.format_event(self.events[-1])

    def banner(self, title: str, lines: List[str]) -> None:
        print("", flush=True)
        print("=" * 72, flush=True)
        print(title, flush=True)
        print("=" * 72, flush=True)
        for line in lines:
            print(line, flush=True)
        print("=" * 72, flush=True)
        print("", flush=True)
        self.step("banner", title, {"lines": lines})


class HybridTradingBot:
    """
    Poll MT5 bars → ATR gate + ML → open/manage trades.

    live_orders=False: simulate stages only (dry-run).
    live_orders=True: send real MT5 orders and adjust SL/TP on the broker.
    """

    def __init__(
        self,
        symbol: str,
        artifact_dir: str | Path = "models/btcusd_m5",
        risk_amount: float = 100.0,
        timeframe: str = "M5",
        params: Optional[StrategyParams] = None,
        telegram_bot: Optional[TelegramBot] = None,
        mt5_core: Optional[MT5Core] = None,
        poll_seconds: float = 5.0,
        journal: Optional[ResearchJournal] = None,
        live_orders: bool = False,
        fixed_lots: Optional[float] = None,
        continuous: bool = True,
        flip: bool = False,
    ):
        self.symbol = symbol
        self.risk_amount = risk_amount
        self.timeframe = timeframe
        self.params = params or StrategyParams(sma_periods=(48, 96, 192))
        self.telegram_bot = telegram_bot
        self.mt5_core = mt5_core or MT5Core()
        self.poll_seconds = poll_seconds
        self.live_orders = bool(live_orders)
        self.fixed_lots = fixed_lots
        self.continuous = bool(continuous)
        self.flip = bool(flip)
        mode_tag = "live" if self.live_orders else "dry"
        self.journal = journal or ResearchJournal(path=f"data/hybrid_{mode_tag}_journal.jsonl")
        log_stem = f"logs/hybrid_{mode_tag}_{symbol.lower()}_{timeframe.lower()}"
        self.trail = ProcessTrail(
            jsonl_path=Path(f"{log_stem}_process.jsonl"),
            text_path=Path(f"{log_stem}_process.log"),
        )
        self.running = False
        self.seen_keys: Set[str] = set()
        self.open_sim: Optional[StageSimulator] = None
        self.active_ticket: Optional[int] = None
        self.active_trade: Optional[Dict[str, Any]] = None
        self._last_skip_reason: Optional[str] = None
        self._last_status_log_ts: float = 0.0
        self._last_watch_action: Optional[str] = None
        self._last_watch_trail_ts: float = 0.0
        # Continuous watch: print a dashboard line every poll
        self._status_every_sec: float = 0.0 if continuous else max(30.0, float(poll_seconds) * 2)
        self._cycle_count: int = 0
        self._trades_opened: int = 0
        self._trades_closed: int = 0
        self.artifact = SignalClassifierArtifact.load(artifact_dir)
        strat = (self.artifact.params or {}).get("strategy") or {}
        if strat:
            self.params = StrategyParams(
                atr_period=int(strat.get("atr_period", self.params.atr_period)),
                atr_multiplier_min=float(strat.get("atr_multiplier_min", self.params.atr_multiplier_min)),
                atr_multiplier_max=float(strat.get("atr_multiplier_max", self.params.atr_multiplier_max)),
                atr_multiplier_sl=float(strat.get("atr_multiplier_sl", self.params.atr_multiplier_sl)),
                max_sma_distance_std=float(
                    strat.get("max_sma_distance_std", self.params.max_sma_distance_std)
                ),
                volume_ma_mult=float(strat.get("volume_ma_mult", self.params.volume_ma_mult)),
                sma_periods=tuple(strat.get("sma_periods") or self.params.sma_periods),
                tp_multipliers=tuple(strat.get("tp_multipliers") or self.params.tp_multipliers),
            )

    def _notify(self, text: str) -> None:
        if self.telegram_bot:
            try:
                self.telegram_bot.send_message(text)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Telegram notify failed: %s", exc)

    def _fetch_frames(self) -> tuple[Optional[pd.DataFrame], Optional[pd.DataFrame]]:
        tf = self.mt5_core.resolve_timeframe(self.timeframe)
        primary = self.mt5_core.get_price_data(self.symbol, timeframe=tf, count=2000)
        h4_tf = self.mt5_core.resolve_timeframe("H4")
        h4 = self.mt5_core.get_price_data(self.symbol, timeframe=h4_tf, count=500)
        if primary is None or primary.empty or h4 is None or h4.empty:
            return None, None
        primary = primary.copy()
        h4 = h4.copy()
        primary["time"] = pd.to_datetime(primary["time"])
        h4["time"] = pd.to_datetime(h4["time"])
        return primary, h4

    def _feature_row_for_closed_bar(self, primary: pd.DataFrame, h4: pd.DataFrame) -> Optional[Any]:
        feats = build_feature_matrix(primary, h4, self.params)
        if feats is None or len(feats) < 3:
            return None
        row = feats.iloc[-2][FEATURE_COLUMNS]
        if row.isna().any():
            return None
        return row.to_numpy(dtype=float)

    def _tick_quote(self) -> Dict[str, Optional[float]]:
        tick = None
        if hasattr(self.mt5_core, "get_tick"):
            try:
                tick = self.mt5_core.get_tick(self.symbol)
            except Exception:  # noqa: BLE001
                tick = None
        if tick is None:
            return {"bid": None, "ask": None, "mid": None}
        bid = float(getattr(tick, "bid", 0) or 0) or None
        ask = float(getattr(tick, "ask", 0) or 0) or None
        mid = None
        if bid is not None and ask is not None:
            mid = (bid + ask) / 2.0
        elif ask is not None:
            mid = ask
        elif bid is not None:
            mid = bid
        return {"bid": bid, "ask": ask, "mid": mid}

    def _side_scores(self, feature_row: Optional[Any]) -> Dict[str, Any]:
        """BUY/SELL ML probabilities for continuous watch (no gate required)."""
        if feature_row is None:
            return {"p_up": None, "p_down": None, "buy_ok": False, "sell_ok": False}
        p_up = float(self.artifact.predict_proba(feature_row)[0])
        p_down = 1.0 - p_up
        thr = float(self.artifact.threshold)
        return {
            "p_up": p_up,
            "p_down": p_down,
            "buy_ok": p_up >= thr,
            "sell_ok": p_down >= thr,
            "threshold": thr,
        }

    def _print_watch_line(self, primary: pd.DataFrame, h4: pd.DataFrame) -> None:
        """Compact real-time BUY/SELL line so run.bat live is watchable."""
        quote = self._tick_quote()
        feature_row = self._feature_row_for_closed_bar(primary, h4)
        scores = self._side_scores(feature_row)
        closed_bar = str(primary["time"].iloc[-2]) if len(primary) >= 2 else "?"
        gate = evaluate_hybrid_signal(
            self.symbol,
            primary,
            h4,
            self.params,
            self.artifact,
            feature_row=feature_row,
            seen_keys=None,
            use_closed_bar=True,
        )
        if self.active_trade and self.open_sim and not self.open_sim.trade.closed:
            side = "BUY" if self.active_trade.get("direction") == 0 else "SELL"
            action = f"HOLD_{side}"
            entry = self.active_trade.get("entry_price")
            ticket = self.active_ticket
        elif gate.signal is not None:
            action = "ENTER_BUY" if gate.signal.direction == 0 else "ENTER_SELL"
            entry = gate.signal.entry_price
            ticket = None
        else:
            action = f"WAIT({gate.reason})"
            entry = None
            ticket = None

        p_up = scores.get("p_up")
        p_down = scores.get("p_down")
        line = (
            f"[watch] {self.symbol} | bid={quote['bid']} ask={quote['ask']} | "
            f"BUY_p={None if p_up is None else round(p_up, 3)} "
            f"SELL_p={None if p_down is None else round(p_down, 3)} "
            f"thr={scores.get('threshold', self.artifact.threshold)} | "
            f"bar={closed_bar} | action={action} | "
            f"ticket={ticket} entry={entry} | "
            f"cycles={self._cycle_count} opened={self._trades_opened} closed={self._trades_closed}"
        )
        # Console every poll (real-time watch); trail only on action change or ~15s
        print(line, flush=True)
        logger.info(line)
        now = time.time()
        action_changed = action != self._last_watch_action
        due = (now - self._last_watch_trail_ts) >= max(15.0, float(self.poll_seconds) * 3)
        if action_changed or due:
            self.trail.step(
                "watch",
                line,
                {
                    "bid": quote["bid"],
                    "ask": quote["ask"],
                    "p_up": p_up,
                    "p_down": p_down,
                    "action": action,
                    "ticket": ticket,
                    "entry_price": entry,
                    "gate_reason": gate.reason,
                },
            )
            self._last_watch_trail_ts = now
            self._last_watch_action = action

    def _maybe_flip(self, primary: pd.DataFrame, h4: pd.DataFrame) -> None:
        """If flip enabled and opposite side is strongly favored, close and reverse."""
        if not self.flip or self.open_sim is None or self.open_sim.trade.closed:
            return
        if self.active_trade is None:
            return
        feature_row = self._feature_row_for_closed_bar(primary, h4)
        scores = self._side_scores(feature_row)
        if scores.get("p_up") is None:
            return
        direction = int(self.active_trade["direction"])
        thr = float(self.artifact.threshold)
        # Require opposite side clearly above threshold
        if direction == 0 and scores["p_down"] >= thr + 0.05:
            want = 1
        elif direction == 1 and scores["p_up"] >= thr + 0.05:
            want = 0
        else:
            return
        quote = self._tick_quote()
        px = quote["mid"] or float(primary["close"].iloc[-1])
        self.trail.step(
            "flip",
            f"Opposite edge detected — closing ticket={self.active_ticket} to reverse",
            {"from_direction": direction, "to_direction": want, "p_up": scores["p_up"], "p_down": scores["p_down"]},
        )
        if self.live_orders and self.active_ticket is not None:
            lot = float(self.open_sim.trade.remaining_lot_size)
            self.mt5_core.close_position(self.active_ticket, self.symbol, lot)
        # Force simulator flat at current price
        self.open_sim.step(float(px))
        if not self.open_sim.trade.closed:
            self.open_sim.trade.closed = True
            self.open_sim.trade.close_reason = "flip"
            self.open_sim.trade.events.append(
                {"kind": "flip", "price": float(px), "lot_closed": self.open_sim.trade.remaining_lot_size}
            )
            self.open_sim.trade.remaining_lot_size = 0.0
        # Let _maybe_manage finalize close bookkeeping on next call; finalize here for immediacy
        self._finalize_close(float(px), reason="flip")
        # Allow immediate re-entry on new side by clearing duplicate key for current bar
        if len(primary) >= 2:
            bar_t = primary["time"].iloc[-2]
            self.seen_keys.discard(f"{self.symbol}_{bar_t}")

    def _finalize_close(self, exit_price: float, reason: Optional[str] = None) -> None:
        if self.open_sim is None:
            return
        direction = int(self.open_sim.trade.direction)
        entry = float((self.active_trade or {}).get("entry_price") or self.open_sim.trade.entry_price)
        reason = reason or self.open_sim.trade.close_reason or "close"
        fills = (self.active_trade or {}).get("fills") or []
        if not any(str(f.get("kind", "")).startswith("exit") for f in fills):
            self._record_fill(f"exit_{reason}", float(exit_price), float(self.open_sim.trade.original_lot_size or 0))
            fills = (self.active_trade or {}).get("fills") or []
        exit_fills = [f for f in fills if str(f.get("kind", "")).startswith("exit")]
        approx_pnl = round(
            sum(self._signed_pnl(entry, f["price"], f["lot"], direction) for f in exit_fills),
            5,
        ) if exit_fills else self._signed_pnl(
            entry, exit_price, self.open_sim.trade.original_lot_size, direction
        )
        self.trail.step(
            "close",
            (
                f"Position closed | ticket={self.active_ticket} | reason={reason} | "
                f"entry_price={entry} | exit_price={exit_price} | approx_pnl={approx_pnl}"
            ),
            {
                "ticket": self.active_ticket,
                "exit_reason": reason,
                "entry_price": entry,
                "exit_price": float(exit_price),
                "approx_pnl": approx_pnl,
                "fills": fills,
                "continuous_next": self.continuous,
            },
        )
        self._trades_closed += 1
        if self.continuous:
            self.trail.step(
                "ready_next",
                "Continuous mode: scanning for next BUY/SELL opportunity",
                {"opened": self._trades_opened, "closed": self._trades_closed},
            )
        self.open_sim = None
        self.active_ticket = None
        self.active_trade = None

    def _reason_text(self, signal: Signal, p_up: Optional[float]) -> str:
        side = "BUY" if signal.direction == 0 else "SELL"
        return (
            f"Trade reason: {side} {self.symbol} | "
            f"signal_bar={signal.time} | entry_plan=close_of_closed_bar@{signal.entry_price} | "
            f"ATR gate OK (atr_ratio={signal.atr_ratio:.2f}, rvol={signal.rvol:.2f}, "
            f"sma_dist_std={signal.sma_distance_std:.2f}, h4_slope%={signal.trend_slope_pct:.4f}) | "
            f"ML p_up={p_up if p_up is not None else 'n/a'} >= thr={self.artifact.threshold}"
        )

    def _levels_dict(self, levels) -> Dict[str, Any]:
        return {
            "stop_loss": round(float(levels.stop_loss), 5),
            "tp1": round(float(levels.tp_1), 5),
            "tp2": round(float(levels.tp_2), 5),
            "tp3": round(float(levels.tp_3), 5),
            "tp4": round(float(levels.tp_4), 5),
        }

    def _log_execution_plan(self, signal: Signal, levels, p_up: Optional[float], live: bool) -> None:
        side = "BUY" if signal.direction == 0 else "SELL"
        plan = {
            "mode": "LIVE" if live else "DRY",
            "symbol": self.symbol,
            "side": side,
            "execute_at": "market_next_tick_after_signal",
            "signal_bar_time": str(signal.time),
            "planned_entry": float(signal.entry_price),
            "signal_candle_open": float(signal.signal_candle_open),
            "candle_range": float(signal.candle_range),
            "atr": float(signal.atr),
            **self._levels_dict(levels),
            "risk_usd": self.risk_amount,
            "ml_p_up": p_up,
            "ml_threshold": self.artifact.threshold,
            "exit_plan": (
                "TP1 close ~50% + SL->BE; TP2 close ~50% rem + SL->TP1; "
                "TP3 close ~50% rem + SL->TP2; TP4 flatten remainder; SL hit closes all"
            ),
        }
        self.trail.step(
            "plan",
            (
                f"Execution plan for {side} {self.symbol}: enter near {signal.entry_price}, "
                f"SL={levels.stop_loss}, TP1={levels.tp_1}, TP2={levels.tp_2}, "
                f"TP3={levels.tp_3}, TP4={levels.tp_4}"
            ),
            plan,
        )

    def _log_status(self, primary: pd.DataFrame, force: bool = False) -> None:
        now = time.time()
        if not force and (now - self._last_status_log_ts) < self._status_every_sec:
            return
        self._last_status_log_ts = now
        closed_bar_time = str(primary["time"].iloc[-2]) if len(primary) >= 2 else None
        forming_bar_time = str(primary["time"].iloc[-1])
        price = float(primary["close"].iloc[-1])

        if self.open_sim is not None and not self.open_sim.trade.closed and self.active_trade:
            trade = self.open_sim.trade
            tps = self.active_trade.get("tps") or [trade.tp_1, trade.tp_2, trade.tp_3, trade.tp_4]
            details = {
                "state": "MANAGING_POSITION",
                "symbol": self.symbol,
                "ticket": self.active_ticket,
                "side": "BUY" if trade.direction == 0 else "SELL",
                "entry_price": trade.entry_price,
                "entry": trade.entry_price,
                "exit_price": None,
                "current_price": price,
                "stop_loss": trade.stop_loss,
                "tp1": tps[0],
                "tp2": tps[1],
                "tp3": tps[2],
                "tp4": tps[3],
                "stage": trade.current_stage,
                "remaining_lot": trade.remaining_lot_size,
                "dist_to_sl": round(abs(price - float(trade.stop_loss)), 5),
                "dist_to_next_tp": None,
                "forming_bar_time": forming_bar_time,
                "waiting_for": "price to hit SL or next TP stage; then adjust SL / partial close",
            }
            # Next unhit TP
            for i, hit in enumerate((trade.tp_1_hit, trade.tp_2_hit, trade.tp_3_hit, trade.tp_4_hit), start=1):
                if not hit:
                    tp_px = float(tps[i - 1])
                    details["next_tp"] = f"TP{i}"
                    details["dist_to_next_tp"] = round(abs(price - tp_px), 5)
                    break
            self.trail.step(
                "wait",
                (
                    f"Managing open trade ticket={self.active_ticket}: "
                    f"price={price} SL={trade.stop_loss} stage={trade.current_stage}"
                ),
                details,
            )
            return

        self.trail.step(
            "wait",
            (
                f"Waiting for hybrid signal on {self.symbol} {self.timeframe}: "
                f"evaluating closed bar {closed_bar_time}; forming bar {forming_bar_time}"
            ),
            {
                "state": "WAITING_SIGNAL",
                "symbol": self.symbol,
                "timeframe": self.timeframe,
                "evaluate_closed_bar_time": closed_bar_time,
                "forming_bar_time": forming_bar_time,
                "current_price": price,
                "ml_threshold": self.artifact.threshold,
                "last_skip_reason": self._last_skip_reason,
                "waiting_for": (
                    "closed M5 bar that passes ATR/volume/SMA/H4 gate AND ML probability threshold; "
                    "then market order at next tick with planned SL/TP stages"
                ),
                "atr_gate": {
                    "atr_min": self.params.atr_multiplier_min,
                    "atr_max": self.params.atr_multiplier_max,
                    "volume_ma_mult": self.params.volume_ma_mult,
                    "max_sma_std": self.params.max_sma_distance_std,
                },
            },
        )

    def _place_live_order(self, signal: Signal, levels, p_up: Optional[float]) -> bool:
        order_type = mt5.ORDER_TYPE_BUY if signal.direction == 0 else mt5.ORDER_TYPE_SELL
        tick = self.mt5_core.get_tick(self.symbol)
        price = (tick.ask if order_type == mt5.ORDER_TYPE_BUY else tick.bid) if tick else signal.entry_price
        info = self.mt5_core.get_symbol_info(self.symbol)
        min_lot = (info.volume_min if info is not None else None) or 0.01

        if self.fixed_lots is not None:
            lot_size = self.mt5_core.normalize_volume(self.symbol, float(self.fixed_lots))
        else:
            lot_size = self.mt5_core.calc_lot_from_risk(
                self.symbol, signal.entry_price, levels.stop_loss, self.risk_amount
            )
        lot_size = self.mt5_core.fit_volume_to_margin(self.symbol, order_type, lot_size, price)
        if lot_size < min_lot:
            self.trail.step("error", f"Lot too small / no margin: {lot_size}", {"min_lot": min_lot})
            return False

        self.trail.step(
            "order_submit",
            f"Submitting LIVE {('BUY' if signal.direction == 0 else 'SELL')} order",
            {
                "planned_entry_price": round(float(price), 5),
                "lot": lot_size,
                "sl": round(levels.stop_loss, 5),
                "tp1": round(levels.tp_1, 5),
                "tp2": round(levels.tp_2, 5),
                "tp3": round(levels.tp_3, 5),
                "tp4": round(levels.tp_4, 5),
            },
        )
        result = self.mt5_core.send_order(
            self.symbol,
            order_type,
            lot_size,
            stop_loss=levels.stop_loss,
            comment="Hybrid_ML_ATR",
            magic=MAGIC_NUMBER,
        )
        if not result or result.retcode != mt5.TRADE_RETCODE_DONE:
            err = getattr(result, "comment", None) or mt5.last_error()
            self.trail.step("error", f"Order failed: {err}", {"retcode": getattr(result, "retcode", None)})
            return False

        ticket = (
            self.mt5_core.find_position_ticket(
                self.symbol, magic=MAGIC_NUMBER, preferred_order=result.order
            )
            or result.order
        )
        actual_entry = result.price or price
        filled = getattr(result, "volume", None) or lot_size
        self.mt5_core.modify_position(ticket, self.symbol, levels.stop_loss, None)

        state = open_trade_state(signal, self.params, lot_size=float(filled))
        state.entry_price = float(actual_entry)
        self.open_sim = StageSimulator(state)
        self.active_ticket = int(ticket)
        self.active_trade = {
            "ticket": int(ticket),
            "direction": signal.direction,
            "entry_price": float(actual_entry),
            "entry": float(actual_entry),
            "lot": float(filled),
            "sl": levels.stop_loss,
            "tps": [levels.tp_1, levels.tp_2, levels.tp_3, levels.tp_4],
            "p_up": p_up,
            "fills": [
                {
                    "kind": "entry",
                    "price": float(actual_entry),
                    "lot": float(filled),
                    "ticket": int(ticket),
                }
            ],
        }
        msg = (
            f"LIVE ORDER OPENED ticket={ticket} "
            f"{'BUY' if signal.direction == 0 else 'SELL'} {self.symbol} "
            f"entry_price={actual_entry} lot={filled}"
        )
        self.trail.step(
            "order_open",
            msg,
            {
                "ticket": ticket,
                "entry_price": float(actual_entry),
                "exit_price": None,
                "sl": levels.stop_loss,
                "tp1": levels.tp_1,
                "tp2": levels.tp_2,
                "tp3": levels.tp_3,
                "tp4": levels.tp_4,
                "lot": float(filled),
                "p_up": p_up,
                "follow": f"MT5 Toolbox → Trade → ticket {ticket}",
            },
        )
        self._trades_opened += 1
        self._notify(f"🚀 {msg}\n{self._reason_text(signal, p_up)}")
        self.journal.append({"type": "live_open", "trade": self.active_trade, "reason": self._reason_text(signal, p_up)})
        return True

    def _open_dry(self, signal: Signal, levels, p_up: Optional[float]) -> None:
        info = self.mt5_core.get_symbol_info(self.symbol) if hasattr(self.mt5_core, "get_symbol_info") else None
        min_lot = (info.volume_min if info is not None else None) or 0.01
        if self.fixed_lots is not None and hasattr(self.mt5_core, "normalize_volume"):
            lot = self.mt5_core.normalize_volume(self.symbol, float(self.fixed_lots))
        elif hasattr(self.mt5_core, "calc_lot_from_risk"):
            try:
                lot = self.mt5_core.calc_lot_from_risk(
                    self.symbol, signal.entry_price, levels.stop_loss, self.risk_amount
                )
            except Exception:  # noqa: BLE001
                lot = max(min_lot, 0.01)
        else:
            price_diff = abs(signal.entry_price - levels.stop_loss) or 1.0
            lot = max(min_lot, round(self.risk_amount / price_diff, 2))

        state = open_trade_state(signal, self.params, lot_size=float(lot))
        self.open_sim = StageSimulator(state)
        self.active_ticket = None
        self.active_trade = {
            "ticket": None,
            "direction": signal.direction,
            "entry_price": float(signal.entry_price),
            "entry": float(signal.entry_price),
            "lot": lot,
            "sl": levels.stop_loss,
            "tps": [levels.tp_1, levels.tp_2, levels.tp_3, levels.tp_4],
            "p_up": p_up,
            "fills": [
                {
                    "kind": "entry",
                    "price": float(signal.entry_price),
                    "lot": float(lot),
                    "ticket": None,
                }
            ],
        }
        side = "BUY" if signal.direction == 0 else "SELL"
        self.trail.step(
            "order_open",
            f"DRY-RUN WOULD OPEN {side} {self.symbol} entry_price={signal.entry_price} lot={lot}",
            {
                "entry_price": float(signal.entry_price),
                "exit_price": None,
                "sl": levels.stop_loss,
                "tp1": levels.tp_1,
                "tp2": levels.tp_2,
                "tp3": levels.tp_3,
                "tp4": levels.tp_4,
                "lot": lot,
                "p_up": p_up,
            },
        )
        self._notify(
            f"[DRY-RUN] WOULD OPEN {side} {self.symbol}\n{self._reason_text(signal, p_up)}\n"
            f"SL={levels.stop_loss} TP1={levels.tp_1} TP2={levels.tp_2} TP3={levels.tp_3} TP4={levels.tp_4}"
        )
        self._trades_opened += 1
        self.journal.append({"type": "dry_open", "trade": self.active_trade})

    def _maybe_open(self, primary: pd.DataFrame, h4: pd.DataFrame) -> None:
        if self.open_sim is not None and not self.open_sim.trade.closed:
            return
        if self.live_orders and self.active_ticket is not None:
            return

        feature_row = self._feature_row_for_closed_bar(primary, h4)
        if feature_row is None:
            return

        decision = evaluate_hybrid_signal(
            self.symbol,
            primary,
            h4,
            self.params,
            self.artifact,
            feature_row=feature_row,
            seen_keys=self.seen_keys,
            use_closed_bar=True,
        )
        if decision.signal is None:
            self._last_skip_reason = decision.reason
            detail = {
                "reason": decision.reason,
                "p_up": decision.p_up,
                "ml_threshold": self.artifact.threshold,
                "gate_signal": None if decision.gate_signal is None else {
                    "direction": decision.gate_signal.direction,
                    "atr_ratio": decision.gate_signal.atr_ratio,
                    "entry_price": decision.gate_signal.entry_price,
                    "time": str(decision.gate_signal.time),
                },
                "meaning": {
                    "gate_reject": "ATR/volume/SMA/H4 filters failed on closed bar — keep waiting",
                    "ml_reject": "ATR gate passed but ML probability below threshold — skip",
                    "missing_features": "Feature row incomplete — wait for more bars",
                    "duplicate": "Already acted on this bar timestamp",
                }.get(decision.reason, "No entry this bar"),
            }
            # Log non-gate skips always; gate rejects at debug cadence via status wait
            if decision.reason != "gate_reject":
                self.trail.step("skip", f"No trade this bar: {decision.reason}", detail)
            return

        signal = decision.signal
        levels = build_trade_levels(signal, self.params)
        reason = self._reason_text(signal, decision.p_up)
        self._last_skip_reason = None
        self.trail.step(
            "reason",
            reason,
            {
                "atr_ratio": round(signal.atr_ratio, 4),
                "rvol": round(signal.rvol, 4),
                "p_up": decision.p_up,
                "threshold": self.artifact.threshold,
                "signal_bar_time": str(signal.time),
                "planned_entry": signal.entry_price,
                **self._levels_dict(levels),
            },
        )
        self._log_execution_plan(signal, levels, decision.p_up, live=self.live_orders)

        if self.live_orders:
            self._place_live_order(signal, levels, decision.p_up)
        else:
            self._open_dry(signal, levels, decision.p_up)

    def _record_fill(self, kind: str, price: float, lot: float) -> None:
        if self.active_trade is None:
            return
        fills = self.active_trade.setdefault("fills", [])
        fills.append(
            {
                "kind": kind,
                "price": float(price),
                "lot": float(lot),
                "ticket": self.active_ticket,
            }
        )

    def _signed_pnl(self, entry: float, exit_price: float, lot: float, direction: int) -> float:
        signed = 1.0 if direction == 0 else -1.0
        return round(signed * (float(exit_price) - float(entry)) * float(lot), 5)

    def _apply_broker_stage(self, ev) -> None:
        """Mirror stage simulator events onto the live MT5 position."""
        if not self.live_orders or self.active_ticket is None:
            return
        ticket = self.active_ticket
        entry = float((self.active_trade or {}).get("entry_price") or self.open_sim.trade.entry_price)
        direction = int(self.open_sim.trade.direction)
        if ev.kind == "sl":
            self._record_fill("exit_sl", float(ev.price), float(ev.lot_closed))
            self.trail.step(
                "sl_hit",
                f"Stop loss exit ticket={ticket} exit_price={ev.price}",
                {
                    "ticket": ticket,
                    "entry_price": entry,
                    "exit_price": float(ev.price),
                    "lot_closed": ev.lot_closed,
                    "approx_pnl": self._signed_pnl(entry, ev.price, ev.lot_closed, direction),
                },
            )
            return
        if ev.kind.startswith("tp") and ev.lot_closed > 0:
            ok = self.mt5_core.close_position(ticket, self.symbol, float(ev.lot_closed))
            self._record_fill(f"exit_{ev.kind}", float(ev.price), float(ev.lot_closed))
            self.trail.step(
                "tp_adjust",
                f"{ev.kind.upper()} partial close ticket={ticket} exit_price={ev.price}",
                {
                    "ticket": ticket,
                    "entry_price": entry,
                    "exit_price": float(ev.price),
                    "lot_closed": ev.lot_closed,
                    "ok": ok,
                    "new_sl": ev.new_sl,
                    "approx_pnl": self._signed_pnl(entry, ev.price, ev.lot_closed, direction),
                },
            )
            if ev.new_sl is not None:
                mod_ok = self.mt5_core.modify_position(ticket, self.symbol, float(ev.new_sl), None)
                self.trail.step(
                    "sl_adjust",
                    f"Stop loss moved to {ev.new_sl} on ticket={ticket}",
                    {
                        "ok": mod_ok,
                        "entry_price": entry,
                        "new_sl": ev.new_sl,
                        "ticket": ticket,
                    },
                )
                self._notify(f"🛠️ SL adjusted → {ev.new_sl} | {ev.kind} on #{ticket}")

    def _maybe_manage(self, primary: pd.DataFrame) -> None:
        if self.open_sim is None or self.open_sim.trade.closed:
            return
        # Prefer live tick for faster SL/TP reaction while watching continuously
        quote = self._tick_quote()
        px = float(quote["mid"] if quote["mid"] is not None else primary["close"].iloc[-1])
        events = self.open_sim.step(px)
        entry = float((self.active_trade or {}).get("entry_price") or self.open_sim.trade.entry_price)
        direction = int(self.open_sim.trade.direction)
        last_exit_price = None
        for ev in events:
            last_exit_price = float(ev.price)
            if not self.live_orders:
                self._record_fill(f"exit_{ev.kind}", float(ev.price), float(ev.lot_closed))
            self.trail.step(
                "stage",
                f"Stage {ev.kind} entry_price={entry} exit_price={ev.price}",
                {
                    "ticket": self.active_ticket,
                    "entry_price": entry,
                    "exit_price": float(ev.price),
                    "lot_closed": ev.lot_closed,
                    "new_sl": ev.new_sl,
                    "approx_pnl": self._signed_pnl(entry, ev.price, ev.lot_closed, direction),
                },
            )
            self._apply_broker_stage(ev)
            self.journal.append(
                {
                    "type": "stage",
                    "live": self.live_orders,
                    "entry_price": entry,
                    "exit_price": float(ev.price),
                    "event": {
                        "kind": ev.kind,
                        "price": ev.price,
                        "lot_closed": ev.lot_closed,
                        "new_sl": ev.new_sl,
                    },
                }
            )
        if self.open_sim.trade.closed:
            exit_price = last_exit_price if last_exit_price is not None else px
            reason = self.open_sim.trade.close_reason
            ticket = self.active_ticket
            self._finalize_close(float(exit_price), reason=reason)
            self._notify(
                f"🛑 CLOSED {self.symbol} ticket={ticket}\n"
                f"entry_price={entry} exit_price={exit_price} reason={reason}"
            )
            self.journal.append(
                {
                    "type": "close",
                    "reason": reason,
                    "ticket": ticket,
                    "entry_price": entry,
                    "exit_price": float(exit_price),
                }
            )

    def run(self) -> None:
        ready, reason = self.mt5_core.ensure_trading_ready(self.symbol)
        if self.live_orders:
            if not ready:
                raise RuntimeError(reason)
        elif not ready:
            if not self.mt5_core.initialize():
                raise RuntimeError(reason)
            self.trail.step("warn", f"Trading not fully ready ({reason}); dry-run data mode")

        mode = "LIVE ORDERS" if self.live_orders else "DRY-RUN (no orders)"
        self.running = True
        self.trail.banner(
            f"HYBRID CONTINUOUS WATCH | {self.symbol} {self.timeframe} | {mode}",
            [
                f"Process JSONL : {self.trail.jsonl_path}",
                f"Process text  : {self.trail.text_path}",
                f"Journal       : {self.journal.path}",
                "Watch line each poll: bid/ask + BUY_p/SELL_p + action (ENTER/HOLD/WAIT)",
                "Cycle: WAIT → BUY/SELL entry → manage SL/TP → close → READY_NEXT → repeat",
                f"continuous={self.continuous} flip={self.flip} poll={self.poll_seconds}s",
                f"ML threshold={self.artifact.threshold} | risk=${self.risk_amount}",
                "Note: single-broker continuous edge hunting (not cross-exchange arbitrage).",
            ],
        )
        self.trail.step(
            "start",
            f"Hybrid bot started | {self.symbol} {self.timeframe} | {mode}",
            {
                "threshold": self.artifact.threshold,
                "risk": self.risk_amount,
                "continuous": self.continuous,
                "flip": self.flip,
                "poll_seconds": self.poll_seconds,
                "process_jsonl": str(self.trail.jsonl_path),
                "process_log": str(self.trail.text_path),
            },
        )
        self._notify(f"Hybrid continuous watch started: {self.symbol} {self.timeframe} [{mode}]")
        try:
            while self.running:
                try:
                    self._cycle_count += 1
                    primary, h4 = self._fetch_frames()
                    if primary is None:
                        self.trail.step("warn", "No bars; backing off")
                        time.sleep(max(self.poll_seconds, 5.0))
                        continue
                    self._print_watch_line(primary, h4)
                    self._maybe_manage(primary)
                    self._maybe_flip(primary, h4)
                    self._maybe_open(primary, h4)
                    if not self.continuous:
                        self._log_status(primary)
                except Exception as exc:  # noqa: BLE001
                    logger.exception("Hybrid loop error: %s", exc)
                    self.trail.step("error", f"Loop error: {exc}")
                    time.sleep(max(self.poll_seconds, 5.0))
                    continue
                time.sleep(self.poll_seconds)
        except KeyboardInterrupt:
            self.trail.step("stop", "Stopped by user (Ctrl+C)")
        finally:
            self.running = False
            self.mt5_core.shutdown()
            self.trail.step(
                "stop",
                f"Hybrid loop stopped for {self.symbol} | opened={self._trades_opened} closed={self._trades_closed}",
            )