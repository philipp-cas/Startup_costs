"""Moment calculations for later SMM-style calibration."""

from __future__ import annotations

import pandas as pd


def cycle_length_distribution(dispatch: pd.DataFrame) -> pd.DataFrame:
    """Compute simple online-cycle lengths by class."""
    reset = dispatch.reset_index().sort_values(["class_id", "DateTime"])
    reset["is_online"] = reset["state"].isin(["ON_MSO", "ON_FULL"])
    cycle_break = reset.groupby("class_id")["is_online"].transform(lambda s: s.ne(s.shift()).cumsum())
    reset["cycle_id"] = cycle_break
    online = reset[reset["is_online"]]
    if online.empty:
        return pd.DataFrame(columns=["class_id", "cycle_id", "length_hours"])
    return (
        online.groupby(["class_id", "cycle_id"])
        .size()
        .rename("length_hours")
        .reset_index()
    )

