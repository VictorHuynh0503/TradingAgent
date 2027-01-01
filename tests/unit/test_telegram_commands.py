"""Telegram command dispatch matches the first token exactly."""

from tradingbot.adapters.telegram import TelegramBot


def _bot():
    bot = TelegramBot("token", "42")
    bot.send_message = lambda msg: None
    return bot


def test_stopalgo_does_not_invoke_start():
    bot = _bot()
    called = []
    bot.add_command_handler("/start", lambda message: called.append("start"))
    bot.add_command_handler("/stopalgo", lambda message: called.append(("stopalgo", message["text"])))
    bot.process_message({"text": "/stopalgo", "chat": {"id": "42"}})
    assert called == [("stopalgo", "/stopalgo")]


def test_start_still_matches_and_args_stay_on_the_message():
    bot = _bot()
    seen = []
    bot.add_command_handler("/start", lambda message: seen.append(message["text"]))
    bot.add_command_handler("/sl", lambda message: seen.append(message["text"]))
    bot.process_message({"text": "/START now", "chat": {"id": 42}})
    bot.process_message({"text": "/sl 7 1.25", "chat": {"id": 42}})
    assert seen == ["/START now", "/sl 7 1.25"]
