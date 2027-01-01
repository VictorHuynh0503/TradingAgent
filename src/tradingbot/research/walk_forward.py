"""Time-ordered walk-forward splits with embargo gap."""

from __future__ import annotations

from typing import Iterator, Tuple

import numpy as np


def walk_forward_splits(
    n_samples: int,
    train_size: int = 720,
    test_size: int = 168,
    step_size: int = 24,
    gap: int = 12,
) -> Iterator[Tuple[np.ndarray, np.ndarray]]:
    """Yield (train_indices, test_indices) with an embargo gap after train."""
    if min(n_samples, train_size, test_size, step_size) <= 0:
        return
    start = 0
    while start + train_size + gap + test_size <= n_samples:
        train_idx = np.arange(start, start + train_size)
        test_start = start + train_size + gap
        test_idx = np.arange(test_start, test_start + test_size)
        yield train_idx, test_idx
        start += step_size
