"""Optuna walk-forward tuning for hybrid ATR + ML pipeline."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from tradingbot.domain.models import StrategyParams
from tradingbot.harness.journal import ResearchJournal
from tradingbot.research.backtest import run_hybrid_backtest
from tradingbot.research.classifier import SignalClassifierArtifact, train_classifier
from tradingbot.research.features import FEATURE_COLUMNS, build_feature_matrix
from tradingbot.research.labels import create_binary_labels
from tradingbot.research.walk_forward import walk_forward_splits


def _prepare_xy(
    bars: pd.DataFrame,
    h4: pd.DataFrame,
    params: StrategyParams,
    horizon: int,
    label_threshold: float,
):
    feats = build_feature_matrix(bars, h4, params)
    if feats is None:
        raise ValueError("feature_build_failed")
    labels = create_binary_labels(feats["close"].to_numpy(dtype=float), horizon=horizon, threshold=label_threshold)
    X = feats[FEATURE_COLUMNS].to_numpy(dtype=float)
    mask = np.all(np.isfinite(X), axis=1) & np.isfinite(labels)
    return feats, X, labels, mask


def walk_forward_train_artifact(
    bars: pd.DataFrame,
    h4: pd.DataFrame,
    params: StrategyParams,
    horizon: int = 12,
    label_threshold: float = 0.001,
    model_params: Optional[Dict[str, Any]] = None,
    threshold: float = 0.6,
    train_size: int = 800,
    test_size: int = 150,
    step_size: int = 100,
) -> SignalClassifierArtifact:
    """Train on the last walk-forward train window (simple production artifact)."""
    feats, X, labels, mask = _prepare_xy(bars, h4, params, horizon, label_threshold)
    idx = np.where(mask)[0]
    if len(idx) < train_size + 50:
        # Fall back to all labeled rows
        artifact = train_classifier(
            X[mask],
            labels[mask],
            feature_names=list(FEATURE_COLUMNS),
            model_params=model_params,
            threshold=threshold,
            extra_params={
                "strategy": params.to_dict(),
                "horizon": horizon,
                "label_threshold": label_threshold,
            },
        )
        return artifact

    splits = list(
        walk_forward_splits(
            n_samples=len(idx),
            train_size=min(train_size, len(idx) - test_size - horizon),
            test_size=min(test_size, 50),
            step_size=step_size,
            gap=horizon,
        )
    )
    if not splits:
        train_pos = idx
    else:
        train_local, _ = splits[-1]
        train_pos = idx[train_local]

    artifact = train_classifier(
        X[train_pos],
        labels[train_pos],
        feature_names=list(FEATURE_COLUMNS),
        model_params=model_params,
        threshold=threshold,
        extra_params={
            "strategy": params.to_dict(),
            "horizon": horizon,
            "label_threshold": label_threshold,
        },
    )
    return artifact


def tune_hybrid(
    bars: pd.DataFrame,
    h4: pd.DataFrame,
    symbol: str = "BTCUSD",
    n_trials: int = 20,
    horizon: int = 12,
    label_threshold: float = 0.001,
    round_trip_cost: float = 0.0005,
    min_trades: int = 5,
    hypothesis_id: str = "hybrid-btc-m5",
    journal: Optional[ResearchJournal] = None,
    base_sma_periods: tuple = (5, 10, 20),
) -> Dict[str, Any]:
    """Optuna search; returns best params + artifact metrics."""
    try:
        import optuna
    except ImportError as exc:  # pragma: no cover
        raise ImportError("optuna required: pip install -e \".[research]\"") from exc

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    journal = journal or ResearchJournal()

    # Use shorter SMAs for research speed on modest histories (live can load from artifact)
    def objective(trial: "optuna.Trial") -> float:
        params = StrategyParams(
            atr_period=trial.suggest_int("atr_period", 10, 20),
            atr_multiplier_min=trial.suggest_float("atr_min", 1.2, 2.5),
            atr_multiplier_max=trial.suggest_float("atr_max", 3.0, 8.0),
            atr_multiplier_sl=trial.suggest_float("atr_sl", 2.0, 4.0),
            max_sma_distance_std=trial.suggest_float("max_sma_std", 2.0, 6.0),
            volume_ma_mult=trial.suggest_float("volume_ma_mult", 1.2, 2.0),
            sma_periods=base_sma_periods,
            tp_multipliers=(
                trial.suggest_float("tp1", 2.0, 4.0),
                trial.suggest_float("tp2", 5.0, 10.0),
                trial.suggest_float("tp3", 10.0, 16.0),
                trial.suggest_float("tp4", 16.0, 28.0),
            ),
        )
        threshold = trial.suggest_float("ml_threshold", 0.55, 0.8)
        model_params = {
            "n_estimators": trial.suggest_int("n_estimators", 40, 120),
            "max_depth": trial.suggest_int("max_depth", 2, 4),
            "learning_rate": trial.suggest_float("learning_rate", 0.03, 0.15),
        }
        try:
            artifact = walk_forward_train_artifact(
                bars,
                h4,
                params,
                horizon=horizon,
                label_threshold=label_threshold,
                model_params=model_params,
                threshold=threshold,
            )
            result = run_hybrid_backtest(
                bars,
                artifact,
                symbol=symbol,
                params=params,
                round_trip_cost=round_trip_cost,
                min_bars=80,
            )
        except Exception as exc:  # noqa: BLE001
            journal.append_trial(
                hypothesis_id=hypothesis_id,
                snapshot_id="inline",
                params={"trial": trial.params, "error": str(exc)},
                metrics={},
                disposition="reject",
                reasons=[str(exc)],
            )
            return 0.0

        metrics = result.get("metrics") or {}
        trades = int(metrics.get("trades") or 0)
        pf = float(metrics.get("profit_factor") or 0.0)
        if not np.isfinite(pf):
            pf = 10.0 if trades >= min_trades else 0.0
        disposition = "keep" if trades >= min_trades and pf >= 1.0 else "reject"
        journal.append_trial(
            hypothesis_id=hypothesis_id,
            snapshot_id="inline",
            params=trial.params,
            metrics=metrics,
            disposition=disposition,
            reasons=[] if disposition == "keep" else ["weak_oos"],
        )
        if trades < min_trades:
            return 0.0
        # Prefer PF but lightly penalize drawdown
        dd = float(metrics.get("max_drawdown") or 0.0)
        return pf - 0.01 * dd

    study = optuna.create_study(direction="maximize")
    study.optimize(objective, n_trials=n_trials)

    best = study.best_params
    best_params = StrategyParams(
        atr_period=int(best["atr_period"]),
        atr_multiplier_min=float(best["atr_min"]),
        atr_multiplier_max=float(best["atr_max"]),
        atr_multiplier_sl=float(best["atr_sl"]),
        max_sma_distance_std=float(best["max_sma_std"]),
        volume_ma_mult=float(best["volume_ma_mult"]),
        sma_periods=base_sma_periods,
        tp_multipliers=(float(best["tp1"]), float(best["tp2"]), float(best["tp3"]), float(best["tp4"])),
    )
    artifact = walk_forward_train_artifact(
        bars,
        h4,
        best_params,
        horizon=horizon,
        label_threshold=label_threshold,
        model_params={
            "n_estimators": int(best["n_estimators"]),
            "max_depth": int(best["max_depth"]),
            "learning_rate": float(best["learning_rate"]),
        },
        threshold=float(best["ml_threshold"]),
    )
    bt = run_hybrid_backtest(
        bars,
        artifact,
        symbol=symbol,
        params=best_params,
        round_trip_cost=round_trip_cost,
    )
    return {
        "ok": True,
        "best_params": best,
        "strategy_params": best_params,
        "artifact": artifact,
        "metrics": bt.get("metrics") or {},
        "best_value": study.best_value,
    }
