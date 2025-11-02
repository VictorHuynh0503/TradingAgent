# ==================== live_trading_bot.py ====================
"""
Live trading bot - orchestrates all components
Single responsibility: Live trading execution and management
"""

import time
from typing import Dict, Any, Optional
from mt5_core import MT5Core
from signal_analyzer import SignalAnalyzer
from telegram_bot import TelegramBot

class LiveTradingBot:
    """Main trading bot with configurable risk management"""
    
    def __init__(self, symbol: str, risk_amount: float = 50.0, 
                 atr_multiplier_sl: float = 2.5,
                 tp_multipliers: tuple = (1.2,2,4,8),
                 telegram_bot: Optional[TelegramBot] = None,
                 **signal_params):
        """
        Initialize live trading bot
        
        Args:
            symbol: Trading symbol
            risk_amount: Risk amount per trade in dollars
            atr_multiplier_sl: ATR multiplier for stop loss
            tp_multipliers: Tuple of candle range multipliers for TP levels (TP1, TP2, TP3)
            telegram_bot: Optional TelegramBot instance
            **signal_params: Additional parameters for SignalAnalyzer
        """
        self.symbol = symbol
        self.risk_amount = risk_amount
        self.atr_multiplier_sl = atr_multiplier_sl
        self.tp_multipliers = tp_multipliers
        self.running = False
        self.active_trades: Dict[int, Dict[str, Any]] = {}
        
        # Initialize core components
        self.mt5_core = MT5Core()
        self.signal_analyzer = SignalAnalyzer(self.mt5_core, **signal_params)
        self.telegram_bot = telegram_bot
        
        if self.telegram_bot:
            # self.chart_generator = ChartGenerator(self.mt5_core, self.telegram_bot)
            self._setup_telegram_commands()
        
        # Validate symbol
        if not self.mt5_core.get_symbol_info(symbol):
            raise ValueError(f"Symbol {symbol} not found or not available")
        
        print(f"✅ Live Trading Bot initialized for {symbol}")
    
    def _setup_telegram_commands(self):
        """Setup trading-specific Telegram commands"""
        if not self.telegram_bot:
            return

        self.telegram_bot.add_command_handler('/tradestatus', self._handle_trade_status)
        self.telegram_bot.add_command_handler('/stopalgo', self._handle_stop_algo)
        self.telegram_bot.add_command_handler('/balance', self._handle_balance)
        self.telegram_bot.add_command_handler('/trades', self._handle_active_trades)
        self.telegram_bot.add_command_handler('/status', self._handle_market_status)
        self.telegram_bot.add_command_handler('/charts', self._handle_charts)
    
    def _handle_trade_status(self, message):
        """Handle /tradestatus command"""
        status = "🤖 Live Trading Bot Status\n\n"
        status += f"Symbol: {self.symbol}\n"
        status += f"Risk per Trade: ${self.risk_amount}\n"
        status += f"Status: {'🟢 Running' if self.running else '🔴 Stopped'}\n"
        status += f"Active Trades: {len(self.active_trades)}\n"
        
        if self.active_trades:
            status += "\n📊 Active Trades:\n"
            for ticket, trade_info in self.active_trades.items():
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
        if not self.active_trades:
            self.telegram_bot.send_message("📊 No active trades")
            return
        
        symbol_info = self.mt5_core.get_symbol_info(self.symbol)
        digits = symbol_info.digits if symbol_info else 5
        
        msg = "📊 Active Trades Details:\n\n"
        
        for ticket, trade_info in self.active_trades.items():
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
    
    def execute_trade(self, signal: Dict[str, Any]) -> bool:
        """Execute a trade based on signal"""
        try:
            direction = signal['direction']
            entry_price = signal['entry_price']
            signal_open = signal['signal_candle_open']
            candle_range = signal['candle_range']
            atr = signal['atr']
            stop_range = self.atr_multiplier_sl * atr
            
            # Calculate levels based on direction
            # Direction: 0 = BUY, 1 = SELL
            if direction == 0:  # BUY
                order_type = 0
                stop_loss = signal_open - stop_range  # SL below entry
                tp_1 = entry_price + candle_range * self.tp_multipliers[0]
                tp_2 = entry_price + candle_range * self.tp_multipliers[1]
                tp_3 = entry_price + candle_range * self.tp_multipliers[2]
                tp_4 = entry_price + candle_range * self.tp_multipliers[3]
            else:  # SELL
                order_type = 1
                stop_loss = signal_open + stop_range  # SL above entry
                tp_1 = entry_price - candle_range * self.tp_multipliers[0]
                tp_2 = entry_price - candle_range * self.tp_multipliers[1]
                tp_3 = entry_price - candle_range * self.tp_multipliers[2]
                tp_4 = entry_price - candle_range * self.tp_multipliers[3]
            # Calculate lot size
            lot_size = self.mt5_core.calculate_lot_size(self.symbol, entry_price, stop_loss, self.risk_amount)
            
            if lot_size < 0.01:
                self.telegram_bot.send_message(f"❌ Lot size too small: {lot_size:.4f}")
                return False
            
            # Send order
            result = self.mt5_core.send_order(self.symbol, order_type, lot_size, comment="ATR_Strategy")
            
            if result and result.retcode == 10009:  # TRADE_RETCODE_DONE
                ticket = result.order
                actual_entry = result.price
                
                # Store trade info
                self.active_trades[ticket] = {
                    'direction': direction,
                    'entry_price': actual_entry,
                    'original_lot_size': lot_size,
                    'remaining_lot_size': lot_size,
                    'stop_loss': stop_loss,
                    'tp_1': tp_1,
                    'tp_2': tp_2,
                    'tp_3': tp_3,
                    'tp_4': tp_4,
                    'current_stage': 0,  # 0: initial, 1: tp1_hit, 2: tp2_hit, 3: tp3_hit
                    'tp_1_hit': False,
                    'tp_2_hit': False,
                    'tp_3_hit': False,
                    'tp_4_hit': False,
                    'signal_info': signal
                }
                
                # Set initial stop loss
                self.mt5_core.modify_position(ticket, self.symbol, stop_loss, None)
                
                # Send notification
                if self.telegram_bot:
                    self._send_trade_notification(ticket, actual_entry, lot_size, stop_loss, 
                                                 tp_1, tp_2, tp_3, direction, signal)
                
                return True
            else:
                error_msg = f"❌ Failed to open {'BUY' if direction == 0 else 'SELL'} trade"
                if result:
                    error_msg += f": {result.comment}"
                if self.telegram_bot:
                    self.telegram_bot.send_message(error_msg)
                return False
                
        except Exception as e:
            error_msg = f"❌ Error opening trade: {e}"
            print(error_msg)
            if self.telegram_bot:
                self.telegram_bot.send_message(error_msg)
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
        if not self.active_trades:
            return
        
        # Get current price
        tick_data = self.mt5_core.get_price_data(self.symbol, count=1)
        if tick_data is None or tick_data.empty:
            return
        
        current_price = tick_data.iloc[-1]['close']
        
        trades_to_remove = []
        
        for ticket, trade_info in self.active_trades.items():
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
        
        # Remove completed trades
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
            print(f"Error handling SL hit: {e}")
    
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
                # Move SL below/above TP1 for protection (but still in profit)
                if trade_info['direction'] == 0:  # BUY
                    new_sl = tp1 - (atr * self.atr_multiplier_sl)  # SL below TP1
                else:  # SELL
                    new_sl = tp1 + (atr * self.atr_multiplier_sl)  # SL above TP1
                stage_emoji = "🎯🎯"
            elif tp_level == 3:
                lot_to_close = round(trade_info['remaining_lot_size'] / 2, 2)
                atr = trade_info['signal_info']['atr']
                tp2 = trade_info['tp_2']
                # Move SL below/above TP2 for protection (but still in profit)
                if trade_info['direction'] == 0:  # BUY
                    new_sl = tp2 - (atr * self.atr_multiplier_sl)  # SL below TP2
                else:  # SELL
                    new_sl = tp2 + (atr * self.atr_multiplier_sl)  # SL above TP2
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
<<<<<<< HEAD
                    # Provide details depending on which TP was hit
                    if tp_level == 4:
                        msg += "Trade completed successfully!\n"
                        msg += f"Closed: {lot_to_close:.2f} lots\n"
                    else:

                        closed_desc = "50% of remaining position"
                        msg += f"Closed: {closed_desc}\n"
                        msg += f"Closed lots: {lot_to_close:.2f}\n"
                        if new_sl is not None:
                            msg += f"Stop Loss moved to: {new_sl:.{digits}f}\n"

                    # final summary fields
                    msg += f"Remaining lots: {trade_info['remaining_lot_size']:.2f}\n"
                    msg += f"Stage: TP{trade_info['current_stage']}"

=======
                    
                    if tp_level == 4:
                        msg += "Trade completed successfully!"
                    else:
                        msg += f"{stage_emoji} Closed: 50% of position\n"
                        if new_sl is not None:
                            msg += f"Stop Loss moved to: {new_sl:.{digits}f}"
                    
>>>>>>> fe3661da4e91da6e056d961146f7c0d5d9cb6d8b
                    self.telegram_bot.send_message(msg)

        except Exception as e:
            print(f"Error handling TP{tp_level}: {e}")
    
    def run(self):
        """Main trading loop"""
        print(f"🚀 Starting live trading bot for {self.symbol}...")
        
        if self.telegram_bot:
            self.telegram_bot.start_listening()
            self.telegram_bot.send_message(
                f"🤖 Live Trading Bot Started!\n"
                f"Symbol: {self.symbol}\n"
                f"Risk per Trade: ${self.risk_amount}\n"
                f"Strategy: ATR-based Multi-Stage TP\n\n"
                f"Commands: /tradestatus, /stopalgo, /balance, /trades, /status"
            )
        
        self.running = True
        
        try:
            while self.running:
                # Check for signals
                signal = self.check_for_signals()
                if signal:
                    if self.telegram_bot:
                        self.telegram_bot.send_message(f"📊 Signal detected: {signal['direction']} at {signal['entry_price']}")
                    print(f"Signal detected: {signal}")
                    self.execute_trade(signal)
                
                # Monitor active trades
                self.monitor_trades()
                
                # Wait before next check
                time.sleep(60)  # Check every 1 minute
                
        except KeyboardInterrupt:
            print("Bot stopped by user")
            self.running = False
        except Exception as e:
            print(f"Unexpected error: {e}")
            if self.telegram_bot:
                self.telegram_bot.send_message(f"❌ Bot error: {e}")
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Cleanup resources"""
        self.running = False
        if self.telegram_bot:
            self.telegram_bot.stop_listening()
            self.telegram_bot.send_message("🛑 Trading bot stopped")
        self.mt5_core.shutdown()
        print("🛑 Bot cleanup completed")