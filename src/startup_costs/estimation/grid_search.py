"""Generic grid helpers."""

from __future__ import annotations

import numpy as np


def make_startup_cost_grid(min_value: float, max_value: float, step: float) -> list[float]:
    """Create an inclusive start-up cost grid."""
    if step <= 0:
        raise ValueError("Grid step must be positive.")
    if min_value > max_value:
        raise ValueError("Grid minimum must be <= maximum.")
    values = np.arange(min_value, max_value + step * 0.5, step)
    return [float(value) for value in values]

