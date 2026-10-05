"""Read the supplied block CSV without filling generation or treating flags as MW."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from evaluation import evaluation_mask, observed_online_state


INDEX_2024 = pd.date_range("2024-01-01", "2025-01-01", freq="h", inclusive="left", tz="UTC")
SPLIT = pd.Timestamp("2024-07-01", tz="UTC")


def load_observations(path: Path, units: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    source = pd.read_csv(path, dtype={"block_id": str})
    required = {"timestamp_utc", "block_id", "block_name", "generation_mw",
                "capacity_mw", "redispatch", "unavailability"}
    if not required.issubset(source.columns):
        raise ValueError(f"Missing observation columns: {sorted(required - set(source.columns))}")
    # The input contract requires explicit timezone offsets; do not guess local time.
    if not source.timestamp_utc.astype(str).str.contains(r"(?:Z|[+-]\d\d:\d\d)$").all():
        raise ValueError("timestamp_utc must have an explicit timezone offset.")
    source["timestamp_utc"] = pd.to_datetime(source.timestamp_utc, utc=True, errors="raise")
    source = source.loc[source.timestamp_utc.dt.year.eq(2024)].copy()
    if source.duplicated(["timestamp_utc", "block_id"]).any():
        raise ValueError("Duplicate block/timestamp observations in 2024.")
    ids = [u["unit_id"] for u in units]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate configured unit IDs.")
    frames, audit = [], []
    for unit in units:
        uid = unit["unit_id"]
        frame = source.loc[source.block_id.eq(uid)].set_index("timestamp_utc").sort_index()
        if frame.empty:
            raise ValueError(f"No 2024 observations for {uid}.")
        if not frame.index.equals(frame.index.floor("h")):
            raise ValueError(f"Nonhourly observations for {uid}.")
        present = INDEX_2024.isin(frame.index)
        frame = frame.reindex(INDEX_2024)
        frame.index.name = "timestamp_utc"
        frame["block_id"] = uid
        frame["block_name"] = unit["name"]
        frame["source_row_present"] = present
        for column in ["generation_mw", "capacity_mw", "redispatch", "unavailability"]:
            frame[column] = pd.to_numeric(frame[column], errors="raise")
            if not np.isfinite(frame[column].dropna()).all():
                raise ValueError(f"Nonfinite {column} in {uid}.")
        if frame.generation_mw.dropna().lt(0).any():
            raise ValueError(f"Negative generation in {uid}; resolve source convention first.")
        if frame.capacity_mw.dropna().le(0).any():
            raise ValueError(f"Nonpositive capacity in {uid}.")
        for flag in ["redispatch", "unavailability"]:
            if not frame[flag].dropna().isin([0, 1]).all():
                raise ValueError(f"{flag} must contain 0, 1 or missing in {uid}.")
            frame[flag] = frame[flag].astype("Int8")
        above = frame.generation_mw.gt(frame.capacity_mw + .01)
        clean = frame.redispatch.eq(0) & frame.unavailability.eq(0)
        audit.append({
            "unit_id": uid, "unit_name": unit["name"], "expected_hours": len(INDEX_2024),
            "source_rows": int(present.sum()), "missing_rows": int((~present).sum()),
            "missing_generation_hours": int(frame.generation_mw.isna().sum()),
            "missing_capacity_hours": int(frame.capacity_mw.isna().sum()),
            "capacity_min_mw": frame.capacity_mw.min(), "capacity_max_mw": frame.capacity_mw.max(),
            "configured_nominal_mw": unit["nominal_capacity_mw"],
            "capacity_config_disagreement_hours": int((frame.capacity_mw.notna() &
                frame.capacity_mw.sub(unit["nominal_capacity_mw"]).abs().gt(.01)).sum()),
            "generation_max_mw": frame.generation_mw.max(),
            "generation_above_capacity_hours": int(above.sum()),
            "generation_above_capacity_clean_hours": int((above & clean).sum()),
            "redispatch_hours": int(frame.redispatch.eq(1).sum()),
            "unavailability_hours": int(frame.unavailability.eq(1).sum()),
            "missing_redispatch_hours": int(frame.redispatch.isna().sum()),
            "missing_unavailability_hours": int(frame.unavailability.isna().sum()),
            "generation_ge_2_during_unavailability_hours": int((frame.unavailability.eq(1) &
                frame.generation_mw.ge(2)).sum()),
            "clean_generation_hours_before_cycle_exclusion": int((frame.generation_mw.notna() & clean).sum()),
        })
        frames.append(frame)
    return pd.concat(frames), pd.DataFrame(audit)


def window_mask(frame: pd.DataFrame, event_unavailability: pd.Series, *,
                boundary_hours: int = 24, exclude_cycles: bool = True) -> pd.Series:
    """Call separately per estimation/test window: no test flags affect training."""
    if not frame.index.equals(event_unavailability.index):
        raise ValueError("Event flags must share the observation window index.")
    if boundary_hours < 0 or int(boundary_hours) != boundary_hours:
        raise ValueError("boundary_hours must be a nonnegative integer.")
    combined = (frame.unavailability.astype("Int8").eq(1)
                | event_unavailability.astype("Int8").eq(1)).astype("Int8")
    # Unknown source flag stays unknown unless another source establishes a restriction.
    valid = evaluation_mask(frame.generation_mw, frame.redispatch, combined,
                            exclude_affected_online_cycles=exclude_cycles)
    if boundary_hours:
        valid.iloc[:boundary_hours] = False
        valid.iloc[-boundary_hours:] = False
    return valid


def test_initial_state(training_generation: pd.Series, fallback: int = 0) -> tuple[int, str]:
    state = observed_online_state(training_generation)
    if pd.notna(state.iloc[-1]):
        return int(state.iloc[-1]), "observed state at end of training window"
    return fallback, "configured fallback; training-end state unknown"
