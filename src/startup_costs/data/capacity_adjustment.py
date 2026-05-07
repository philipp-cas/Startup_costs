"""Market-eligible gas capacity adjustments.

The installed and technically available gas fleet can include capacity that is
not generally price-responsive in the day-ahead merit order: reserve units,
industrial/autoproducer generation, heat-led CHP, local constraints, and units
that are technically installed but not commercially available in the modelled
market segment.

This module keeps the distinction explicit:

    gas_technical_avail = installed capacity * outage-based availability
    gas_avail           = market-eligible capacity used by the startup module

The adjustment is implemented inside Startup_costs. It is not a silent mapping
to ParFUM's final availability correction.
"""

from __future__ import annotations

import logging

import pandas as pd

LOGGER = logging.getLogger(__name__)


def apply_market_capacity_adjustment(
    df: pd.DataFrame,
    config: dict,
    technical_col: str = "gas_technical_avail",
    generation_col: str = "gas_act",
    output_col: str = "gas_avail",
) -> pd.DataFrame:
    """Apply the configured market-eligible capacity adjustment."""
    adjustment = config.get("capacity_adjustment", {})
    if not adjustment.get("enabled", False) or adjustment.get("method", "none") == "none":
        result = df.copy()
        result[output_col] = pd.to_numeric(result[technical_col], errors="coerce").clip(lower=0)
        result["gas_market_capacity_cap_mw"] = result[output_col]
        result["gas_avail_adjustment_mw"] = 0.0
        result["gas_avail_adjustment_method"] = "none"
        return result

    method = adjustment.get("method", "empirical_peak_envelope")
    if method == "empirical_peak_envelope":
        return _apply_empirical_peak_envelope(df, adjustment, technical_col, generation_col, output_col)
    if method == "fixed_market_share":
        return _apply_fixed_market_share(df, adjustment, technical_col, output_col)
    raise ValueError(f"Unsupported capacity_adjustment.method: {method}")


def summarize_capacity_adjustment(df: pd.DataFrame) -> pd.DataFrame:
    """Summarize technical vs adjusted gas availability."""
    cols = [
        "gas_technical_avail",
        "gas_avail",
        "gas_market_capacity_cap_mw",
        "gas_avail_adjustment_mw",
        "gas_act",
    ]
    existing = [col for col in cols if col in df.columns]
    summary = df[existing].describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95]).T
    if {"gas_technical_avail", "gas_avail"}.issubset(df.columns):
        summary.loc["gas_avail_vs_technical_mean_ratio", "mean"] = df["gas_avail"].mean() / df["gas_technical_avail"].mean()
    return summary


def _apply_empirical_peak_envelope(
    df: pd.DataFrame,
    adjustment: dict,
    technical_col: str,
    generation_col: str,
    output_col: str,
) -> pd.DataFrame:
    result = df.copy()
    technical = pd.to_numeric(result[technical_col], errors="coerce").clip(lower=0)
    generation = pd.to_numeric(result[generation_col], errors="coerce").clip(lower=0)
    group_key = _group_key(result.index, adjustment.get("groupby", "year_month"))
    quantile = float(adjustment.get("peak_quantile", 0.995))
    margin_mw = float(adjustment.get("margin_mw", 500.0))
    min_capacity_mw = float(adjustment.get("min_capacity_mw", 0.0))

    cap_by_group = generation.groupby(group_key).quantile(quantile) + margin_mw
    cap = pd.Series(group_key, index=result.index).map(cap_by_group).astype(float)
    cap = cap.clip(lower=min_capacity_mw)

    result["gas_market_capacity_cap_mw"] = cap
    result[output_col] = pd.concat([technical, cap], axis=1).min(axis=1).clip(lower=0)
    result["gas_avail_adjustment_mw"] = (technical - result[output_col]).clip(lower=0)
    result["gas_avail_adjustment_method"] = f"empirical_peak_envelope_{adjustment.get('groupby', 'year_month')}"
    LOGGER.warning(
        "Applied empirical market-capacity adjustment: mean technical %.1f MW -> mean adjusted %.1f MW.",
        float(technical.mean()),
        float(result[output_col].mean()),
    )
    return result


def _apply_fixed_market_share(
    df: pd.DataFrame,
    adjustment: dict,
    technical_col: str,
    output_col: str,
) -> pd.DataFrame:
    result = df.copy()
    share = float(adjustment.get("fixed_market_share", 1.0))
    if not 0 <= share <= 1:
        raise ValueError("capacity_adjustment.fixed_market_share must be between 0 and 1.")
    technical = pd.to_numeric(result[technical_col], errors="coerce").clip(lower=0)
    result["gas_market_capacity_cap_mw"] = technical * share
    result[output_col] = result["gas_market_capacity_cap_mw"].clip(lower=0)
    result["gas_avail_adjustment_mw"] = (technical - result[output_col]).clip(lower=0)
    result["gas_avail_adjustment_method"] = "fixed_market_share"
    LOGGER.warning("Applied fixed market-share capacity adjustment with share %.3f.", share)
    return result


def _group_key(index: pd.DatetimeIndex, groupby: str) -> pd.Index:
    if not isinstance(index, pd.DatetimeIndex):
        raise TypeError("capacity adjustment requires a DatetimeIndex.")
    if groupby == "year":
        return pd.Index(index.year, name="year")
    if groupby == "year_month":
        return pd.Index(index.strftime("%Y-%m"), name="year_month")
    if groupby == "month":
        return pd.Index(index.month, name="month")
    raise ValueError("capacity_adjustment.groupby must be 'year', 'year_month', or 'month'.")
