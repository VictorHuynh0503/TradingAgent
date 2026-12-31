from tradingagent.adapters.notifier import LogNotifier


def test_log_notifier_does_not_raise():
    n = LogNotifier()
    n.send_text("hello")
    assert n.send_photo("missing.png", "cap") is True
