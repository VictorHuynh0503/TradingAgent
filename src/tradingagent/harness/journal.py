"""Append-only strategy research journal (claude-trading-skills style)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class ResearchJournal:
    def __init__(self, path: str | Path = "data/research_journal.jsonl"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, record: Dict[str, Any]) -> Dict[str, Any]:
        payload = {
            "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
            **record,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, default=str) + "\n")
        return payload

    def open_hypothesis(
        self,
        hypothesis_id: str,
        hypothesis: str,
        params: Dict[str, Any],
        snapshot_id: Optional[str] = None,
        holdout_note: str = "",
    ) -> Dict[str, Any]:
        return self.append(
            {
                "type": "hypothesis_open",
                "hypothesis_id": hypothesis_id,
                "hypothesis": hypothesis,
                "params": params,
                "snapshot_id": snapshot_id,
                "holdout_note": holdout_note,
            }
        )

    def append_trial(
        self,
        hypothesis_id: str,
        snapshot_id: str,
        params: Dict[str, Any],
        metrics: Dict[str, Any],
        disposition: str,
        reasons: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        return self.append(
            {
                "type": "trial",
                "hypothesis_id": hypothesis_id,
                "snapshot_id": snapshot_id,
                "params": params,
                "metrics": metrics,
                "disposition": disposition,
                "reasons": reasons or [],
            }
        )

    def read_all(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        return rows
