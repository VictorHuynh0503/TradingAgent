"""Data quality gate for snapshots / research panels."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import List

import pandas as pd

from tradingagent.data.schemas import REQUIRED_OHLC


@dataclass
class QualityReport:
    ok: bool
    bar_count: int
    issues: List[str]

    def to_dict(self):
        return asdict(self)


def check_bars_quality(df: pd.DataFrame, min_bars: int = 50) -> QualityReport:
    issues: List[str] = []
    if df is None or df.empty:
        return QualityReport(ok=False, bar_count=0, issues=["empty dataframe"])

    for col in REQUIRED_OHLC:
        if col not in df.columns:
            issues.append(f"missing column {col}")

    if issues:
        return QualityReport(ok=False, bar_count=len(df), issues=issues)

    n = len(df)
    if n < min_bars:
        issues.append(f"bar_count {n} < min_bars {min_bars}")

    times = pd.to_datetime(df["time"])
    if not times.is_monotonic_increasing:
        issues.append("time is not monotonic increasing")
    if times.duplicated().any():
        issues.append("duplicate timestamps")

    ohlc_bad = (
        (df["high"] < df["low"])
        | (df["high"] < df["open"])
        | (df["high"] < df["close"])
        | (df["low"] > df["open"])
        | (df["low"] > df["close"])
    )
    if ohlc_bad.any():
        issues.append(f"ohlc sanity failed on {int(ohlc_bad.sum())} rows")

    return QualityReport(ok=len(issues) == 0, bar_count=n, issues=issues)
