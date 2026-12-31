"""Pluggable notification sinks."""

from __future__ import annotations

import logging
from typing import Optional, Protocol, runtime_checkable

logger = logging.getLogger(__name__)


@runtime_checkable
class Notifier(Protocol):
    def send_text(self, msg: str) -> None: ...

    def send_photo(self, photo_path: str, caption: str = "") -> bool: ...


class LogNotifier:
    """Best-effort sink for tests / CI — never raises to callers."""

    def __init__(self, log: Optional[logging.Logger] = None):
        self._log = log or logging.getLogger("tradingagent.notify")

    def send_text(self, msg: str) -> None:
        self._log.info("NOTIFY: %s", msg)

    def send_photo(self, photo_path: str, caption: str = "") -> bool:
        self._log.info("NOTIFY_PHOTO: %s | %s", photo_path, caption)
        return True


class TelegramNotifier:
    """Wraps TelegramBot behind the Notifier protocol."""

    def __init__(self, bot):
        self._bot = bot

    def send_text(self, msg: str) -> None:
        try:
            self._bot.send_message(msg)
        except Exception as e:
            logger.error("Telegram send_text failed: %s", e, exc_info=True)

    def send_photo(self, photo_path: str, caption: str = "") -> bool:
        try:
            return bool(self._bot.send_photo(photo_path, caption))
        except Exception as e:
            logger.error("Telegram send_photo failed: %s", e, exc_info=True)
            return False
