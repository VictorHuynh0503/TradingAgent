"""Forward-return binary labels for signal classification."""

from __future__ import annotations

import numpy as np


def create_binary_labels(
    prices: np.ndarray,
    horizon: int = 12,
    threshold: float = 0.001,
) -> np.ndarray:
    """
    Create binary labels from forward returns.

    Returns:
        Array of labels: 1 (up), 0 (down), NaN (neutral or unavailable).
    """
    prices = np.asarray(prices, dtype=float)
    n = len(prices)
    labels = np.full(n, np.nan, dtype=float)
    if horizon <= 0 or n <= horizon:
        return labels

    fwd = prices[horizon:] / prices[:-horizon] - 1.0
    labels[:-horizon] = np.where(
        fwd > threshold,
        1.0,
        np.where(fwd < -threshold, 0.0, np.nan),
    )
    return labels
