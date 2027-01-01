"""XGBoost signal classifier artifact save/load."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import yaml

from tradingbot.research.features import FEATURE_COLUMNS


@dataclass
class SignalClassifierArtifact:
    model: Any
    feature_names: List[str]
    threshold: float = 0.5
    params: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def predict_proba(self, X: np.ndarray | Sequence[Sequence[float]]) -> np.ndarray:
        X_arr = np.asarray(X, dtype=float)
        if X_arr.ndim == 1:
            X_arr = X_arr.reshape(1, -1)
        proba = self.model.predict_proba(X_arr)
        # Class 1 = up
        if proba.shape[1] == 1:
            return proba[:, 0]
        return proba[:, 1]

    def accept(self, X_row: np.ndarray | Sequence[float], direction: int) -> tuple[bool, float]:
        """Return (accepted, p_up). For SELL, require (1 - p_up) >= threshold."""
        p_up = float(self.predict_proba(X_row)[0])
        if direction == 0:
            return p_up >= self.threshold, p_up
        p_down = 1.0 - p_up
        return p_down >= self.threshold, p_up

    def save(self, directory: str | Path) -> Path:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        try:
            import joblib
        except ImportError as exc:  # pragma: no cover
            raise ImportError("joblib is required to save classifier artifacts (pip install scikit-learn)") from exc

        joblib.dump(self.model, directory / "model.joblib")
        (directory / "threshold.json").write_text(
            json.dumps(
                {
                    "threshold": self.threshold,
                    "metadata": self.metadata,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (directory / "params.yaml").write_text(
            yaml.safe_dump(self.params, sort_keys=False),
            encoding="utf-8",
        )
        (directory / "features.json").write_text(
            json.dumps(self.feature_names, indent=2),
            encoding="utf-8",
        )
        return directory

    @classmethod
    def load(cls, directory: str | Path) -> "SignalClassifierArtifact":
        directory = Path(directory)
        model_path = directory / "model.joblib"
        if not model_path.is_file():
            from tradingbot.research.artifacts import require_artifact_dir

            # Derive a hint symbol/tf from folder name when possible (models/btcusd_m5)
            hint_symbol, hint_tf = "BTCUSD", "M5"
            name = directory.name
            if "_" in name:
                sym, tf = name.rsplit("_", 1)
                hint_symbol, hint_tf = sym.upper(), tf.upper()
            require_artifact_dir(directory, symbol=hint_symbol, timeframe=hint_tf)

        try:
            import joblib
        except ImportError as exc:  # pragma: no cover
            raise ImportError("joblib is required to load classifier artifacts") from exc

        try:
            model = joblib.load(model_path)
        except ModuleNotFoundError as exc:
            missing = getattr(exc, "name", None) or "dependency"
            raise ModuleNotFoundError(
                f"Cannot load {model_path}: missing '{missing}'.\n"
                "This usually means you are not using the project venv.\n"
                "From F:\\Projects\\TradingAgent run:\n"
                "  .\\venv\\Scripts\\python.exe -m pip install -r requirements.txt\n"
                "  .\\venv\\Scripts\\python.exe -m pip install -e \".[research]\"\n"
                "Then start with:\n"
                "  .\\venv\\Scripts\\python.exe main.py BTCUSD --hybrid-live\n"
                "or: run.bat live BTCUSD 100 M5\n"
                "Do NOT use an old venv (e.g. D:\\Projects\\tradingBotV2\\venv) or Python 3.9."
            ) from exc
        threshold_payload = json.loads((directory / "threshold.json").read_text(encoding="utf-8"))
        params = yaml.safe_load((directory / "params.yaml").read_text(encoding="utf-8")) or {}
        feature_names = json.loads((directory / "features.json").read_text(encoding="utf-8"))
        return cls(
            model=model,
            feature_names=list(feature_names),
            threshold=float(threshold_payload.get("threshold", 0.5)),
            params=params,
            metadata=dict(threshold_payload.get("metadata") or {}),
        )


def train_classifier(
    X: np.ndarray,
    y: np.ndarray,
    feature_names: Optional[List[str]] = None,
    model_params: Optional[Dict[str, Any]] = None,
    threshold: float = 0.5,
    extra_params: Optional[Dict[str, Any]] = None,
) -> SignalClassifierArtifact:
    """Fit a small XGBClassifier and wrap as an artifact."""
    try:
        from xgboost import XGBClassifier
    except ImportError as exc:  # pragma: no cover
        raise ImportError("xgboost is required: pip install -e \".[research]\"") from exc

    X_arr = np.asarray(X, dtype=float)
    y_arr = np.asarray(y, dtype=int)
    mask = np.isfinite(y_arr) & np.all(np.isfinite(X_arr), axis=1)
    X_arr = X_arr[mask]
    y_arr = y_arr[mask]
    if len(y_arr) < 10 or len(np.unique(y_arr)) < 2:
        raise ValueError("Need at least 10 labeled rows with both classes to train")

    params = {
        "n_estimators": 100,
        "max_depth": 3,
        "learning_rate": 0.05,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "eval_metric": "logloss",
        "random_state": 42,
    }
    if model_params:
        params.update(model_params)

    model = XGBClassifier(**params)
    model.fit(X_arr, y_arr)

    names = list(feature_names or FEATURE_COLUMNS)
    return SignalClassifierArtifact(
        model=model,
        feature_names=names,
        threshold=float(threshold),
        params={
            "model": params,
            **(extra_params or {}),
        },
        metadata={"n_train": int(len(y_arr)), "pos_rate": float(y_arr.mean())},
    )
