"""Descriptive, additive attribution of absolute dispatch error.

This classifies temporal error patterns, not causal effects of model parameters.
All event comparisons are confined to contiguous valid intervals. No closest-
start matching, no arbitrary time tolerance, and no matching across excluded
hours. Non-overlapping runs may also represent completely displaced events;
the labels do not identify a unique physical start/stop correspondence.
"""
import numpy as np
import pandas as pd

from optimization import validate_index


LABELS = {
    "extra_run": "Modelllauf ohne reale Überschneidung",
    "early_start": "Modell schaltet zu früh ein",
    "late_stop": "Modell schaltet zu spät aus",
    "bridged_pause": "Reale Betriebspause wird überbrückt",
    "missed_run": "Realer Lauf ohne Modellüberschneidung",
    "late_start": "Modell schaltet zu spät ein",
    "early_stop": "Modell schaltet zu früh aus",
    "interrupted_run": "Modell unterbricht realen Betrieb",
    "boundary_false_online": "Nur Modell an: am Rand nicht zuordenbar",
    "boundary_false_offline": "Nur Realität an: am Rand nicht zuordenbar",
    "both_online_high": "Beide an: Modellleistung zu hoch",
    "both_online_low": "Beide an: Modellleistung zu niedrig",
    "both_online_equal": "Beide an: gleiche Leistung",
    "both_offline": "Beide unter 10 MW: Restabweichung",
}
GROUPS = {
    **{k: "false_online" for k in ["extra_run", "early_start", "late_stop", "bridged_pause", "boundary_false_online"]},
    **{k: "false_offline" for k in ["missed_run", "late_start", "early_stop", "interrupted_run", "boundary_false_offline"]},
    "both_online_high": "both_online", "both_online_low": "both_online", "both_online_equal": "both_online", "both_offline": "both_offline",
}


def runs(mask):
    """Inclusive start, exclusive end of contiguous True intervals."""
    changes = np.diff(np.r_[False, np.asarray(mask, dtype=bool), False].astype(int))
    return list(zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1)))


def attribute_errors(actual, modeled, valid, threshold=10.):
    if not actual.index.equals(modeled.index) or not actual.index.equals(valid.index):
        raise ValueError("Inputs must have identical hourly indexes")
    validate_index(actual.index, 1.)
    if valid.isna().any() or not valid.isin([True, False]).all():
        raise ValueError("Evaluation mask must be known and boolean")
    keep = valid.to_numpy(dtype=bool)
    a, m = actual.to_numpy(dtype=float), modeled.to_numpy(dtype=float)
    if not keep.any() or not np.isfinite(a[keep]).all() or not np.isfinite(m[keep]).all():
        raise ValueError("Finite observed and modeled power is required on evaluation hours")
    on_a, on_m = a >= threshold, m >= threshold
    category = np.full(len(a), "excluded", dtype=object)
    category[keep & on_a & on_m & (m > a)] = "both_online_high"
    category[keep & on_a & on_m & (m == a)] = "both_online_equal"
    category[keep & on_a & on_m & (m < a)] = "both_online_low"
    category[keep & ~on_a & ~on_m] = "both_offline"
    for lo, hi in runs(keep):
        # Treat each contiguous valid segment as a separate observational window.
        for own, other, names in [
            (on_m, on_a, ("extra_run", "early_start", "late_stop", "bridged_pause", "boundary_false_online")),
            (on_a, on_m, ("missed_run", "late_start", "early_stop", "interrupted_run", "boundary_false_offline")),
        ]:
            isolated, leading, trailing, internal, uncertain = names
            for left, right in runs(own[lo:hi]):
                left, right = left+lo, right+lo
                positions = np.arange(left, right)
                errors = positions[~other[left:right]]
                if not len(errors):
                    continue
                overlap = positions[other[left:right]]
                if not len(overlap):
                    category[errors] = isolated if left > lo and right < hi else uncertain
                else:
                    category[errors[errors < overlap[0]]] = leading if left > lo else uncertain
                    category[errors[errors > overlap[-1]]] = trailing if right < hi else uncertain
                    category[errors[(errors > overlap[0]) & (errors < overlap[-1])]] = internal
    assert not (category[keep] == "excluded").any()
    errors = np.abs(m-a)
    total, n = errors[keep].sum(), keep.sum()
    rows = []
    for name in LABELS:
        use = keep & (category == name)
        amount = float(errors[use].sum())
        rows.append(dict(category=name, label=LABELS[name], group=GROUPS[name], hours=int(use.sum()),
                         absolute_error_mwh=amount, mae_contribution_mw=amount/n,
                         error_share_percent=100*amount/total if total else 0.,
                         mean_absolute_error_within_category_mw=amount/use.sum() if use.any() else 0.))
    table = pd.DataFrame(rows)
    np.testing.assert_allclose(table.mae_contribution_mw.sum(), errors[keep].mean(), atol=1e-10)
    assert table.hours.sum() == n
    hourly = pd.DataFrame(dict(generation_mw=a, model_mw=m, valid=keep,
                                category=category, absolute_error_mw=np.where(keep, errors, np.nan)), index=actual.index)
    return table, hourly
