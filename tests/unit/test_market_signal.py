from unittest.mock import MagicMock
import pandas as pd

from tradingbot.runtime.live_bot import LiveTradingBot


def test_build_market_signal_sell_uses_bid():
    bot = LiveTradingBot.__new__(LiveTradingBot)
    bot.symbol = "XAUUSD"
    bot.timeframe = "M5"
    bot.mt5_core = MagicMock()
    bot.mt5_core.resolve_timeframe.return_value = 5
    bot.mt5_core.get_price_data.return_value = pd.DataFrame(
        {
            "time": list(range(20)),
            "open": [100.0] * 20,
            "high": [101.0] * 20,
            "low": [99.0] * 20,
            "close": [100.5] * 20,
        }
    )
    bot.mt5_core.calculate_atr.return_value = 1.0
    bot.mt5_core.get_tick.return_value = MagicMock(ask=110.2, bid=110.0)

    sig = bot.build_market_signal(1)
    assert sig["direction"] == 1
    assert sig["entry_price"] == 110.0
