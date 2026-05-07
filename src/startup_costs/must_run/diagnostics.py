"""Diagnostics for must-run estimates."""

from __future__ import annotations

import pandas as pd


def summarize_must_run(must_run: pd.DataFrame | pd.Series) -> pd.DataFrame:
    """Return basic descriptive statistics for must-run estimates."""
    return pd.DataFrame(must_run).describe().T

