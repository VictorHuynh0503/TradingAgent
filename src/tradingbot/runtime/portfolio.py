"""Pure helpers for portfolio close targets, trailing stops, and monitor commands."""

from __future__ import annotations

import logging
import queue
import sys
import threading
import time

logger = logging.getLogger(__name__)

_COMMAND_HELP = (
    "Commands: list | sl ticket price | tp ticket price | "
    "trail ticket points|off | close all|ticket|SYMBOL | quit"
)
_TELEGRAM_COMMANDS = ("/positions", "/sl", "/tp", "/trail", "/close", "/stopalgo")


def _stdin_reader(pending: queue.Queue, stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            line = sys.stdin.readline()
        except OSError:
            return
        if line == "" or stop.is_set():
            return
        pending.put(line)


class PortfolioManager:
    def __init__(self, mt5_core):
        self.mt5 = mt5_core
        self.trails: dict[int, int] = {}
        self._stop = False

    def close_target(self, raw_target: str) -> dict:
        kind, value = parse_close_target(raw_target)
        positions = list(self.mt5.get_positions() or [])
        selected = select_positions(positions, kind, value)
        if kind == "ticket" and not selected:
            return {"closed": [], "failed": [], "error": f"Ticket {value} not found"}
        if kind == "symbol" and not selected:
            return {"closed": [], "failed": [], "error": f"No open positions matching {value!r}"}
        closed, failed = [], []
        for pos in selected:
            ok = self.mt5.close_position(pos.ticket, pos.symbol, float(pos.volume))
            (closed if ok else failed).append(pos.ticket)
            if ok:
                self.trails.pop(pos.ticket, None)
        return {"closed": closed, "failed": failed, "error": None}

    def apply_trails(self) -> list[tuple[int, float]]:
        positions = list(self.mt5.get_positions() or [])
        open_tickets = {int(pos.ticket) for pos in positions}
        for ticket in list(self.trails):
            if ticket not in open_tickets:
                self.trails.pop(ticket, None)
        updated: list[tuple[int, float]] = []
        for pos in positions:
            ticket = int(pos.ticket)
            points = self.trails.get(ticket)
            if not points:
                continue
            tick = self.mt5.get_tick(pos.symbol)
            info = self.mt5.get_symbol_info(pos.symbol)
            if tick is None or info is None:
                continue
            point = float(getattr(info, "point", 0) or 0)
            if point <= 0:
                continue
            new_sl = trail_candidate_sl(
                side=int(pos.type),
                bid=float(tick.bid),
                ask=float(tick.ask),
                point=point,
                points=int(points),
                current_sl=float(getattr(pos, "sl", 0) or 0),
            )
            if new_sl is None:
                continue
            digits = getattr(info, "digits", None)
            if digits is not None:
                new_sl = round(float(new_sl), int(digits))
            tp = getattr(pos, "tp", None) or None
            if self.mt5.modify_position(ticket, pos.symbol, stop_loss=new_sl, take_profit=tp):
                updated.append((ticket, float(new_sl)))
        return updated

    def format_positions(self) -> str:
        positions = list(self.mt5.get_positions() or [])
        if not positions:
            return "No open positions"
        lines = ["ticket symbol side lots price sl tp profit"]
        for pos in positions:
            info = None
            try:
                info = self.mt5.get_symbol_info(pos.symbol)
            except Exception:
                logger.exception("symbol info failed for %s", getattr(pos, "symbol", ""))
            digits = 5
            if info is not None and getattr(info, "digits", None) is not None:
                digits = int(info.digits)
            side = "BUY" if int(getattr(pos, "type", 0) or 0) == 0 else "SELL"
            price = getattr(pos, "price_open", None)
            if price is None:
                price = getattr(pos, "price_current", 0.0)
            sl = float(getattr(pos, "sl", 0) or 0)
            tp = float(getattr(pos, "tp", 0) or 0)
            profit = float(getattr(pos, "profit", 0) or 0)
            lots = float(getattr(pos, "volume", 0) or 0)
            sl_text = f"{sl:.{digits}f}" if sl else "-"
            tp_text = f"{tp:.{digits}f}" if tp else "-"
            lines.append(
                f"{int(pos.ticket)} {pos.symbol} {side} {lots:.2f} "
                f"{float(price):.{digits}f} {sl_text} {tp_text} {profit:.2f}"
            )
        return "\n".join(lines)

    def execute_command(self, cmd: dict) -> str:
        kind = (cmd or {}).get("cmd")
        if kind == "error":
            message = (cmd or {}).get("message") or "bad command"
            return f"{message}\n{_COMMAND_HELP}"
        if kind == "list":
            return self.format_positions()
        if kind == "quit":
            self._stop = True
            return "Stopping monitor"
        if kind == "trail":
            ticket = int(cmd["ticket"])
            points = int(cmd["points"])
            if points <= 0:
                self.trails.pop(ticket, None)
                return f"Trail cleared for {ticket}"
            self.trails[ticket] = points
            return f"Trail set ticket {ticket} points {points}"
        if kind in ("sl", "tp"):
            return self._modify_sl_or_tp(kind, int(cmd["ticket"]), float(cmd["price"]))
        if kind == "close":
            result = self.close_target(str(cmd.get("target", "all")))
            parts = []
            if result.get("error"):
                parts.append(f"Error: {result['error']}")
            parts.append(f"Closed: {result.get('closed') or []}")
            if result.get("failed"):
                parts.append(f"Failed: {result['failed']}")
            return " ".join(parts)
        return f"unknown command\n{_COMMAND_HELP}"

    def _find_position(self, ticket: int):
        for pos in list(self.mt5.get_positions() or []):
            if int(pos.ticket) == int(ticket):
                return pos
        return None

    def _modify_sl_or_tp(self, kind: str, ticket: int, price: float) -> str:
        pos = self._find_position(ticket)
        if pos is None:
            return f"Ticket {ticket} not found"
        current_sl = getattr(pos, "sl", None) or None
        current_tp = getattr(pos, "tp", None) or None
        stop_loss = price if kind == "sl" else current_sl
        take_profit = price if kind == "tp" else current_tp
        ok = self.mt5.modify_position(
            ticket,
            pos.symbol,
            stop_loss=stop_loss,
            take_profit=take_profit,
        )
        if not ok:
            logger.error("modify_position rejected ticket=%s %s=%s", ticket, kind, price)
            return f"Failed to set {kind.upper()} on {ticket}"
        return f"Updated {ticket} SL={stop_loss} TP={take_profit}"

    def _register_telegram(self, telegram_bot, pending: queue.Queue) -> None:
        def handler(message):
            if isinstance(message, dict):
                text = str(message.get("text") or "")
            else:
                text = str(message or "")
            pending.put(text)

        add = getattr(telegram_bot, "add_command_handler", None)
        if callable(add):
            for command in _TELEGRAM_COMMANDS:
                add(command, handler)
        start = getattr(telegram_bot, "start_listening", None)
        if callable(start):
            start()

    def _reply_telegram(self, telegram_bot, line: str, reply: str) -> None:
        if telegram_bot is None:
            return
        stripped = (line or "").strip()
        if not stripped:
            return
        token = stripped.split(maxsplit=1)[0].lower()
        if token not in {command.lower() for command in _TELEGRAM_COMMANDS}:
            return
        send = getattr(telegram_bot, "send_message", None)
        if callable(send):
            send(reply)

    def run_monitor(self, telegram_bot=None, refresh_seconds: float = 3.0):
        """Poll every open position, apply point trails, and serve console plus Telegram commands."""
        pending: queue.Queue[str] = queue.Queue()
        if telegram_bot is not None:
            self._register_telegram(telegram_bot, pending)
        stop_reader = threading.Event()
        reader = threading.Thread(
            target=_stdin_reader,
            args=(pending, stop_reader),
            daemon=True,
        )
        reader.start()
        try:
            while not self._stop:
                while True:
                    try:
                        line = pending.get_nowait()
                    except queue.Empty:
                        break
                    reply = self.execute_command(parse_portfolio_command(line))
                    print(reply)
                    self._reply_telegram(telegram_bot, line, reply)
                try:
                    self.apply_trails()
                except Exception:
                    logger.exception("apply_trails failed")
                print(self.format_positions())
                time.sleep(refresh_seconds)
        except KeyboardInterrupt:
            self._stop = True
            logger.info("Monitor stopped by keyboard interrupt")
        finally:
            stop_reader.set()
            if telegram_bot is not None:
                stop = getattr(telegram_bot, "stop_listening", None)
                if callable(stop):
                    stop()


def parse_close_target(raw: str, default_symbol: str | None = None) -> tuple[str, str | int | None]:
    text = (raw or "").strip()
    if not text:
        if default_symbol:
            return ("symbol", default_symbol)
        return ("all", None)
    if text.lower() == "all":
        return ("all", None)
    if text.lower().startswith("symbol:"):
        symbol = text.split(":", 1)[1].strip()
        return ("symbol", symbol or (default_symbol or ""))
    if text.isdigit():
        return ("ticket", int(text))
    return ("symbol", text)


def select_positions(positions: list, kind: str, value) -> list:
    if kind == "all":
        return list(positions)
    if kind == "ticket":
        ticket = int(value)
        return [p for p in positions if int(p.ticket) == ticket]
    if kind == "symbol":
        symbol = str(value).casefold()
        return [p for p in positions if str(p.symbol).casefold() == symbol]
    return []


def trail_candidate_sl(
    *,
    side: int,
    bid: float,
    ask: float,
    point: float,
    points: int,
    current_sl: float,
) -> float | None:
    if points <= 0:
        return None
    distance = float(points) * float(point)
    if side == 0:
        candidate = float(bid) - distance
        if current_sl <= 0 or candidate > current_sl:
            return candidate
        return None
    if side == 1:
        candidate = float(ask) + distance
        if current_sl <= 0 or candidate < current_sl:
            return candidate
        return None
    return None


def parse_portfolio_command(line: str) -> dict:
    text = (line or "").strip()
    if text.startswith("/"):
        text = text[1:].strip()
    parts = text.split()
    if not parts:
        return {"cmd": "error", "message": "empty command"}
    cmd = parts[0].lower()
    cmd = {"positions": "list", "stopalgo": "quit"}.get(cmd, cmd)
    if cmd in ("list", "quit"):
        return {"cmd": cmd}
    if cmd in ("sl", "tp"):
        if len(parts) < 3:
            return {"cmd": "error", "message": f"{cmd} needs ticket and price"}
        try:
            return {"cmd": cmd, "ticket": int(parts[1]), "price": float(parts[2])}
        except ValueError:
            return {"cmd": "error", "message": f"bad {cmd} arguments"}
    if cmd == "trail":
        if len(parts) < 3:
            return {"cmd": "error", "message": "trail needs ticket and points"}
        try:
            ticket = int(parts[1])
        except ValueError:
            return {"cmd": "error", "message": "bad trail ticket"}
        token = parts[2].lower()
        if token in ("off", "0"):
            return {"cmd": "trail", "ticket": ticket, "points": 0}
        try:
            points = int(parts[2])
        except ValueError:
            return {"cmd": "error", "message": "bad trail points"}
        if points < 1:
            return {"cmd": "error", "message": "trail points must be >= 1"}
        return {"cmd": "trail", "ticket": ticket, "points": points}
    if cmd == "close":
        if len(parts) < 2:
            return {"cmd": "error", "message": "close needs all|ticket|SYMBOL"}
        target = " ".join(parts[1:])
        if target.lower() == "all":
            target = "all"
        return {"cmd": "close", "target": target}
    return {"cmd": "error", "message": f"unknown command: {cmd}"}
