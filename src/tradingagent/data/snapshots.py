"""Immutable dated research snapshots."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import pandas as pd
import yaml

from tradingagent.data.quality import QualityReport, check_bars_quality


def create_snapshot(
    bars: pd.DataFrame,
    snapshot_id: str,
    symbol: str,
    timeframe: str,
    root: str | Path = "data/snapshots",
    min_bars: int = 50,
    extra_meta: Optional[Dict[str, Any]] = None,
) -> Tuple[Path, QualityReport]:
    snap_dir = Path(root) / snapshot_id
    snap_dir.mkdir(parents=True, exist_ok=True)

    report = check_bars_quality(bars, min_bars=min_bars)
    bars_path = snap_dir / "bars.parquet"
    bars.to_parquet(bars_path, index=False)

    meta = {
        "snapshot_id": snapshot_id,
        "symbol": symbol.upper(),
        "timeframe": timeframe.upper(),
        "bar_count": int(len(bars)),
        "time_start": str(bars["time"].iloc[0]) if len(bars) else None,
        "time_end": str(bars["time"].iloc[-1]) if len(bars) else None,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "quality": report.to_dict(),
        "usable": report.ok,
    }
    if extra_meta:
        meta.update(extra_meta)

    meta_path = snap_dir / "meta.yaml"
    meta_path.write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
    return snap_dir, report


def load_snapshot(snapshot_id: str, root: str | Path = "data/snapshots") -> Tuple[pd.DataFrame, Dict[str, Any]]:
    snap_dir = Path(root) / snapshot_id
    bars = pd.read_parquet(snap_dir / "bars.parquet")
    meta = yaml.safe_load((snap_dir / "meta.yaml").read_text(encoding="utf-8"))
    return bars, meta
