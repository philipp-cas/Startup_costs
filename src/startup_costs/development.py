"""Development-mode and smoke-test helpers."""

from __future__ import annotations

import argparse
import copy
import logging
from pathlib import Path
from typing import Any

import pandas as pd

LOGGER = logging.getLogger(__name__)


def add_development_arguments(parser: argparse.ArgumentParser, include_full_run: bool = False) -> argparse.ArgumentParser:
    """Add common development flags to a script parser."""
    parser.add_argument("--smoke-test", action="store_true", help="Run a small fast sample for development.")
    if include_full_run:
        parser.add_argument("--full-run", action="store_true", help="Allow the full production sensitivity run.")
    return parser


def apply_smoke_test_overrides(config: dict[str, Any], smoke_test: bool) -> dict[str, Any]:
    """Return a copied config with smoke-test overrides applied when requested."""
    updated = copy.deepcopy(config)
    if not smoke_test:
        return updated

    smoke = updated.get("development", {}).get("smoke_test", {})
    if not smoke:
        raise KeyError("development.smoke_test must be configured for --smoke-test.")

    updated["project"]["start_date"] = smoke.get("start_date", updated["project"]["start_date"])
    end_date = str(smoke.get("end_date", updated["project"]["end_date"]))
    if len(end_date) == 10:
        end_date = f"{end_date} 23:00:00"
    updated["project"]["end_date"] = end_date
    updated["sample"]["years"] = sorted(
        set(pd.date_range(updated["project"]["start_date"], updated["project"]["end_date"], freq="d").year)
    )
    updated["sample"]["restrict_to_summer"] = False
    updated["fleet"]["n_classes"] = int(smoke.get("n_classes", updated["fleet"].get("n_classes", 100)))
    if "forecast_horizon_hours" in smoke:
        updated["dispatch"]["forecast_horizon_hours"] = int(smoke["forecast_horizon_hours"])
    updated["estimation"]["startup_cost_grid"] = list(smoke.get("startup_cost_grid", [0, 200, 500]))
    return updated


def smoke_suffix(smoke_test: bool) -> str:
    """Return a filename suffix for smoke outputs."""
    return "_smoke" if smoke_test else ""


def processed_csv(paths, stem: str, smoke_test: bool) -> Path:
    """Return a processed-data CSV path with an optional smoke suffix."""
    return paths.data_processed / f"{stem}{smoke_suffix(smoke_test)}.csv"


def table_csv(paths, stem: str, smoke_test: bool) -> Path:
    """Return a results-table CSV path with an optional smoke suffix."""
    return paths.results_tables / f"{stem}{smoke_suffix(smoke_test)}.csv"


def diagnostic_csv(paths, stem: str, smoke_test: bool) -> Path:
    """Return a diagnostics CSV path with an optional smoke suffix."""
    return paths.results_diagnostics / f"{stem}{smoke_suffix(smoke_test)}.csv"


def figure_path(paths, stem: str, smoke_test: bool, suffix: str = ".png") -> Path:
    """Return a figure path with an optional smoke suffix."""
    return paths.results_figures / f"{stem}{smoke_suffix(smoke_test)}{suffix}"


def startup_cost_grid_from_config(config: dict[str, Any]) -> list[float]:
    """Read the start-up cost grid from config, honoring smoke-test overrides."""
    estimation = config["estimation"]
    if "startup_cost_grid" in estimation:
        return [float(value) for value in estimation["startup_cost_grid"]]

    min_value = estimation.get("startup_cost_grid_min", 0)
    max_value = estimation.get("startup_cost_grid_max", 1000)
    step = estimation.get("startup_cost_grid_step", 25)
    values = []
    current = float(min_value)
    while current <= float(max_value) + 1e-9:
        values.append(current)
        current += float(step)
    return values


def log_run_context(
    logger: logging.Logger,
    script_name: str,
    smoke_test: bool,
    n_timestamps: int | None = None,
    n_classes: int | None = None,
    startup_grid_size: int | None = None,
    expected_dispatch_runs: int | None = None,
) -> None:
    """Log common run context at script startup."""
    logger.info("%s | smoke-test mode: %s", script_name, smoke_test)
    if n_timestamps is not None:
        logger.info("%s | timestamps used: %s", script_name, n_timestamps)
    if n_classes is not None:
        logger.info("%s | efficiency classes: %s", script_name, n_classes)
    if startup_grid_size is not None:
        logger.info("%s | startup-cost grid size: %s", script_name, startup_grid_size)
    if expected_dispatch_runs is not None:
        logger.info("%s | expected dispatch runs: %s", script_name, expected_dispatch_runs)


def guard_large_sensitivity_run(
    n_timestamps: int,
    n_classes: int,
    grid_size: int,
    smoke_test: bool,
    full_run: bool,
    max_smoke_like_evaluations: int = 100_000,
) -> None:
    """Refuse large sensitivity runs unless --full-run is explicit."""
    model_evaluations = n_timestamps * n_classes * grid_size
    if model_evaluations > max_smoke_like_evaluations:
        LOGGER.warning(
            "Large sensitivity run requested: timestamps=%s classes=%s grid=%s approximate evaluations=%s.",
            n_timestamps,
            n_classes,
            grid_size,
            model_evaluations,
        )
    if not smoke_test and not full_run and model_evaluations > max_smoke_like_evaluations:
        raise RuntimeError(
            "Refusing to run a large sensitivity analysis silently. Use --smoke-test for development "
            "or --full-run for the full production grid."
        )
