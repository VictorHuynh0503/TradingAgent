"""Artifact directory helpers for hybrid classifier bundles."""

from __future__ import annotations

from pathlib import Path


def default_artifact_dir(symbol: str, timeframe: str = "M5") -> Path:
    """models/{symbol}_{tf} in lowercase, e.g. BTCUSD M5 -> models/btcusd_m5."""
    sym = (symbol or "BTCUSD").strip().lower()
    tf = (timeframe or "M5").strip().lower()
    return Path("models") / f"{sym}_{tf}"


def require_artifact_dir(
    directory: str | Path,
    symbol: str = "BTCUSD",
    timeframe: str = "M5",
) -> Path:
    """Ensure model.joblib exists; raise FileNotFoundError with train instructions."""
    path = Path(directory)
    model_path = path / "model.joblib"
    if model_path.is_file():
        return path
    train_cmd = (
        f'python -m tradingbot.cli.research train --symbol {symbol} '
        f'--timeframe {timeframe} --artifact-dir "{path.as_posix()}"'
    )
    raise FileNotFoundError(
        f"Missing classifier artifact: {model_path}\n"
        f"Train once before dry-run:\n"
        f"  pip install -e \".[dev,research]\"\n"
        f"  python -m tradingbot.cli.ingest --symbol {symbol} --timeframe {timeframe} --count 5000\n"
        f"  {train_cmd}\n"
        f"Then re-run: run.bat dry {symbol} 100 {timeframe}"
    )
