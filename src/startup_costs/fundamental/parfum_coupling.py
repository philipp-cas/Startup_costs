"""Transform start-up-cost dispatch states into ParFUM-ready interface files.

ParFUM is used here as a static market-clearing module. The intertemporal
start-up-cost mechanism is introduced externally through the Bellman-inspired
start-up-cost module. This module determines which gas capacity is online,
offline, or held at minimum stable output. These dynamic states can then be
translated into modified gas availability or fixed gas generation inputs for
ParFUM.

We do not add start-up costs as marginal-cost mark-ups. Instead, start-up costs
affect the dynamic availability of gas capacity in the merit order.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

VALID_INTERPRETATIONS = {"dynamic_online_capacity", "fixed_generation_override", "price_impact_only"}
VALID_ON_FULL_TREATMENTS = {"fixed_generation", "online_capacity_available"}
VALID_ON_MSO_TREATMENTS = {"fixed_mso_only", "fixed_mso_plus_headroom"}


def aggregate_gas_states_for_parfum(
    dispatch: pd.DataFrame,
    config: dict[str, Any],
    dispatch_input: pd.DataFrame | None = None,
    comparison: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Aggregate class-level gas states into hourly ParFUM coupling variables.

    Definitions:
    - OFF contributes to offline capacity only.
    - ON_MSO contributes fixed MSO generation and, when configured, online
      headroom equal to class_capacity - mso_capacity.
    - ON_FULL contributes full generation by default. If configured as
      online_capacity_available, it can instead contribute online headroom for
      later ParFUM dispatch.
    """
    coupling = _get_coupling_config(config)
    on_full_treatment = _validate_option(
        coupling.get("on_full_treatment", "fixed_generation"),
        VALID_ON_FULL_TREATMENTS,
        "parfum_coupling.on_full_treatment",
    )
    on_mso_treatment = _validate_option(
        coupling.get("on_mso_treatment", "fixed_mso_plus_headroom"),
        VALID_ON_MSO_TREATMENTS,
        "parfum_coupling.on_mso_treatment",
    )
    _validate_dispatch(dispatch)

    frame = dispatch.reset_index().copy()
    frame["class_capacity_mw"] = _first_existing(frame, ["class_capacity", "capacity_mw", "class_capacity_mw"])
    frame["mso_capacity_mw"] = _first_existing(frame, ["mso_capacity", "mso_capacity_mw"])
    frame["is_off"] = frame["state"].eq("OFF")
    frame["is_mso"] = frame["state"].eq("ON_MSO")
    frame["is_full"] = frame["state"].eq("ON_FULL")

    frame["online_capacity_contribution"] = np.where(
        frame["is_mso"] | frame["is_full"],
        frame["class_capacity_mw"],
        0.0,
    )
    frame["offline_capacity_contribution"] = np.where(frame["is_off"], frame["class_capacity_mw"], 0.0)
    frame["mso_generation_contribution"] = np.where(frame["is_mso"], frame["mso_capacity_mw"], 0.0)
    frame["full_generation_contribution"] = np.where(frame["is_full"], frame["class_capacity_mw"], 0.0)

    mso_headroom = np.where(frame["is_mso"], frame["class_capacity_mw"] - frame["mso_capacity_mw"], 0.0)
    if on_mso_treatment == "fixed_mso_only":
        mso_headroom = np.zeros(len(frame))
    full_headroom = np.where(frame["is_full"], frame["class_capacity_mw"], 0.0)
    if on_full_treatment == "fixed_generation":
        full_headroom = np.zeros(len(frame))
    frame["online_headroom_contribution"] = mso_headroom + full_headroom

    grouped = frame.groupby("DateTime", sort=True)
    summary = pd.DataFrame(
        {
            "gas_flexible_capacity_total_MW": grouped["class_capacity_mw"].sum(),
            "gas_online_capacity_MW": grouped["online_capacity_contribution"].sum(),
            "gas_offline_capacity_MW": grouped["offline_capacity_contribution"].sum(),
            "gas_mso_generation_MW": grouped["mso_generation_contribution"].sum(),
            "gas_online_headroom_MW": grouped["online_headroom_contribution"].sum(),
            "gas_full_generation_MW": grouped["full_generation_contribution"].sum(),
        }
    )
    mustrun = _extract_series(
        "estimated_must_run_generation",
        summary.index,
        dispatch_input=dispatch_input,
        comparison=comparison,
        default=0.0,
    )
    observed = _extract_series(
        "observed_gas_generation",
        summary.index,
        dispatch_input=dispatch_input,
        comparison=comparison,
        default=np.nan,
        warn_if_missing=False,
    )
    available = _extract_series(
        "available_gas_capacity",
        summary.index,
        dispatch_input=dispatch_input,
        comparison=comparison,
        default=np.nan,
        warn_if_missing=False,
    )
    summary["gas_mustrun_generation_MW"] = mustrun
    summary["observed_gas_generation_MW"] = observed
    summary["available_gas_capacity_original_MW"] = available
    summary["gas_startup_module_generation_MW"] = (
        summary["gas_mso_generation_MW"] + summary["gas_full_generation_MW"]
    )
    summary["gas_total_generation_with_mustrun_MW"] = (
        summary["gas_mustrun_generation_MW"] + summary["gas_startup_module_generation_MW"]
    )
    summary["parfum_interpretation"] = coupling.get("interpretation", "dynamic_online_capacity")
    summary["on_full_treatment"] = on_full_treatment
    summary["on_mso_treatment"] = on_mso_treatment

    ordered = [
        "gas_mustrun_generation_MW",
        "gas_flexible_capacity_total_MW",
        "gas_online_capacity_MW",
        "gas_offline_capacity_MW",
        "gas_mso_generation_MW",
        "gas_online_headroom_MW",
        "gas_full_generation_MW",
        "gas_startup_module_generation_MW",
        "gas_total_generation_with_mustrun_MW",
        "observed_gas_generation_MW",
        "available_gas_capacity_original_MW",
        "parfum_interpretation",
        "on_full_treatment",
        "on_mso_treatment",
    ]
    return summary[ordered]


def build_parfum_capacity_override(gas_state_summary: pd.DataFrame, config: dict[str, Any]) -> pd.DataFrame:
    """Build a capacity override table for future ParFUM coupling.

    The start-up-cost module restricts the gas capacity available to the merit
    order by determining which flexible capacity is online.
    """
    required = [
        "available_gas_capacity_original_MW",
        "gas_online_capacity_MW",
        "gas_online_headroom_MW",
        "gas_offline_capacity_MW",
        "gas_mso_generation_MW",
    ]
    _require_columns(gas_state_summary, required)
    return gas_state_summary[required].copy()


def build_parfum_generation_override(gas_state_summary: pd.DataFrame, config: dict[str, Any]) -> pd.DataFrame:
    """Build a generation override table for externally fixed gas generation."""
    required = [
        "gas_mustrun_generation_MW",
        "gas_startup_module_generation_MW",
        "gas_total_generation_with_mustrun_MW",
    ]
    _require_columns(gas_state_summary, required)
    result = gas_state_summary[required].copy()
    result["gas_generation_override_MW"] = result["gas_total_generation_with_mustrun_MW"]
    return result[
        [
            "gas_generation_override_MW",
            "gas_mustrun_generation_MW",
            "gas_startup_module_generation_MW",
            "gas_total_generation_with_mustrun_MW",
        ]
    ]


def export_parfum_coupling_files(
    gas_state_summary: pd.DataFrame,
    capacity_override: pd.DataFrame,
    generation_override: pd.DataFrame,
    config: dict[str, Any],
    project_root: Path | None = None,
) -> dict[str, Path]:
    """Save ParFUM coupling outputs to configured paths."""
    coupling = _get_coupling_config(config)
    if not coupling.get("export_outputs_for_parfum", True):
        LOGGER.info("parfum_coupling.export_outputs_for_parfum is false; skipping exports.")
        return {}
    output_files = coupling.get("output_files", {})
    base = project_root or Path(config["paths"]["project_root"])
    outputs = {
        "gas_state_summary": base / output_files.get("gas_state_summary", "data/processed/parfum_gas_state_summary.csv"),
        "gas_capacity_override": base / output_files.get("gas_capacity_override", "data/processed/parfum_gas_capacity_override.csv"),
        "gas_generation_override": base / output_files.get("gas_generation_override", "data/processed/parfum_gas_generation_override.csv"),
    }
    gas_state_summary.to_csv(_prepare_output_path(outputs["gas_state_summary"]), index_label="DateTime")
    capacity_override.to_csv(_prepare_output_path(outputs["gas_capacity_override"]), index_label="DateTime")
    generation_override.to_csv(_prepare_output_path(outputs["gas_generation_override"]), index_label="DateTime")
    return outputs


def validate_parfum_coupling_outputs(
    gas_state_summary: pd.DataFrame,
    capacity_override: pd.DataFrame | None = None,
    generation_override: pd.DataFrame | None = None,
    tolerance: float = 1e-6,
) -> pd.DataFrame:
    """Validate ParFUM coupling outputs and return a diagnostics table."""
    checks: list[tuple[str, float | int]] = []
    numeric_columns = gas_state_summary.select_dtypes(include=[np.number]).columns
    negative_count = int((gas_state_summary[numeric_columns] < -tolerance).sum().sum())
    checks.append(("negative_capacity_or_generation_values", negative_count))

    online_offline_gap = (
        gas_state_summary["gas_online_capacity_MW"]
        + gas_state_summary["gas_offline_capacity_MW"]
        - gas_state_summary["gas_flexible_capacity_total_MW"]
    ).abs()
    checks.append(("online_plus_offline_capacity_identity_violations", int((online_offline_gap > tolerance).sum())))
    checks.append(("mso_generation_exceeds_online_capacity", int((gas_state_summary["gas_mso_generation_MW"] > gas_state_summary["gas_online_capacity_MW"] + tolerance).sum())))
    checks.append(("negative_online_headroom", int((gas_state_summary["gas_online_headroom_MW"] < -tolerance).sum())))
    non_finite_total = int((~np.isfinite(gas_state_summary["gas_total_generation_with_mustrun_MW"])).sum())
    checks.append(("non_finite_total_generation_with_mustrun", non_finite_total))

    if "observed_gas_generation_MW" in gas_state_summary:
        checks.append(
            (
                "mso_generation_exceeds_observed_gas_generation",
                int((gas_state_summary["gas_mso_generation_MW"] > gas_state_summary["observed_gas_generation_MW"] + tolerance).sum()),
            )
        )

    result = pd.DataFrame(checks, columns=["check", "count"])
    for _, row in result.iterrows():
        if row["count"]:
            LOGGER.warning("%s: %s", row["check"], row["count"])
    return result


def summarize_parfum_coupling(gas_state_summary: pd.DataFrame) -> dict[str, float]:
    """Compute headline diagnostics for the ParFUM coupling report."""
    flexible = gas_state_summary["gas_flexible_capacity_total_MW"].replace(0, np.nan)
    return {
        "average_online_gas_capacity_MW": float(gas_state_summary["gas_online_capacity_MW"].mean()),
        "average_offline_gas_capacity_MW": float(gas_state_summary["gas_offline_capacity_MW"].mean()),
        "average_mso_generation_MW": float(gas_state_summary["gas_mso_generation_MW"].mean()),
        "average_online_headroom_MW": float(gas_state_summary["gas_online_headroom_MW"].mean()),
        "share_flexible_capacity_online": float((gas_state_summary["gas_online_capacity_MW"] / flexible).mean()),
        "share_flexible_capacity_offline": float((gas_state_summary["gas_offline_capacity_MW"] / flexible).mean()),
        "share_hours_zero_online_capacity": float((gas_state_summary["gas_online_capacity_MW"] <= 1e-6).mean()),
        "average_startup_module_generation_MW": float(gas_state_summary["gas_startup_module_generation_MW"].mean()),
        "average_total_generation_with_mustrun_MW": float(gas_state_summary["gas_total_generation_with_mustrun_MW"].mean()),
        "average_observed_gas_generation_MW": float(gas_state_summary["observed_gas_generation_MW"].mean()),
        "average_original_available_gas_capacity_MW": float(gas_state_summary["available_gas_capacity_original_MW"].mean()),
    }


def _get_coupling_config(config: dict[str, Any]) -> dict[str, Any]:
    coupling = config.get("parfum_coupling", {})
    interpretation = _validate_option(
        coupling.get("interpretation", "dynamic_online_capacity"),
        VALID_INTERPRETATIONS,
        "parfum_coupling.interpretation",
    )
    return {**coupling, "interpretation": interpretation}


def _validate_option(value: str, valid: set[str], name: str) -> str:
    normalized = str(value).strip()
    if normalized not in valid:
        raise ValueError(f"{name} must be one of {sorted(valid)}, got {value!r}.")
    return normalized


def _validate_dispatch(dispatch: pd.DataFrame) -> None:
    if not isinstance(dispatch.index, pd.MultiIndex):
        raise TypeError("dispatch must be indexed by DateTime and class_id.")
    _require_columns(dispatch, ["state"])
    if "DateTime" not in dispatch.index.names or "class_id" not in dispatch.index.names:
        raise ValueError("dispatch MultiIndex must include levels named DateTime and class_id.")


def _require_columns(df: pd.DataFrame, columns: list[str]) -> None:
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise KeyError(f"Missing required columns: {missing}")


def _first_existing(df: pd.DataFrame, candidates: list[str]) -> pd.Series:
    for column in candidates:
        if column in df.columns:
            return pd.to_numeric(df[column], errors="coerce")
    raise KeyError(f"None of the candidate columns exist: {candidates}")


def _extract_series(
    column: str,
    index: pd.DatetimeIndex,
    dispatch_input: pd.DataFrame | None,
    comparison: pd.DataFrame | None,
    default: float,
    warn_if_missing: bool = True,
) -> pd.Series:
    for frame in [dispatch_input, comparison]:
        if frame is not None and column in frame.columns:
            return pd.to_numeric(frame[column].reindex(index), errors="coerce")
    if warn_if_missing:
        LOGGER.warning("%s missing for ParFUM coupling; using default %s.", column, default)
    return pd.Series(default, index=index, name=column)


def _prepare_output_path(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
