# ==================== live_trading_agent.py ====================
"""
Live trading agent - orchestrates all components
Single responsibility: Live trading execution and management
"""

import threading
import time
import logging
from typing import Dict, Any, Optional
<<<<<<< Updated upstream:src/tradingbot/runtime/live_bot.py
import MetaTrader5 as mt5

from tradingbot.adapters.mt5 import MT5Core, MAGIC_NUMBER
from tradingbot.adapters.telegram import TelegramBot
from tradingbot.domain.risk.levels import build_trade_levels
from tradingbot.domain.models import Signal, StrategyParams
from tradingbot.runtime.signal_analyzer import SignalAnalyzer
from tradingbot.runtime.charting import ChartGenerator
=======
from tradingagent.adapters.mt5 import MT5Core
from tradingagent.adapters.telegram import TelegramBot
from tradingagent.domain.risk.levels import build_trade_levels, calculate_lot_size
from tradingagent.domain.models import Signal, StrategyParams
from tradingagent.runtime.signal_analyzer import SignalAnalyzer
from tradingagent.runtime.charting import ChartGenerator
>>>>>>> Stashed changes:src/tradingagent/runtime/live_agent.py

logger = logging.getLogger(__name__)

class LiveTradingAgent:
    """Main trading agent with configurable risk management"""
    
    def __init__(self, symbol: str, risk_amount: float = 50.0, 
                 atr_multiplier_sl: float = 2.5,
                 tp_multipliers: tuple = (1.2,2,4,8),
                 timeframe: str = "M5",
                 telegram_bot: Optional[TelegramBot] = None,
                 fixed_lots: Optional[float] = None,
                 **signal_params):
        """
        Initialize live trading agent
        
        Args:
            symbol: Trading symbol
            risk_amount: Risk amount per trade in dollars (used when fixed_lots is None)
            atr_multiplier_sl: ATR multiplier for stop loss
            tp_multipliers: Tuple of candle range multipliers for TP levels (TP1, TP2, TP3)
            telegram_bot: Optional TelegramBot instance
            fixed_lots: If set, use this volume instead of risk-based sizing
            **signal_params: Additional parameters for SignalAnalyzer
        """
        self.symbol = symbol
        self.risk_amount = risk_amount
        self.atr_multiplier_sl = atr_multiplier_sl
        self.tp_multipliers = tp_multipliers
        self.timeframe = timeframe
        self.fixed_lots = fixed_lots
        self.running = False
        self.active_trades: Dict[int, Dict[str, Any]] = {}
        self._trades_lock = threading.Lock()
        
        # Initialize core components
        self.mt5_core = MT5Core()
        timeframe_const = self.mt5_core.resolve_timeframe(timeframe)
        self.signal_analyzer = SignalAnalyzer(self.mt5_core, timeframe=timeframe_const, **signal_params)
        self.telegram_bot = telegram_bot
        
        if self.telegram_bot:
            self.chart_generator = ChartGenerator(self.mt5_core, self.telegram_bot)
            self._setup_telegram_commands()
        
<<<<<<< Updated upstream:src/tradingbot/runtime/live_bot.py
        # Validate symbol + trading permissions (must show in MT5 Desktop)
        ready, reason = self.mt5_core.ensure_trading_ready(symbol)
        if not ready:
            raise ValueError(reason)
        logger.info(reason)
        logger.info(f"Live Trading Bot initialized for {symbol}")
=======
        # Validate symbol
        if not self.mt5_core.get_symbol_info(symbol):
            raise ValueError(f"Symbol {symbol} not found or not available")

        logger.info(f"Live Trading Agent initialized for {symbol}")
>>>>>>> Stashed changes:src/tradingagent/runtime/live_agent.py
    
    def _setup_telegram_commands(self):
        """Setup trading-specific Telegram commands"""
        if not self.telegram_bot:
            return

        self.telegram_bot.add_command_handler('/tradestatus', self._handle_trade_status)
        self.telegram_bot.add_command_handler('/stopalgo', self._handle_stop_algo)
        self.telegram_bot.add_command_handler('/close', self._handle_close)
        self.telegram_bot.add_command_handler('/balance', self._handle_balance)
        self.telegram_bot.add_command_handler('/trades', self._handle_active_trades)
        self.telegram_bot.add_command_handler('/status', self._handle_market_status)
        self.telegram_bot.add_command_handler('/charts', self._handle_charts)
    
    def _handle_trade_status(self, message):
        """Handle /tradestatus command"""
<<<<<<< HEAD:src/tradingagent/runtime/live_agent.py
        status = "🤖 Live Trading Agent Status\n\n"
=======
        with self._trades_lock:
            tracked = list(self.active_trades.items())

        status = "🤖 Live Trading Bot Status\n\n"
>>>>>>> ede4195f52c87767557e17713af22db598478bdc:src/tradingbot/runtime/live_bot.py
        status += f"Symbol: {self.symbol}\n"
        status += f"Risk per Trade: ${self.risk_amount}\n"
        status += f"Status: {'🟢 Running' if self.running else '🔴 Stopped'}\n"
        status += f"Active Trades: {len(tracked)}\n"
        
        if tracked:
            status += "\n📊 Active Trades:\n"
            for ticket, trade_info in tracked:
                direction_emoji = "🔺" if trade_info['direction'] == 0 else "🔻"
                direction_text = "BUY" if trade_info['direction'] == 0 else "SELL"
                status += f"  #{ticket} {direction_emoji} {direction_text} - Stage: {trade_info['current_stage']}\n"
        
        self.telegram_bot.send_message(status)

    def _handle_stop_algo(self, message):
        """Handle /stopalgo command"""
        if self.running:
            self.running = False
            self.telegram_bot.send_message("🛑 Trading algorithm stopped by user command")
        else:
            self.telegram_bot.send_message("ℹ️ Trading algorithm is already stopped")

    def close_active_trades(self) -> Dict[str, Any]:
        """Flatten all bot-tracked positions for this symbol. Does not touch untracked MT5 positions."""
        closed: list[int] = []
        failed: list[int] = []
        # Hold the lock across snapshot, close, and pop. Releasing it around
        # close_position would let monitor_trades close or drop the same ticket.
        with self._trades_lock:
            if not self.active_trades:
                empty = True
            else:
                empty = False
                for ticket, trade_info in list(self.active_trades.items()):
                    volume = float(trade_info.get("remaining_lot_size") or 0.0)
                    ok = self.mt5_core.close_position(ticket, self.symbol, volume)
                    if ok:
                        closed.append(ticket)
                        self.active_trades.pop(ticket, None)
                    else:
                        failed.append(ticket)
                        logger.error("Failed to close tracked ticket %s on %s", ticket, self.symbol)

        if empty:
            msg = f"ℹ️ No bot-tracked trades to close on {self.symbol}"
            logger.info(msg)
            if self.telegram_bot:
                self.telegram_bot.send_message(msg)
            return {"closed": [], "failed": [], "skipped_empty": True}

        summary = (
            f"🛑 Close done on {self.symbol}\n"
            f"Closed: {closed or 'none'}\n"
            f"Failed: {failed or 'none'}"
        )
        logger.info(summary.replace("\n", " | "))
        if self.telegram_bot:
            self.telegram_bot.send_message(summary)
        return {"closed": closed, "failed": failed, "skipped_empty": False}

    def _handle_close(self, message):
        """Handle /close — flatten bot-tracked trades immediately."""
        self.close_active_trades()
    
    def _handle_balance(self, message):
        """Handle /balance command"""
        account_info = self.mt5_core.get_account_info()
        if account_info:
            msg = f"💰 Account Info:\n"
            msg += f"Balance: ${account_info['balance']:.2f}\n"
            msg += f"Equity: ${account_info['equity']:.2f}\n"
            msg += f"Margin: ${account_info['margin']:.2f}\n"
            msg += f"Free Margin: ${account_info['free_margin']:.2f}"
            self.telegram_bot.send_message(msg)
        else:
            self.telegram_bot.send_message("❌ Failed to get account information")
    
    def _handle_active_trades(self, message):
        """Handle /trades command"""
        with self._trades_lock:
            tracked = [(ticket, dict(info)) for ticket, info in self.active_trades.items()]
        if not tracked:
            self.telegram_bot.send_message("📊 No active trades")
            return
        
        symbol_info = self.mt5_core.get_symbol_info(self.symbol)
        digits = symbol_info.digits if symbol_info else 5
        
        msg = "📊 Active Trades Details:\n\n"
        
        for ticket, trade_info in tracked:
            direction_emoji = "🔺" if trade_info['direction'] == 0 else "🔻"
            direction_text = "BUY" if trade_info['direction'] == 0 else "SELL"
            
            msg += f"#{ticket} {direction_emoji} {direction_text}\n"
            msg += f"Entry: {trade_info['entry_price']:.{digits}f}\n"
            msg += f"Stage: {trade_info['current_stage']}\n"
            msg += f"Remaining: {trade_info['remaining_lot_size']:.2f} lots\n"
            msg += f"SL: {trade_info['stop_loss']:.{digits}f}\n"
            
            # Show TP status
            for i in range(1, 4):
                tp_key = f'tp_{i}'
                hit_key = f'tp_{i}_hit'
                
                if trade_info[hit_key]:
                    msg += f"✅ TP{i} Hit\n"
                elif i == 1 or (i == 2 and trade_info['tp_1_hit']) or (i == 3 and trade_info['tp_2_hit']):
                    msg += f"🎯 TP{i}: {trade_info[tp_key]:.{digits}f}\n"
            
            msg += "\n"
        
        self.telegram_bot.send_message(msg)
    
    def _handle_market_status(self, message):
        """Handle /status command"""
        status = "📊 Market Status:\n\n"
        status += self.signal_analyzer.get_market_status(self.symbol)
        self.telegram_bot.send_message(status)
    
    def _handle_charts(self, message):
        """Handle /charts command"""
        if self.chart_generator:
            self.chart_generator.generate_all_sma_charts([self.symbol])
        else:
            self.telegram_bot.send_message("❌ Chart generation not available")
    
    def check_for_signals(self) -> Optional[Dict[str, Any]]:
        """Check for trading signals"""
        return self.signal_analyzer.check_atr_signal(self.symbol)

    def build_market_signal(self, direction: int) -> Dict[str, Any]:
        """Build a market entry from current MT5 data (no ATR filter wait). direction: 0 BUY, 1 SELL."""
        if direction not in (0, 1):
            raise ValueError(f"Invalid direction: {direction}")

        tf = self.mt5_core.resolve_timeframe(self.timeframe)
        df = self.mt5_core.get_price_data(self.symbol, timeframe=tf, count=100)
        if df is None or len(df) < 20:
            raise RuntimeError(f"Not enough price data for {self.symbol} to open trade")

        atr = self.mt5_core.calculate_atr(df, period=14)
        if atr is None or atr <= 0:
            raise RuntimeError(f"ATR unavailable for {self.symbol}")

        tick = self.mt5_core.get_tick(self.symbol)
        if tick is None:
            raise RuntimeError(f"No tick for {self.symbol}")

        last = df.iloc[-1]
        candle_open = float(last["open"])
        candle_close = float(last["close"])
        candle_range = abs(candle_close - candle_open)
        if candle_range <= 0:
            candle_range = float(atr) * 0.25

        entry_price = float(tick.ask if direction == 0 else tick.bid)
        return {
            "symbol": self.symbol,
            "direction": direction,
            "time": last["time"],
            "entry_price": entry_price,
            "signal_candle_open": candle_open,
            "candle_range": candle_range,
            "atr": float(atr),
            "atr_ratio": candle_range / float(atr) if atr else 0.0,
            "rvol": 0.0,
            "sma_values": [],
            "sma_distance_std": 0.0,
        }

    def build_market_buy_signal(self) -> Dict[str, Any]:
        return self.build_market_signal(0)

    def open_and_track(self, direction: int) -> bool:
        side = "BUY" if direction == 0 else "SELL"
        signal = self.build_market_signal(direction)
        logger.info(
            "Opening immediate %s on %s @ %s (risk=$%.2f)",
            side,
            self.symbol,
            signal["entry_price"],
            self.risk_amount,
        )
        if self.telegram_bot:
            self.telegram_bot.send_message(
                f"🛒 Opening market {side} on {self.symbol} @ {signal['entry_price']} "
                f"(risk ${self.risk_amount})"
            )
        return self.execute_trade(signal)

    def open_buy_and_track(self) -> bool:
        return self.open_and_track(0)
    
    def execute_trade(self, signal: Dict[str, Any]) -> bool:
        """Execute a trade based on signal"""
        try:
            direction = signal['direction']
            entry_price = signal['entry_price']
            signal_open = signal['signal_candle_open']
            candle_range = signal['candle_range']
            atr = signal['atr']

            params = StrategyParams(
                atr_multiplier_sl=self.atr_multiplier_sl,
                tp_multipliers=tuple(self.tp_multipliers),
            )
            sig = Signal(
                symbol=self.symbol,
                direction=direction,
                time=signal.get("time"),
                entry_price=entry_price,
                signal_candle_open=signal_open,
                candle_range=candle_range,
                atr=atr,
                atr_ratio=signal.get("atr_ratio", 0.0),
                rvol=signal.get("rvol", 0.0),
                sma_values=signal.get("sma_values", []),
                sma_distance_std=signal.get("sma_distance_std", 0.0),
            )
            levels = build_trade_levels(sig, params)
            order_type = mt5.ORDER_TYPE_BUY if direction == 0 else mt5.ORDER_TYPE_SELL
            stop_loss = levels.stop_loss
            tp_1, tp_2, tp_3, tp_4 = levels.tp_1, levels.tp_2, levels.tp_3, levels.tp_4

            tick = self.mt5_core.get_tick(self.symbol)
            price = (
                (tick.ask if order_type == mt5.ORDER_TYPE_BUY else tick.bid)
                if tick is not None
                else entry_price
            )

            info = self.mt5_core.get_symbol_info(self.symbol)
            min_lot = (info.volume_min if info is not None else None) or 0.01

            if self.fixed_lots is not None:
                lot_size = self.mt5_core.normalize_volume(self.symbol, float(self.fixed_lots))
                logger.info("Using fixed lots=%.4f", lot_size)
            else:
                # Broker-aware risk sizing (tick_value), not naive risk/price_diff
                lot_size = self.mt5_core.calc_lot_from_risk(
                    self.symbol, entry_price, stop_loss, self.risk_amount
                )
                logger.info(
                    "Risk-based lots=%.4f (risk=$%.2f, entry=%s, sl=%s)",
                    lot_size,
                    self.risk_amount,
                    entry_price,
                    stop_loss,
                )

            # Cap by free margin to avoid retcode 10019 No money
            affordable = self.mt5_core.fit_volume_to_margin(
                self.symbol, order_type, lot_size, price
            )
            if affordable < lot_size:
                logger.warning(
                    "Lot reduced for margin: requested=%.4f → affordable=%.4f",
                    lot_size,
                    affordable,
                )
            lot_size = affordable

            if lot_size < min_lot:
                msg = (
                    f"❌ Lot size too small or not enough margin: {lot_size:.4f} "
                    f"(min {min_lot}). Lower --lots or deposit more / free margin."
                )
                logger.warning(msg)
                if self.telegram_bot:
                    self.telegram_bot.send_message(msg)
                return False

            # Market order → appears immediately in MT5 Trade tab / chart
            result = self.mt5_core.send_order(
                self.symbol,
                order_type,
                lot_size,
                stop_loss=stop_loss,
                comment="ATR_Strategy",
                magic=MAGIC_NUMBER,
            )

            if result and result.retcode == mt5.TRADE_RETCODE_DONE:
                ticket = self.mt5_core.find_position_ticket(
                    self.symbol,
                    magic=MAGIC_NUMBER,
                    preferred_order=result.order,
                ) or result.order
                actual_entry = result.price or entry_price
                filled_volume = getattr(result, "volume", None) or lot_size

                with self._trades_lock:
                    self.active_trades[ticket] = {
                        'direction': direction,
                        'entry_price': actual_entry,
                        'original_lot_size': filled_volume,
                        'remaining_lot_size': filled_volume,
                        'stop_loss': stop_loss,
                        'tp_1': tp_1,
                        'tp_2': tp_2,
                        'tp_3': tp_3,
                        'tp_4': tp_4,
                        'current_stage': 0,
                        'tp_1_hit': False,
                        'tp_2_hit': False,
                        'tp_3_hit': False,
                        'tp_4_hit': False,
                        'signal_info': signal,
                    }

                # Ensure SL is on the position (visible on chart) if not set by deal
                self.mt5_core.modify_position(ticket, self.symbol, stop_loss, None)

                logger.info(
                    "LIVE ORDER OPEN in MT5 | ticket=%s %s %s entry=%s lot=%s SL=%s",
                    ticket,
                    "BUY" if direction == 0 else "SELL",
                    self.symbol,
                    actual_entry,
                    filled_volume,
                    stop_loss,
                )

                if self.telegram_bot:
                    self._send_trade_notification(
                        ticket, actual_entry, filled_volume, stop_loss,
                        tp_1, tp_2, tp_3, direction, signal,
                    )

                return True

            error_msg = f"❌ Failed to open {'BUY' if direction == 0 else 'SELL'} trade on {self.symbol}"
            if result is None:
                error_msg += f": order_send failed ({mt5.last_error()})"
            else:
                error_msg += f": retcode={result.retcode} {result.comment}"
            logger.error(error_msg)
            if self.telegram_bot:
                self.telegram_bot.send_message(error_msg)
            return False
                
        except Exception as e:
            error_msg = f"Error opening trade: {e}"
            logger.error(error_msg, exc_info=True)
            if self.telegram_bot:
                self.telegram_bot.send_message(f"❌ {error_msg}")
            return False
    
    def _send_trade_notification(self, ticket: int, entry: float, lot_size: float,
                                 stop_loss: float, tp1: float, tp2: float, tp3: float,
                                 direction: int, signal: Dict[str, Any]):
        """Send trade opened notification"""
        symbol_info = self.mt5_core.get_symbol_info(self.symbol)
        digits = symbol_info.digits if symbol_info else 5
        
        direction_emoji = "🔺" if direction == 0 else "🔻"
        direction_text = "BUY" if direction == 0 else "SELL"
        
        msg = f"🚀 NEW TRADE OPENED {direction_emoji}\n"
        msg += f"Symbol: {self.symbol}\n"
        msg += f"Direction: {direction_text}\n"
        msg += f"Entry: {entry:.{digits}f}\n"
        msg += f"Lot Size: {lot_size}\n"
        msg += f"Stop Loss: {stop_loss:.{digits}f}\n"
        msg += f"TP1: {tp1:.{digits}f}\n"
        msg += f"TP2: {tp2:.{digits}f}\n"
        msg += f"TP3: {tp3:.{digits}f}\n"
        msg += f"ATR Ratio: {signal['atr_ratio']:.2f}x\n"
        msg += f"Risk: ${self.risk_amount}"
        
        self.telegram_bot.send_message(msg)
    
    def monitor_trades(self):
        """Monitor active trades for TP/SL hits"""
        with self._trades_lock:
            if not self.active_trades:
                return

        # Price fetch stays outside the lock (network); the pass below does not.
        tick_data = self.mt5_core.get_price_data(self.symbol, count=1)
        if tick_data is None or tick_data.empty:
            return
        
        current_price = tick_data.iloc[-1]['close']
        
        trades_to_remove = []

        # Hold the lock for the whole pass, including position checks and pops.
        # /close runs on the Telegram thread and must not resize this dict mid-iteration.
        with self._trades_lock:
            for ticket, trade_info in list(self.active_trades.items()):
                # Check if position still exists
                positions = self.mt5_core.get_positions(self.symbol)
                position_exists = any(pos.ticket == ticket for pos in positions)

                if not position_exists:
                    trades_to_remove.append(ticket)
                    if self.telegram_bot:
                        direction_text = "BUY" if trade_info['direction'] == 0 else "SELL"
                        msg = f"🛑 TRADE CLOSED #{ticket}\n"
                        msg += f"Reason: Stop Loss Hit\n"
                        msg += f"Direction: {direction_text}"
                        self.telegram_bot.send_message(msg)
                    continue

                direction = trade_info['direction']

                # Check TP/SL levels
                if direction == 0:  # BUY trade
                    # Check stop loss (below entry)
                    if current_price <= trade_info['stop_loss']:
                        self._handle_sl_hit(ticket, trade_info, current_price)
                        trades_to_remove.append(ticket)
                        continue

                    # Check TP levels (above entry)
                    if not trade_info['tp_1_hit'] and current_price >= trade_info['tp_1']:
                        self._handle_tp_hit(ticket, trade_info, current_price, 1)
                    elif trade_info['tp_1_hit'] and not trade_info['tp_2_hit'] and current_price >= trade_info['tp_2']:
                        self._handle_tp_hit(ticket, trade_info, current_price, 2)
                    elif trade_info['tp_2_hit'] and not trade_info['tp_3_hit'] and current_price >= trade_info['tp_3']:
                        self._handle_tp_hit(ticket, trade_info, current_price, 3)
                        trades_to_remove.append(ticket)
                    elif trade_info['tp_3_hit'] and not trade_info['tp_4_hit'] and current_price >= trade_info['tp_4']:
                        self._handle_tp_hit(ticket, trade_info, current_price, 4)
                        trades_to_remove.append(ticket)

                else:  # SELL trade
                    # Check stop loss (above entry)
                    if current_price >= trade_info['stop_loss']:
                        self._handle_sl_hit(ticket, trade_info, current_price)
                        trades_to_remove.append(ticket)
                        continue

                    # Check TP levels (below entry)
                    if not trade_info['tp_1_hit'] and current_price <= trade_info['tp_1']:
                        self._handle_tp_hit(ticket, trade_info, current_price, 1)
                    elif trade_info['tp_1_hit'] and not trade_info['tp_2_hit'] and current_price <= trade_info['tp_2']:
                        self._handle_tp_hit(ticket, trade_info, current_price, 2)
                    elif trade_info['tp_2_hit'] and not trade_info['tp_3_hit'] and current_price <= trade_info['tp_3']:
                        self._handle_tp_hit(ticket, trade_info, current_price, 3)
                        trades_to_remove.append(ticket)
                    elif trade_info['tp_3_hit'] and not trade_info['tp_4_hit'] and current_price <= trade_info['tp_4']:
                        self._handle_tp_hit(ticket, trade_info, current_price, 4)
                        trades_to_remove.append(ticket)

            for ticket in trades_to_remove:
                self.active_trades.pop(ticket, None)
    
    def _handle_sl_hit(self, ticket: int, trade_info: Dict[str, Any], current_price: float):
        """Handle stop loss hit"""
        try:
            symbol_info = self.mt5_core.get_symbol_info(self.symbol)
            digits = symbol_info.digits if symbol_info else 5
            
            # Close entire position
            if self.mt5_core.close_position(ticket, self.symbol, trade_info['remaining_lot_size']):
                if self.telegram_bot:
                    direction_text = "BUY" if trade_info['direction'] == 0 else "SELL"
                    msg = f"🛑 STOP LOSS HIT #{ticket}\n"
                    msg += f"Price: {current_price:.{digits}f}\n"
                    msg += f"Direction: {direction_text}\n"
                    msg += f"Trade closed at Stop Loss"
                    self.telegram_bot.send_message(msg)

        except Exception as e:
            logger.error(f"Error handling SL hit: {e}", exc_info=True)
    
    def _handle_tp_hit(self, ticket: int, trade_info: Dict[str, Any], current_price: float, tp_level: int):
        """Handle take profit hit
        
        Args:
            ticket: Position ticket
            trade_info: Trade information dictionary
            current_price: Current market price
            tp_level: TP level hit (1, 2, or 3)
        """
        try:
            symbol_info = self.mt5_core.get_symbol_info(self.symbol)
            digits = symbol_info.digits if symbol_info else 5

            # default new_sl so variable always exists
            new_sl = None

            # Determine lot to close and new SL
            if tp_level == 1:
                # close 50% of initial position, move SL to breakeven
                lot_to_close = round(trade_info['remaining_lot_size'] / 2, 2)
                new_sl = trade_info['entry_price']
                stage_emoji = "🎯"
            elif tp_level == 2:
                lot_to_close = round(trade_info['remaining_lot_size'] / 2, 2)
                atr = trade_info['signal_info']['atr']
                tp1 = trade_info['tp_1']
                new_sl = tp1
                stage_emoji = "🎯🎯"
            elif tp_level == 3:
                lot_to_close = round(trade_info['remaining_lot_size'] / 2, 2)
                atr = trade_info['signal_info']['atr']
                tp2 = trade_info['tp_2']
                new_sl = tp2  
                stage_emoji = "🎯🎯🎯"
            else:  # tp_level == 4 (final)
                lot_to_close = trade_info['remaining_lot_size']
                new_sl = None
                stage_emoji = "🎯🎯🎯🎯"

            # Close partial position
            if self.mt5_core.close_position(ticket, self.symbol, lot_to_close):
                # Update trade info
                trade_info[f'tp_{tp_level}_hit'] = True
                trade_info['remaining_lot_size'] -= lot_to_close
                trade_info['current_stage'] = tp_level

                # Move stop loss (if applicable)
                if new_sl is not None:
                    self.mt5_core.modify_position(ticket, self.symbol, new_sl, None)
                    trade_info['stop_loss'] = new_sl

                # Send notification for all TP levels
                if self.telegram_bot:
                    msg = f"{stage_emoji} TP{tp_level} HIT #{ticket}\n"
                    msg += f"Price: {current_price:.{digits}f}\n"
                    
                    if tp_level == 4:
                        msg += "Trade completed successfully!"
                    else:
                        msg += f"{stage_emoji} Closed: 50% of position\n"
                        if new_sl is not None:
                            msg += f"Stop Loss moved to: {new_sl:.{digits}f}"
                    
                    self.telegram_bot.send_message(msg)

        except Exception as e:
            logger.error(f"Error handling TP{tp_level}: {e}", exc_info=True)
    
<<<<<<< HEAD:src/tradingagent/runtime/live_agent.py
<<<<<<< Updated upstream:src/tradingbot/runtime/live_bot.py
    def run(self, buy_now: bool = False):
        """Main trading loop — places real MT5 market orders you can watch live.
=======
    def run(self, buy_now: bool = False, *, side: str = "buy", open_now: bool = False, close_now: bool = False):
        """Main loop. open_now opens one market order for side; close_now flattens tracked trades and returns.
>>>>>>> ede4195f52c87767557e17713af22db598478bdc:src/tradingbot/runtime/live_bot.py

        buy_now: legacy alias for open_now with side buy (if side not overridden by caller).
        """
        if buy_now:
            open_now = True
        ready, reason = self.mt5_core.ensure_trading_ready(self.symbol)
        if not ready:
            raise RuntimeError(reason)
        logger.info("Starting live trading for %s | %s", self.symbol, reason)

<<<<<<< HEAD:src/tradingagent/runtime/live_agent.py
=======
    def run(self):
        """Main trading loop"""
        logger.info(f"Starting live trading agent for {self.symbol}...")
        
>>>>>>> Stashed changes:src/tradingagent/runtime/live_agent.py
=======
        if close_now:
            self.close_active_trades()
            self.cleanup()
            return

        direction = 0 if (side or "buy").lower() == "buy" else 1
        side_text = "BUY" if direction == 0 else "SELL"

>>>>>>> ede4195f52c87767557e17713af22db598478bdc:src/tradingbot/runtime/live_bot.py
        if self.telegram_bot:
            self.telegram_bot.start_listening()
            mode = f"{side_text} now + monitor" if open_now else "wait for ATR signals"
            self.telegram_bot.send_message(
                f"🤖 Live Trading Agent Started!\n"
                f"Symbol: {self.symbol}\n"
                f"Risk per Trade: ${self.risk_amount}\n"
                f"Mode: {mode}\n"
                f"Strategy: ATR Multi-Stage TP\n"
                f"Watch MT5 → Toolbox → Trade\n\n"
                f"Commands: /tradestatus, /stopalgo, /close, /balance, /trades, /status"
            )

        self.running = True

        try:
            if open_now:
                if not self.open_and_track(direction):
                    raise RuntimeError(
                        f"Failed to open {side_text} on {self.symbol}. "
                        "Check MT5 AutoTrading, symbol name, and logs/trading.log"
                    )
                logger.info(
                    "%s is live in MT5. Monitoring every 5s — watch Toolbox → Trade.",
                    side_text,
                )

            while self.running:
                ready, reason = self.mt5_core.ensure_trading_ready(self.symbol)
                if not ready:
                    logger.error("Trading not ready: %s", reason)
                    if self.telegram_bot:
                        self.telegram_bot.send_message(f"⚠️ Trading paused: {reason}")
                    time.sleep(30)
                    continue

                if not open_now and not self.active_trades:
                    signal = self.check_for_signals()
                    if signal:
                        direction_text = "BUY" if signal["direction"] == 0 else "SELL"
                        msg = f"📊 Signal: {direction_text} @ {signal['entry_price']}"
                        logger.info("%s | %s", msg, signal)
                        if self.telegram_bot:
                            self.telegram_bot.send_message(msg)
                        self.execute_trade(signal)

                self.monitor_trades()
                # Faster poll while managing an open position
                time.sleep(5 if self.active_trades else 60)

        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
            self.running = False
        except Exception as e:
            logger.error(f"Unexpected error: {e}", exc_info=True)
            if self.telegram_bot:
                self.telegram_bot.send_message(f"❌ Bot error: {e}")
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Cleanup resources"""
        self.running = False
        if self.telegram_bot:
            self.telegram_bot.stop_listening()
            self.telegram_bot.send_message("🛑 Trading agent stopped")
        self.mt5_core.shutdown()
        logger.info("Bot cleanup completed")