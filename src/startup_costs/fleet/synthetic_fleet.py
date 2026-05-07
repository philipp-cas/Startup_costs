"""Synthetic gas fleet capacity allocation."""

from __future__ import annotations

import logging

import pandas as pd

LOGGER = logging.getLogger(__name__)


def allocate_capacity_to_classes(
    available_capacity: pd.Series,
    efficiency_classes: pd.DataFrame,
    must_run: pd.Series | None = None,
) -> pd.DataFrame:
    """Allocate flexible available capacity equally across efficiency classes.

    Must-run generation is subtracted from available capacity first and the
    remaining flexible capacity is clipped at zero.
    """
    if not isinstance(available_capacity.index, pd.DatetimeIndex):
        raise TypeError("available_capacity must have a DatetimeIndex.")
    required = {"class_id", "eta_full", "eta_mso"}
    missing = required.difference(efficiency_classes.columns)
    if missing:
        raise KeyError(f"Efficiency classes missing required columns: {sorted(missing)}")

    available = pd.to_numeric(available_capacity, errors="coerce").clip(lower=0)
    if must_run is None:
        must_run_aligned = pd.Series(0.0, index=available.index)
    else:
        must_run_aligned = pd.to_numeric(must_run.reindex(available.index), errors="coerce").fillna(0).clip(lower=0)

    above_availability = int((must_run_aligned > available).sum())
    if above_availability:
        LOGGER.warning("Must-run exceeds available capacity in %s rows; flexible capacity clipped at zero.", above_availability)

    flexible_capacity = (available - must_run_aligned).clip(lower=0)
    n_classes = len(efficiency_classes)
    rows = []
    for class_id in efficiency_classes["class_id"]:
        frame = pd.DataFrame(
            {
                "DateTime": available.index,
                "class_id": class_id,
                "class_capacity_mw": flexible_capacity.to_numpy() / n_classes,
            }
        )
        rows.append(frame)

    capacity = pd.concat(rows, ignore_index=True)
    capacity["DateTime"] = pd.to_datetime(capacity["DateTime"])
    capacity = capacity.set_index(["DateTime", "class_id"]).sort_index()
    if (capacity["class_capacity_mw"] < 0).any():
        raise ValueError("Class capacity allocation produced negative values.")
    return capacity


def allocate_flexible_capacity_to_classes(
    flexible_capacity: pd.Series,
    efficiency_classes: pd.DataFrame,
    mso_frac: float = 0.30,
) -> pd.DataFrame:
    """Allocate an already net-of-must-run flexible capacity series equally by class.

    Must-run generation is deliberately excluded here. The synthetic efficiency
    classes represent only flexible, price-driven gas capacity, so callers must
    pass `flexible_available_gas_capacity`, not total available gas capacity.
    """
    if not isinstance(flexible_capacity.index, pd.DatetimeIndex):
        raise TypeError("flexible_capacity must have a DatetimeIndex.")
    if not 0 <= mso_frac <= 1:
        raise ValueError("mso_frac must be between 0 and 1.")
    flexible = pd.to_numeric(flexible_capacity, errors="coerce").clip(lower=0)
    n_classes = len(efficiency_classes)
    if n_classes <= 0:
        raise ValueError("efficiency_classes must contain at least one class.")

    rows = []
    for class_id in efficiency_classes["class_id"]:
        class_capacity = flexible.to_numpy() / n_classes
        rows.append(
            pd.DataFrame(
                {
                    "DateTime": flexible.index,
                    "class_id": class_id,
                    "class_capacity_mw": class_capacity,
                    "mso_capacity_mw": class_capacity * mso_frac,
                }
            )
        )
    capacity = pd.concat(rows, ignore_index=True)
    capacity["DateTime"] = pd.to_datetime(capacity["DateTime"])
    capacity = capacity.set_index(["DateTime", "class_id"]).sort_index()
    if (capacity["class_capacity_mw"] < 0).any():
        raise ValueError("Class capacity allocation produced negative values.")
    return capacity
