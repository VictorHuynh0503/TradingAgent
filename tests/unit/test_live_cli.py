import pytest

import tradingbot.cli.live as live
from tradingbot.cli.live import build_parser, main, side_to_direction


def test_side_to_direction():
    assert side_to_direction("buy") == 0
    assert side_to_direction("sell") == 1


def test_parser_defaults_side_buy():
    args = build_parser().parse_args(["XAUUSD"])
    assert args.side == "buy"
    assert args.buy_now is False
    assert args.close_now is False


def test_parser_sell_now():
    args = build_parser().parse_args(["XAUUSD", "--buy-now", "--side", "sell"])
    assert args.buy_now is True
    assert args.side == "sell"
    assert args.close_now is False


def test_parser_close_now():
    args = build_parser().parse_args(["XAUUSD", "--close-now"])
    assert args.close_now is True
    assert args.buy_now is False


def test_parser_rejects_buy_now_and_close_now():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["XAUUSD", "--buy-now", "--close-now"])


def test_parser_close_all():
    args = build_parser().parse_args(["--close", "all"])
    assert args.close == "all"
    assert args.buy_now is False


def test_parser_monitor():
    args = build_parser().parse_args(["--monitor"])
    assert args.monitor is True


def test_parser_dry_run_hybrid():
    args = build_parser().parse_args(
        ["BTCUSD", "--dry-run", "--hybrid", "--artifact-dir", "models/btcusd_m5"]
    )
    assert args.dry_run is True
    assert args.hybrid is True
    assert args.artifact_dir == "models/btcusd_m5"
    assert args.buy_now is False


def test_parser_dry_run_default_artifact_none():
    args = build_parser().parse_args(["BTCUSD", "--dry-run"])
    assert args.dry_run is True
    assert args.artifact_dir is None


def test_parser_hybrid_live():
    args = build_parser().parse_args(["BTCUSD", "--hybrid-live"])
    assert args.hybrid_live is True
    assert args.dry_run is False
    assert args.buy_now is False


def test_parser_rejects_dry_and_hybrid_live():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["BTCUSD", "--dry-run", "--hybrid-live"])


def test_parser_poll_and_ml_threshold():
    args = build_parser().parse_args(
        ["BTCUSD", "--hybrid-live", "--poll-seconds", "5", "--ml-threshold", "0.55"]
    )
    assert args.poll_seconds == 5.0
    assert args.ml_threshold == 0.55


def test_parser_continuous_defaults_and_flip():
    args = build_parser().parse_args(["BTCUSD", "--hybrid-live"])
    assert args.continuous is True
    assert args.flip is False
    assert args.poll_seconds == 5.0
    args2 = build_parser().parse_args(
        ["BTCUSD", "--hybrid-live", "--continuous", "--flip", "--no-continuous"]
    )
    # last flag wins for continuous
    assert args2.continuous is False
    assert args2.flip is True
    args3 = build_parser().parse_args(["BTCUSD", "--hybrid-live", "--no-flip"])
    assert args3.flip is False


def test_parser_close_now_alias_flag_exists():
    args = build_parser().parse_args(["--close-now"])
    assert args.close_now is True


class _FakeCore:
    def __init__(self):
        self.ready_symbol = None
        self.initialized = False
        self.shutdown_called = False
        self.account = {"balance": 1000.0}

    def initialize(self):
        self.initialized = True
        return True

    def get_account_info(self):
        return self.account

    def ensure_trading_ready(self, symbol):
        self.ready_symbol = symbol
        return True, f"Ready | symbol={symbol}"

    def shutdown(self):
        self.shutdown_called = True


_UNSET = object()


def _patch_runtime(monkeypatch, *, close_result=None, account=_UNSET, ready=(True, "Ready")):
    cores = []
    bots = []
    monitors = []
    closed = []

    class Core(_FakeCore):
        def __init__(self):
            super().__init__()
            if account is not _UNSET:
                self.account = account
            cores.append(self)

        def ensure_trading_ready(self, symbol):
            self.ready_symbol = symbol
            return ready

    class PM:
        def __init__(self, core):
            self.core = core

        def close_target(self, target):
            closed.append(target)
            return close_result or {"closed": [1], "failed": [], "error": None}

        def run_monitor(self, telegram_bot=None, refresh_seconds=3.0):
            monitors.append((telegram_bot, refresh_seconds))

    class Bot:
        def __init__(self, **kwargs):
            bots.append(kwargs)

        def run(self, **kwargs):
            bots.append(kwargs)

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "chat")
    monkeypatch.setattr(live, "setup_logging", lambda **kwargs: None)
    monkeypatch.setattr(live, "MT5Core", Core)
    monkeypatch.setattr(live, "LiveTradingBot", Bot)
    monkeypatch.setattr(live, "TelegramBot", lambda *args, **kwargs: {"bot": args})
    monkeypatch.setattr(live, "PortfolioManager", PM, raising=False)
    return {"cores": cores, "bots": bots, "monitors": monitors, "closed": closed}


def test_main_close_all_skips_live_bot(monkeypatch, capsys):
    seen = _patch_runtime(monkeypatch)
    code = main(["--close", "all"])
    assert code == 0
    assert seen["closed"] == ["all"]
    assert seen["bots"] == []
    assert seen["cores"][0].initialized is True
    assert seen["cores"][0].ready_symbol is None
    assert seen["cores"][0].shutdown_called is True
    out = capsys.readouterr().out
    assert "Closed" in out


def test_main_close_failed_returns_1(monkeypatch):
    _patch_runtime(
        monkeypatch,
        close_result={"closed": [], "failed": [9], "error": None},
    )
    assert main(["--close", "all"]) == 1


def test_main_close_error_returns_1(monkeypatch):
    _patch_runtime(
        monkeypatch,
        close_result={"closed": [], "failed": [], "error": "Ticket 9 not found"},
    )
    assert main(["--close", "9"]) == 1


def test_main_close_symbol_uses_symbol_or_all(monkeypatch):
    seen = _patch_runtime(monkeypatch)
    assert main(["XAUUSD", "--close"]) == 0
    assert seen["closed"] == ["XAUUSD"]
    assert seen["cores"][0].ready_symbol == "XAUUSD"
    assert seen["bots"] == []


def test_main_close_now_alias_closes_all(monkeypatch):
    seen = _patch_runtime(monkeypatch)
    assert main(["XAUUSD", "--close-now"]) == 0
    assert seen["closed"] == ["all"]
    assert seen["cores"][0].ready_symbol == "XAUUSD"
    assert seen["bots"] == []


def test_main_monitor_calls_run_monitor(monkeypatch):
    seen = _patch_runtime(monkeypatch)
    assert main(["--monitor"]) == 0
    assert len(seen["monitors"]) == 1
    assert seen["bots"] == []
    assert seen["cores"][0].initialized is True
    assert seen["cores"][0].shutdown_called is True


def test_main_buy_now_still_starts_bot(monkeypatch):
    seen = _patch_runtime(monkeypatch)
    assert main(["XAUUSD", "--buy-now", "--side", "sell"]) == 0
    assert seen["closed"] == []
    assert seen["bots"][-1] == {"side": "sell", "open_now": True, "close_now": False}


def test_main_requires_symbol_for_live_bot(monkeypatch):
    seen = _patch_runtime(monkeypatch)
    assert main([]) == 1
    assert seen["bots"] == []
    assert seen["cores"] == []


def test_main_close_without_symbol_requires_login(monkeypatch):
    seen = _patch_runtime(monkeypatch, account=None)
    assert main(["--close", "all"]) == 2
    assert seen["closed"] == []
    assert seen["bots"] == []
    assert seen["cores"][0].shutdown_called is True
