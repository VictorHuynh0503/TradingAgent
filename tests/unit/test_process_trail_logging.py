"""Process trail writes rich structured log lines."""

from pathlib import Path

from tradingbot.runtime.hybrid_bot import ProcessTrail


def test_process_trail_writes_jsonl_and_text(tmp_path: Path):
    trail = ProcessTrail(
        jsonl_path=tmp_path / "process.jsonl",
        text_path=tmp_path / "process.log",
    )
    trail.step(
        "wait",
        "Waiting for hybrid signal on next closed M5 bar",
        {
            "symbol": "BTCUSD",
            "evaluate_bar_time": "2024-01-01T12:00:00",
            "current_price": 42000.5,
            "state": "WAITING_SIGNAL",
        },
    )
    trail.step(
        "plan",
        "Planned execution levels",
        {"entry": 42010.0, "sl": 41900.0, "tp1": 42100.0, "tp2": 42200.0},
    )
    assert (tmp_path / "process.jsonl").exists()
    assert (tmp_path / "process.log").exists()
    raw = (tmp_path / "process.jsonl").read_text(encoding="utf-8")
    assert "WAITING_SIGNAL" in raw
    assert "Planned execution levels" in raw
    text = (tmp_path / "process.log").read_text(encoding="utf-8")
    assert "[wait]" in text
    assert "current_price=42000.5" in text or "42000.5" in text
