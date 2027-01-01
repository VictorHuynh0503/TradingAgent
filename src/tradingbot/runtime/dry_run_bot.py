"""Backward-compatible dry-run wrapper around HybridTradingBot."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from tradingbot.adapters.mt5 import MT5Core
from tradingbot.adapters.telegram import TelegramBot
from tradingbot.domain.models import StrategyParams
from tradingbot.harness.journal import ResearchJournal
from tradingbot.runtime.hybrid_bot import HybridTradingBot


class DryRunBot(HybridTradingBot):
    """Hybrid loop with live_orders=False (never sends MT5 orders)."""

    def __init__(
        self,
        symbol: str,
        artifact_dir: str | Path = "models/btcusd_m5",
        risk_amount: float = 100.0,
        timeframe: str = "M5",
        params: Optional[StrategyParams] = None,
        telegram_bot: Optional[TelegramBot] = None,
        mt5_core: Optional[MT5Core] = None,
        poll_seconds: float = 5.0,
        journal: Optional[ResearchJournal] = None,
        continuous: bool = True,
        flip: bool = False,
    ):
        super().__init__(
            symbol=symbol,
            artifact_dir=artifact_dir,
            risk_amount=risk_amount,
            timeframe=timeframe,
            params=params,
            telegram_bot=telegram_bot,
            mt5_core=mt5_core,
            poll_seconds=poll_seconds,
            journal=journal,
            live_orders=False,
            continuous=continuous,
            flip=flip,
        )
