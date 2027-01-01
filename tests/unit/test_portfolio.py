from types import SimpleNamespace

from tradingbot.runtime.portfolio import (
    PortfolioManager,
    parse_close_target,
    select_positions,
    trail_candidate_sl,
    parse_portfolio_command,
)


def test_parse_close_target_all():
    assert parse_close_target("all") == ("all", None)


def test_parse_close_target_ticket():
    assert parse_close_target("123456") == ("ticket", 123456)


def test_parse_close_target_symbol_forms():
    assert parse_close_target("XAUUSD") == ("symbol", "XAUUSD")
    assert parse_close_target("symbol:EURUSD") == ("symbol", "EURUSD")


def test_select_positions():
    positions = [
        SimpleNamespace(ticket=1, symbol="XAUUSD"),
        SimpleNamespace(ticket=2, symbol="EURUSD"),
    ]
    assert [p.ticket for p in select_positions(positions, "all", None)] == [1, 2]
    assert [p.ticket for p in select_positions(positions, "ticket", 2)] == [2]
    assert [p.ticket for p in select_positions(positions, "symbol", "XAUUSD")] == [1]


def test_trail_buy_only_raises():
    assert trail_candidate_sl(side=0, bid=110.0, ask=110.1, point=0.01, points=100, current_sl=108.0) == 109.0
    assert trail_candidate_sl(side=0, bid=110.0, ask=110.1, point=0.01, points=100, current_sl=109.5) is None


def test_trail_sell_only_lowers():
    assert trail_candidate_sl(side=1, bid=109.9, ask=110.0, point=0.01, points=100, current_sl=112.0) == 111.0
    assert trail_candidate_sl(side=1, bid=109.9, ask=110.0, point=0.01, points=100, current_sl=110.5) is None


def test_parse_commands():
    assert parse_portfolio_command("sl 10 1.234") == {"cmd": "sl", "ticket": 10, "price": 1.234}
    assert parse_portfolio_command("/tp 10 1.5") == {"cmd": "tp", "ticket": 10, "price": 1.5}
    assert parse_portfolio_command("trail 10 50") == {"cmd": "trail", "ticket": 10, "points": 50}
    assert parse_portfolio_command("trail 10 off") == {"cmd": "trail", "ticket": 10, "points": 0}
    assert parse_portfolio_command("close all") == {"cmd": "close", "target": "all"}
    assert parse_portfolio_command("list")["cmd"] == "list"
    assert parse_portfolio_command("quit")["cmd"] == "quit"
    assert parse_portfolio_command("nope")["cmd"] == "error"


def test_trail_negative_points_rejected():
    assert parse_portfolio_command("trail 10 -5")["cmd"] == "error"


def test_trail_candidate_sl_non_positive_points():
    assert trail_candidate_sl(side=0, bid=110.0, ask=110.1, point=0.01, points=0, current_sl=0.0) is None


def test_close_preserves_symbol_case():
    assert parse_portfolio_command("close XAUUSD") == {"cmd": "close", "target": "XAUUSD"}


def test_select_positions_symbol_casefold():
    positions = [SimpleNamespace(ticket=1, symbol="XAUUSD")]
    assert [p.ticket for p in select_positions(positions, "symbol", "xauusd")] == [1]


def test_close_target_ticket_and_missing():
    from unittest.mock import MagicMock
    from tradingbot.runtime.portfolio import PortfolioManager

    core = MagicMock()
    core.get_positions.return_value = [
        SimpleNamespace(ticket=10, symbol="XAUUSD", volume=0.01, type=0),
    ]
    core.close_position.return_value = True
    pm = PortfolioManager(core)
    pm.trails[10] = 50
    ok = pm.close_target("10")
    assert ok["closed"] == [10]
    assert ok["failed"] == []
    assert ok["error"] is None
    assert 10 not in pm.trails
    core.close_position.assert_called_with(10, "XAUUSD", 0.01)
    missing = pm.close_target("999")
    assert missing["error"]
    assert missing["closed"] == []


def test_close_target_unknown_symbol_sets_error():
    from unittest.mock import MagicMock

    core = MagicMock()
    core.get_positions.return_value = [
        SimpleNamespace(ticket=1, symbol="XAUUSD", volume=0.1, type=0),
    ]
    pm = PortfolioManager(core)
    result = pm.close_target("NOSYMBOL")
    assert result["error"] == "No open positions matching 'NOSYMBOL'"
    assert result["closed"] == []
    assert result["failed"] == []
    core.close_position.assert_not_called()


def test_bare_close_requires_target():
    parsed = parse_portfolio_command("close")
    assert parsed["cmd"] == "error"
    assert "all|ticket|SYMBOL" in parsed["message"]


def test_close_target_all_closes_every_position():
    from unittest.mock import MagicMock
    from tradingbot.runtime.portfolio import PortfolioManager

    core = MagicMock()
    core.get_positions.return_value = [
        SimpleNamespace(ticket=1, symbol="XAUUSD", volume=0.1, type=0),
        SimpleNamespace(ticket=2, symbol="EURUSD", volume=0.2, type=1),
    ]
    core.close_position.return_value = True
    pm = PortfolioManager(core)
    result = pm.close_target("all")
    assert result["closed"] == [1, 2]
    assert result["failed"] == []
    assert result["error"] is None
    assert core.close_position.call_count == 2


def test_run_monitor_drains_stdin_quit(monkeypatch, capsys):
    import io
    import sys
    from unittest.mock import MagicMock

    core = MagicMock()
    core.get_positions.return_value = []
    pm = PortfolioManager(core)
    monkeypatch.setattr(sys, "stdin", io.StringIO("quit\n"))
    import time

    sleeps = {"n": 0}
    real_sleep = time.sleep

    def fake_sleep(_seconds):
        sleeps["n"] += 1
        real_sleep(0.02)
        if sleeps["n"] > 30:
            pm._stop = True

    monkeypatch.setattr("time.sleep", fake_sleep)
    pm.run_monitor(refresh_seconds=3.0)
    out = capsys.readouterr().out
    assert pm._stop is True
    assert "Stopping monitor" in out
    assert "No open positions" in out
    assert sleeps["n"] >= 1


def test_run_monitor_telegram_handlers(monkeypatch):
    from unittest.mock import MagicMock

    core = MagicMock()
    core.get_positions.return_value = []
    pm = PortfolioManager(core)
    bot = MagicMock()

    calls = {"n": 0}

    def fake_sleep(_seconds):
        calls["n"] += 1
        if calls["n"] == 1:
            handler = next(
                call.args[1]
                for call in bot.add_command_handler.call_args_list
                if call.args[0] == "/positions"
            )
            handler({"text": "/positions"})
            assert bot.send_message.call_count == 0
            return
        pm._stop = True

    monkeypatch.setattr("time.sleep", fake_sleep)
    pm.run_monitor(telegram_bot=bot, refresh_seconds=1.0)
    commands = [call.args[0] for call in bot.add_command_handler.call_args_list]
    for name in ("/positions", "/sl", "/tp", "/trail", "/close", "/stopalgo"):
        assert name in commands
    bot.start_listening.assert_called_once()
    bot.stop_listening.assert_called_once()
    assert "No open positions" in bot.send_message.call_args[0][0]


def test_run_monitor_keyboard_interrupt_stops_telegram(monkeypatch):
    from unittest.mock import MagicMock

    core = MagicMock()
    core.get_positions.return_value = []
    pm = PortfolioManager(core)
    bot = MagicMock()

    def fake_sleep(_seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr("time.sleep", fake_sleep)
    pm.run_monitor(telegram_bot=bot, refresh_seconds=1.0)
    assert pm._stop is True
    bot.stop_listening.assert_called_once()


def test_apply_trails_updates_sl():
    from unittest.mock import MagicMock

    core = MagicMock()
    pos = SimpleNamespace(ticket=7, symbol="XAUUSD", type=0, volume=0.01, sl=100.0, tp=0.0)
    core.get_positions.return_value = [pos]
    core.get_tick.return_value = MagicMock(bid=110.0, ask=110.1)
    core.get_symbol_info.return_value = MagicMock(point=0.01, digits=2)
    core.modify_position.return_value = True
    pm = PortfolioManager(core)
    pm.trails[7] = 100
    updated = pm.apply_trails()
    assert updated and updated[0][0] == 7
    core.modify_position.assert_called()
    core.modify_position.assert_called_with(7, "XAUUSD", stop_loss=109.0, take_profit=None)


def test_apply_trails_drops_closed_tickets():
    from unittest.mock import MagicMock

    core = MagicMock()
    core.get_positions.return_value = []
    pm = PortfolioManager(core)
    pm.trails[9] = 40
    assert pm.apply_trails() == []
    assert pm.trails == {}


def test_parse_positions_and_stopalgo_aliases():
    assert parse_portfolio_command("/positions")["cmd"] == "list"
    assert parse_portfolio_command("/stopalgo")["cmd"] == "quit"
    assert parse_portfolio_command("positions")["cmd"] == "list"


def test_execute_command_trail_set_clear_and_list():
    from unittest.mock import MagicMock

    core = MagicMock()
    pos = SimpleNamespace(
        ticket=7,
        symbol="XAUUSD",
        type=0,
        volume=0.01,
        price_open=110.1,
        sl=100.0,
        tp=120.0,
        profit=1.5,
    )
    core.get_positions.return_value = [pos]
    core.get_symbol_info.return_value = MagicMock(digits=2, point=0.01)
    pm = PortfolioManager(core)
    set_reply = pm.execute_command({"cmd": "trail", "ticket": 7, "points": 50})
    assert pm.trails[7] == 50
    assert "7" in set_reply
    clear_reply = pm.execute_command({"cmd": "trail", "ticket": 7, "points": 0})
    assert 7 not in pm.trails
    assert "cleared" in clear_reply.lower()
    table = pm.execute_command({"cmd": "list"})
    assert "XAUUSD" in table
    assert "BUY" in table
    assert "110.10" in table
    assert "100.00" in table
    assert "120.00" in table


def test_execute_command_sl_keeps_existing_tp():
    from unittest.mock import MagicMock

    core = MagicMock()
    pos = SimpleNamespace(ticket=7, symbol="XAUUSD", type=1, volume=0.02, sl=111.0, tp=90.0)
    core.get_positions.return_value = [pos]
    core.modify_position.return_value = True
    pm = PortfolioManager(core)
    reply = pm.execute_command({"cmd": "sl", "ticket": 7, "price": 112.5})
    core.modify_position.assert_called_with(7, "XAUUSD", stop_loss=112.5, take_profit=90.0)
    assert "112.5" in reply


def test_execute_command_quit_and_error():
    pm = PortfolioManager(object())
    reply = pm.execute_command({"cmd": "quit"})
    assert pm._stop is True
    assert reply
    err = pm.execute_command({"cmd": "error", "message": "bad trail points"})
    assert "bad trail points" in err


def test_execute_command_close_summarizes():
    from unittest.mock import MagicMock

    core = MagicMock()
    core.get_positions.return_value = [
        SimpleNamespace(ticket=3, symbol="EURUSD", volume=0.1, type=0),
    ]
    core.close_position.return_value = True
    pm = PortfolioManager(core)
    reply = pm.execute_command({"cmd": "close", "target": "all"})
    assert "3" in reply
    assert core.close_position.called
