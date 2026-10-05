"""Hourly technical availability from explicit unit outage intervals."""

from __future__ import annotations

import numpy as np
import pandas as pd

from optimization import validate_index


def availability_from_events(events: pd.DataFrame, unit_id: str,
                             index: pd.DatetimeIndex, nominal_capacity_mw: float,
                             step_hours: float = 1.0) -> pd.DataFrame:
    """Apply the most restrictive reported MW value in each overlapping hour.

    In the absence of a recorded event, nominal capacity is assumed available.
    This requires source-coverage validation before interpreting it as actual
    availability. Partial-hour events are conservatively applied to the whole
    model period. Duplicate/overlapping records are not added together.
    """
    validate_index(index, step_hours)
    if not np.isfinite(nominal_capacity_mw) or nominal_capacity_mw <= 0:
        raise ValueError("Nominal capacity must be positive and finite.")
    required = {"UnitID", "DateTime", "DateTimeEnd", "Available", "Installed"}
    if not required.issubset(events.columns):
        raise ValueError(f"Outage events require {sorted(required)}.")
    if index.tz is None:
        raise ValueError("Event alignment requires explicit UTC/timezone-aware model timestamps.")
    subset = events.loc[events.UnitID.eq(unit_id)].copy()
    starts = pd.to_datetime(subset.DateTime, utc=True, errors="raise")
    ends = pd.to_datetime(subset.DateTimeEnd, utc=True, errors="raise")
    available = pd.to_numeric(subset.Available, errors="raise")
    installed = pd.to_numeric(subset.Installed, errors="raise")
    if (starts.isna().any() or ends.isna().any() or (ends <= starts).any()
            or not np.isfinite(available).all() or not np.isfinite(installed).all()
            or (installed <= 0).any() or (available < 0).any() or (available > installed).any()):
        raise ValueError(f"Invalid outage interval/capacity data for {unit_id}.")
    result = pd.DataFrame({
        "available_capacity_mw": nominal_capacity_mw,
        "registered_event_present": False,
        "reported_installed_differs_from_nominal": False,
    }, index=index)
    interval_ends = index + pd.Timedelta(hours=step_hours)
    for start, end, mw, reference in zip(starts, ends, available, installed):
        overlap = (index < end) & (interval_ends > start)
        result.loc[overlap, "available_capacity_mw"] = np.minimum(
            result.loc[overlap, "available_capacity_mw"], mw)
        result.loc[overlap, "registered_event_present"] = True
        if not np.isclose(reference, nominal_capacity_mw):
            result.loc[overlap, "reported_installed_differs_from_nominal"] = True
    result["unavailability_flag"] = result.available_capacity_mw.lt(nominal_capacity_mw).astype("Int8")
    return result
