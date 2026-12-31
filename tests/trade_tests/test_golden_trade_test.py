from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tradingagent.data.quality import check_bars_quality
from tradingagent.data.snapshots import create_snapshot
from tradingagent.domain.models import StrategyParams
from tradingagent.domain.risk.stages import StageSimulator
from tradingagent.domain.risk.levels import open_trade_state
from tradingagent.domain.models import Signal
from tradingagent.harness.journal import ResearchJournal
from tradingagent.harness.trade_test import run_trade_test

FIXTURE_DIR = Path(__file__).parent / "fixtures"
GOLDEN = FIXTURE_DIR / "golden_m5.parquet"


def _build_golden_bars(n: int = 120) -> pd.DataFrame:
    times = pd.date_range("2024-06-01", periods=n, freq="5min")
    close = np.linspace(100, 108, n)
    open_ = close - 0.05
    high = close + 0.1
    low = close - 0.1
    vol = np.full(n, 200.0)
    # Inject a few ATR-ish spikes that pass filters with small SMAs
    for idx in (80, 95, 105):
        open_[idx] = close[idx - 1]
        close[idx] = open_[idx] + 3.0
        high[idx] = close[idx] + 0.2
        low[idx] = open_[idx] - 0.2
        vol[idx] = 2000
    return pd.DataFrame(
        {
            "time": times,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "tick_volume": vol,
            "spread": 0,
            "real_volume": 0,
        }
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_golden_fixture():
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    if not GOLDEN.exists():
        _build_golden_bars().to_parquet(GOLDEN, index=False)


def test_golden_qc_and_trade_test(tmp_path):
    bars = pd.read_parquet(GOLDEN)
    assert check_bars_quality(bars, min_bars=50).ok

    params = StrategyParams(
        atr_period=14,
        atr_multiplier_min=1.2,
        atr_multiplier_max=30.0,
        max_sma_distance_std=50.0,
        trend_slope_threshold=0.0,
        volume_ma_mult=1.5,
        sma_periods=(5, 10, 20),
        tp_multipliers=(1.0, 2.0, 3.0, 4.0),
        atr_multiplier_sl=1.0,
    )
    result = run_trade_test(bars, symbol="GOLDEN", params=params, min_bars=50)
    assert result["ok"] is True
    assert result["rejected"] is False
    assert "metrics" in result
    # Deterministic: same snapshot → same trade count
    result2 = run_trade_test(bars, symbol="GOLDEN", params=params, min_bars=50)
    assert result["metrics"] == result2["metrics"]


def test_journal_append(tmp_path):
    journal = ResearchJournal(tmp_path / "journal.jsonl")
    journal.open_hypothesis("h1", "ATR spike entries", {"atr_min": 1.2})
    journal.append_trial(
        hypothesis_id="h1",
        snapshot_id="golden",
        params={"atr_min": 1.2},
        metrics={"closed_trades": 0},
        disposition="pass",
        reasons=[],
    )
    rows = journal.read_all()
    assert len(rows) == 2
    assert rows[1]["type"] == "trial"


def test_stage_machine_on_fixture_signal():
    """Direct stage assertion independent of full replay filters."""
    params = StrategyParams(tp_multipliers=(1, 2, 3, 4), atr_multiplier_sl=2)
    sig = Signal(
        symbol="GOLDEN",
        direction=0,
        time=None,
        entry_price=100.0,
        signal_candle_open=100.0,
        candle_range=2.0,
        atr=1.0,
        atr_ratio=2.0,
        rvol=2.0,
        sma_values=[],
        sma_distance_std=0.5,
    )
    trade = open_trade_state(sig, params, lot_size=1.0)
    sim = StageSimulator(trade)
    sim.run_prices([101.0, 102.0, 103.0, 104.0, 108.0])
    assert trade.tp_1_hit
    assert trade.current_stage >= 1
