"""Observed-state and fit diagnostics with explicit missing-data handling."""

from __future__ import annotations

import numpy as np
import pandas as pd

from optimization import validate_index


def observed_online_state(output: pd.Series, threshold_mw: float = 2.0,
                          step_hours: float = 1.0) -> pd.Series:
    """Hysteresis: enter ON at threshold, stay ON above zero, reset at unknowns."""
    validate_index(output.index, step_hours)
    if not np.isfinite(threshold_mw) or threshold_mw <= 0:
        raise ValueError("threshold_mw must be positive and finite.")
    state = pd.Series(pd.NA, index=output.index, dtype="Int8")
    previous = None
    for i, raw in enumerate(output):
        if pd.isna(raw) or not np.isfinite(raw) or raw < 0:
            previous = None
        elif raw == 0:
            previous = 0
        elif raw >= threshold_mw:
            previous = 1
        # A positive value below threshold after a gap remains ambiguous.
        if previous is not None:
            state.iloc[i] = previous
    return state.rename("observed_online")


def evaluation_mask(actual: pd.Series, redispatch_flag: pd.Series,
                    unavailability_flag: pd.Series, *, threshold_mw: float = 2.0,
                    exclude_affected_online_cycles: bool = True,
                    step_hours: float = 1.0) -> pd.Series:
    """Build a sample mask; it never changes modeled technical availability.

    All observed input hours must remain on the original full time grid.
    Missing event flags are unknown, not proof of absence of an event.
    """
    state = observed_online_state(actual, threshold_mw, step_hours)
    for label, flags in [("redispatch", redispatch_flag), ("unavailability", unavailability_flag)]:
        if not flags.index.equals(actual.index):
            raise ValueError(f"{label} flags must share the full observation index.")
        if not flags.dropna().isin([0, 1]).all():
            raise ValueError(f"{label} flags must contain only 0, 1 or missing.")
    clean = redispatch_flag.eq(0).fillna(False) & unavailability_flag.eq(0).fillna(False)
    valid = (state.notna() & clean).astype(bool)
    if exclude_affected_online_cycles:
        online = state.eq(1).fillna(False)
        groups = online.ne(online.shift(fill_value=False)).cumsum()
        for _, hours in online.groupby(groups):
            if bool(hours.iloc[0]) and not bool(clean.loc[hours.index].all()):
                valid.loc[hours.index] = False
    return valid.rename("valid_for_evaluation")


def _episode_lengths(state: pd.Series, valid: pd.Series, level: int,
                     step_hours: float) -> list[float]:
    """Only episodes with both boundaries observed in adjacent valid hours."""
    lengths = []
    begin = None
    left_observed = False
    for t in range(len(state)):
        usable = bool(valid.iloc[t]) and pd.notna(state.iloc[t])
        if not usable:
            begin = None
            left_observed = False
            continue
        at_level = int(state.iloc[t]) == level
        if at_level and begin is None:
            begin = t
            left_observed = (t > 0 and bool(valid.iloc[t - 1])
                             and pd.notna(state.iloc[t - 1]) and int(state.iloc[t - 1]) != level)
        elif not at_level and begin is not None:
            if left_observed:
                lengths.append((t - begin) * step_hours)
            begin = None
            left_observed = False
    return lengths


def evaluate_dispatch(actual: pd.Series, dispatch: pd.DataFrame, valid: pd.Series,
                      *, threshold_mw: float = 2.0, step_hours: float = 1.0) -> dict:
    """Score only usable hours, excluding gaps from all transition counts."""
    validate_index(actual.index, step_hours)
    if not actual.index.equals(dispatch.index) or not actual.index.equals(valid.index):
        raise ValueError("Actuals, dispatch and mask must have the same full hourly index.")
    if not valid.dropna().isin([0, 1, False, True]).all():
        raise ValueError("valid must contain boolean flags or missing.")
    a_on = observed_online_state(actual, threshold_mw, step_hours)
    m_on = dispatch["online"]
    if not m_on.dropna().isin([0, 1]).all():
        raise ValueError("Modeled online state must be binary.")
    usable = (valid.fillna(False).astype(bool) & a_on.notna() & m_on.notna()
              & np.isfinite(dispatch.power_mw) & dispatch.power_mw.ge(0))
    n = int(usable.sum())
    if n == 0:
        raise ValueError("No valid common observation hours; no fit can be calculated.")
    diff = dispatch.power_mw.loc[usable] - actual.loc[usable]
    a = a_on.loc[usable].astype(int)
    m = m_on.loc[usable].astype(int)
    tp = int(((a == 1) & (m == 1)).sum())
    tn = int(((a == 0) & (m == 0)).sum())
    fp = int(((a == 0) & (m == 1)).sum())
    fn = int(((a == 1) & (m == 0)).sum())
    pairs = usable & usable.shift(fill_value=False)
    a_start = a_on.eq(1) & a_on.shift().eq(0) & pairs
    m_start = m_on.eq(1) & m_on.shift().eq(0) & pairs
    a_stop = a_on.eq(0) & a_on.shift().eq(1) & pairs
    m_stop = m_on.eq(0) & m_on.shift().eq(1) & pairs
    result = {
        "n_valid_periods": n, "n_excluded_periods": len(actual) - n,
        "n_valid_hours": n * step_hours, "n_excluded_hours": (len(actual) - n) * step_hours,
        "mae_mw": float(diff.abs().mean()), "rmse_mw": float(np.sqrt((diff ** 2).mean())),
        "bias_mw": float(diff.mean()), "absolute_error_mwh": float(diff.abs().sum() * step_hours),
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "accuracy": (tp + tn) / n,
        "precision": tp / (tp + fp) if tp + fp else np.nan,
        "recall": tp / (tp + fn) if tp + fn else np.nan,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else np.nan,
        "observed_online_hours": int(a.sum()) * step_hours,
        "modeled_online_hours": int(m.sum()) * step_hours,
        "observed_starts": int(a_start.sum()), "modeled_starts": int(m_start.sum()),
        "starts_same_hour": int((a_start & m_start).sum()),
        "observed_shutdowns": int(a_stop.sum()), "modeled_shutdowns": int(m_stop.sum()),
        "n_valid_transition_pairs": int(pairs.sum()),
    }
    for label, state in [("observed", a_on), ("modeled", m_on)]:
        for level, kind in [(1, "online"), (0, "offline")]:
            lengths = _episode_lengths(state, usable, level, step_hours)
            result[f"{label}_complete_{kind}_episodes"] = len(lengths)
            result[f"{label}_mean_{kind}_duration_h"] = float(np.mean(lengths)) if lengths else np.nan
    return result
