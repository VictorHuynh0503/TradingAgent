import numpy as np
import pandas as pd

from tradingagent.data.quality import check_bars_quality
from tradingagent.data.snapshots import create_snapshot, load_snapshot
from tradingagent.data.store import MarketStore


def _sample_bars(n=60):
    times = pd.date_range("2024-01-01", periods=n, freq="5min")
    close = 100 + np.linspace(0, 5, n)
    return pd.DataFrame(
        {
            "time": times,
            "open": close - 0.1,
            "high": close + 0.2,
            "low": close - 0.2,
            "close": close,
            "tick_volume": [1000] * n,
        }
    )


def test_quality_ok():
    report = check_bars_quality(_sample_bars(60), min_bars=50)
    assert report.ok


def test_quality_rejects_duplicates():
    df = _sample_bars(60)
    df.loc[10, "time"] = df.loc[9, "time"]
    report = check_bars_quality(df, min_bars=50)
    assert not report.ok
    assert any("duplicate" in i for i in report.issues)


def test_store_and_snapshot(tmp_path):
    store = MarketStore(tmp_path)
    df = _sample_bars(80)
    path = store.write_bars(df, "BTCUSD", "M5")
    assert path.exists()
    loaded = store.read_bars("BTCUSD", "M5")
    assert len(loaded) == 80

    snap_dir, report = create_snapshot(
        loaded,
        snapshot_id="20240101_BTCUSD_M5",
        symbol="BTCUSD",
        timeframe="M5",
        root=tmp_path / "snapshots",
        min_bars=50,
    )
    assert report.ok
    bars, meta = load_snapshot("20240101_BTCUSD_M5", root=tmp_path / "snapshots")
    assert meta["usable"] is True
    assert len(bars) == 80
