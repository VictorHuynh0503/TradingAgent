"""Parquet lake + DuckDB query helpers."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import duckdb
import pandas as pd

from tradingagent.data.schemas import BAR_COLUMNS, REQUIRED_OHLC


class MarketStore:
    def __init__(self, root: str | Path = "data"):
        self.root = Path(root)
        self.raw_root = self.root / "raw" / "mt5"
        self.raw_root.mkdir(parents=True, exist_ok=True)

    def symbol_tf_dir(self, symbol: str, timeframe: str) -> Path:
        path = self.raw_root / symbol.upper() / timeframe.upper()
        path.mkdir(parents=True, exist_ok=True)
        return path

    def normalize_bars(self, df: pd.DataFrame, symbol: str, timeframe: str) -> pd.DataFrame:
        out = df.copy()
        if "time" not in out.columns:
            raise ValueError("bars require a time column")
        out["time"] = pd.to_datetime(out["time"], utc=False)
        for col in REQUIRED_OHLC:
            if col not in out.columns:
                if col == "tick_volume" and "volume" in out.columns:
                    out["tick_volume"] = out["volume"]
                else:
                    raise ValueError(f"missing column: {col}")
        if "spread" not in out.columns:
            out["spread"] = 0
        if "real_volume" not in out.columns:
            out["real_volume"] = 0
        out["symbol"] = symbol.upper()
        out["timeframe"] = timeframe.upper()
        return out[BAR_COLUMNS].sort_values("time").drop_duplicates(subset=["time"], keep="last")

    def write_bars(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: str,
        partition_name: Optional[str] = None,
    ) -> Path:
        """Append-only write: one Parquet file per ingest batch + manifest."""
        normalized = self.normalize_bars(df, symbol, timeframe)
        if normalized.empty:
            raise ValueError("no bars to write")

        dest_dir = self.symbol_tf_dir(symbol, timeframe)
        if partition_name is None:
            t0 = normalized["time"].iloc[0].strftime("%Y%m%d")
            t1 = normalized["time"].iloc[-1].strftime("%Y%m%d")
            partition_name = f"{t0}_{t1}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"

        parquet_path = dest_dir / f"{partition_name}.parquet"
        normalized.to_parquet(parquet_path, index=False)

        manifest = {
            "symbol": symbol.upper(),
            "timeframe": timeframe.upper(),
            "bar_count": int(len(normalized)),
            "time_start": str(normalized["time"].iloc[0]),
            "time_end": str(normalized["time"].iloc[-1]),
            "path": str(parquet_path.as_posix()),
            "success": True,
            "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        manifest_path = dest_dir / f"{partition_name}.manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return parquet_path

    def read_bars(
        self,
        symbol: str,
        timeframe: str,
        start: Optional[pd.Timestamp] = None,
        end: Optional[pd.Timestamp] = None,
    ) -> pd.DataFrame:
        pattern = str((self.symbol_tf_dir(symbol, timeframe) / "*.parquet").as_posix())
        con = duckdb.connect()
        try:
            try:
                df = con.execute(
                    "SELECT * FROM read_parquet(?) ORDER BY time",
                    [pattern],
                ).fetchdf()
            except Exception:
                return pd.DataFrame(columns=BAR_COLUMNS)
        finally:
            con.close()

        if df.empty:
            return df
        if start is not None:
            df = df[df["time"] >= pd.Timestamp(start)]
        if end is not None:
            df = df[df["time"] <= pd.Timestamp(end)]
        return df.reset_index(drop=True)
