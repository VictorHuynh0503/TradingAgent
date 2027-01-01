"""Research runners (backtest / classification / tuning) — share domain with live."""

from tradingbot.research.backtest import run_hybrid_backtest
from tradingbot.research.classifier import SignalClassifierArtifact, train_classifier
from tradingbot.research.features import FEATURE_COLUMNS, build_feature_matrix
from tradingbot.research.labels import create_binary_labels

__all__ = [
    "FEATURE_COLUMNS",
    "build_feature_matrix",
    "create_binary_labels",
    "train_classifier",
    "SignalClassifierArtifact",
    "run_hybrid_backtest",
]
