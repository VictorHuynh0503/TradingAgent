"""Artifact path helpers and missing-model errors."""

from pathlib import Path

import pytest

from tradingbot.research.artifacts import default_artifact_dir, require_artifact_dir
from tradingbot.research.classifier import SignalClassifierArtifact


def test_default_artifact_dir_uses_symbol_and_tf():
    assert default_artifact_dir("BTCUSD", "M5") == Path("models/btcusd_m5")
    assert default_artifact_dir("btcUSD", "m15") == Path("models/btcusd_m15")


def test_load_missing_artifact_has_actionable_message(tmp_path: Path):
    missing = tmp_path / "models" / "btcusd_m5"
    missing.mkdir(parents=True)
    with pytest.raises(FileNotFoundError) as exc:
        SignalClassifierArtifact.load(missing)
    msg = str(exc.value)
    assert "model.joblib" in msg
    assert "research train" in msg.lower() or "tradingbot.cli.research train" in msg


def test_require_artifact_dir_raises_before_load(tmp_path: Path):
    path = tmp_path / "empty"
    path.mkdir()
    with pytest.raises(FileNotFoundError) as exc:
        require_artifact_dir(path, symbol="BTCUSD", timeframe="M5")
    assert "BTCUSD" in str(exc.value)
