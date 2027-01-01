import threading
from unittest.mock import MagicMock

from tradingbot.runtime.live_bot import LiveTradingBot


def _bot_stub():
    """Minimal LiveTradingBot-shaped object without MT5 __init__."""
    bot = LiveTradingBot.__new__(LiveTradingBot)
    bot.symbol = "XAUUSD"
    bot.active_trades = {}
    bot._trades_lock = threading.Lock()
    bot.mt5_core = MagicMock()
    bot.telegram_bot = MagicMock()
    bot.running = True
    return bot


def test_close_active_trades_empty():
    bot = _bot_stub()
    result = bot.close_active_trades()
    assert result["skipped_empty"] is True
    assert result["closed"] == []
    assert result["failed"] == []
    bot.mt5_core.close_position.assert_not_called()
    bot.telegram_bot.send_message.assert_called()  # notifies nothing to close


def test_close_active_trades_success_and_failure():
    bot = _bot_stub()
    bot.active_trades = {
        101: {"direction": 0, "remaining_lot_size": 0.02},
        102: {"direction": 1, "remaining_lot_size": 0.01},
    }

    def close_side_effect(ticket, symbol, volume):
        return ticket == 101

    bot.mt5_core.close_position.side_effect = close_side_effect
    result = bot.close_active_trades()
    assert result["closed"] == [101]
    assert result["failed"] == [102]
    assert result["skipped_empty"] is False
    assert 101 not in bot.active_trades
    assert 102 in bot.active_trades  # failed stays tracked
