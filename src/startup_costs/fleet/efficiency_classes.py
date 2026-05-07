"""Efficiency-class construction."""

from __future__ import annotations

import numpy as np
import pandas as pd


def build_efficiency_classes(
    n_classes: int = 100,
    eta_min: float = 0.40,
    eta_max: float = 0.60,
    delta_eta_mso: float = 0.06,
) -> pd.DataFrame:
    """Build evenly spaced synthetic gas efficiency classes."""
    if n_classes <= 0:
        raise ValueError("n_classes must be positive.")
    if eta_min <= 0 or eta_max <= 0:
        raise ValueError("Efficiencies must be positive.")
    if eta_min > eta_max:
        raise ValueError("eta_min must be smaller than or equal to eta_max.")

    eta_full = np.linspace(eta_min, eta_max, n_classes)
    eta_mso = eta_full - delta_eta_mso
    if np.any(eta_mso <= 0):
        raise ValueError("eta_mso must be positive for all classes. Reduce delta_eta_mso.")

    return pd.DataFrame(
        {
            "class_id": [f"class_{i + 1:02d}" for i in range(n_classes)],
            "class_order": np.arange(1, n_classes + 1),
            "eta_full": eta_full,
            "eta_mso": eta_mso,
        }
    )
