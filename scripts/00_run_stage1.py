"""Run the complete Stage 1 calibration workflow from one entry point.

Stage 1 is the historical calibration and validation workflow with observed
prices treated as exogenous. This orchestrator deliberately does not implement
ParFUM coupling, price feedback, or fixed-point iteration. It only runs the
existing Stage 1 scripts in the required order:

1. Build the canonical historical dataset.
2. Estimate must-run generation.
3. Build the synthetic flexible gas fleet.
4. Run the startup-cost sensitivity and write Stage 1 diagnostics.

When this file is started directly from an IDE without command-line arguments,
the ``stage1_run`` block in ``config/config.yaml`` controls smoke/full mode.
Command-line flags can still be used for shell runs.
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from _bootstrap import add_src_to_path


add_src_to_path()

from startup_costs.config import load_config  # noqa: E402
from startup_costs.logging_utils import setup_logging  # noqa: E402
from startup_costs.paths import ensure_project_directories, get_project_paths  # noqa: E402


LOGGER = logging.getLogger("stage1_runner")


@dataclass(frozen=True)
class Stage1Step:
    """One executable workflow step."""

    label: str
    script: str
    args: tuple[str, ...] = ()


@dataclass(frozen=True)
class Stage1RunOptions:
    """Resolved run settings for this orchestration call."""

    smoke_test: bool
    full_run: bool
    skip_data_prep: bool
    include_single_dispatch: bool


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the Stage 1 historical startup-cost calibration workflow."
    )
    mode = parser.add_mutually_exclusive_group(required=False)
    mode.add_argument(
        "--smoke-test",
        action="store_true",
        default=False,
        help="Run the fast smoke workflow using smoke-test overrides.",
    )
    mode.add_argument(
        "--full-run",
        action="store_true",
        default=False,
        help="Run the full Stage 1 calibration. This can take substantially longer.",
    )
    parser.add_argument(
        "--skip-data-prep",
        action="store_true",
        help="Skip dataset, must-run, and fleet rebuilds; run only sensitivity/reporting.",
    )
    parser.add_argument(
        "--include-single-dispatch",
        action="store_true",
        help=(
            "Also run scripts/04_run_exogenous_price_dispatch.py for the configured "
            "single startup_cost_per_mw before the sensitivity grid."
        ),
    )
    return parser.parse_args()


def resolve_run_options(args: argparse.Namespace, config: dict) -> Stage1RunOptions:
    run_config = config.get("stage1_run", {})
    if args.smoke_test or args.full_run:
        mode = "smoke-test" if args.smoke_test else "full-run"
    else:
        mode = str(run_config.get("mode", "smoke-test")).strip().lower().replace("_", "-")

    if mode not in {"smoke-test", "full-run"}:
        raise ValueError("stage1_run.mode must be either 'smoke-test' or 'full-run'.")

    return Stage1RunOptions(
        smoke_test=mode == "smoke-test",
        full_run=mode == "full-run",
        skip_data_prep=bool(args.skip_data_prep or run_config.get("skip_data_prep", False)),
        include_single_dispatch=bool(
            args.include_single_dispatch or run_config.get("include_single_dispatch", False)
        ),
    )


def build_steps(options: Stage1RunOptions) -> list[Stage1Step]:
    mode_args = ("--smoke-test",) if options.smoke_test else ()
    sensitivity_args = ("--smoke-test",) if options.smoke_test else ("--full-run",)

    steps: list[Stage1Step] = []
    if not options.skip_data_prep:
        steps.extend(
            [
                Stage1Step("Build canonical dataset", "scripts/01_build_dataset.py", mode_args),
                Stage1Step("Estimate must-run", "scripts/02_estimate_must_run.py", mode_args),
                Stage1Step("Build synthetic fleet", "scripts/03_build_synthetic_fleet.py", mode_args),
            ]
        )

    if options.include_single_dispatch:
        steps.append(
            Stage1Step(
                "Run configured single dispatch",
                "scripts/04_run_exogenous_price_dispatch.py",
                mode_args,
            )
        )

    steps.append(
        Stage1Step(
            "Run Stage 1 startup-cost sensitivity",
            "scripts/05_startup_cost_sensitivity.py",
            sensitivity_args,
        )
    )
    return steps


def run_step(step: Stage1Step, project_root: Path) -> None:
    command = [sys.executable, "-B", step.script, *step.args]
    LOGGER.info("Starting: %s", step.label)
    LOGGER.info("Command: %s", " ".join(command))
    started = time.perf_counter()
    subprocess.run(command, cwd=project_root, check=True)
    elapsed = time.perf_counter() - started
    LOGGER.info("Finished: %s (%.1f seconds)", step.label, elapsed)


def main() -> None:
    args = parse_args()
    project_root = Path(__file__).resolve().parents[1]
    config = load_config(project_root / "config" / "config.yaml")
    options = resolve_run_options(args, config)
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    setup_logging(paths.results_logs / "00_run_stage1.log")

    mode_name = "smoke-test" if options.smoke_test else "full-run"
    case_name = config.get("stage1_run", {}).get("case_name", "missing")
    LOGGER.info("Running Stage 1 workflow in %s mode.", mode_name)
    LOGGER.info("Case name: %s", case_name)
    LOGGER.info("Skip data prep: %s", options.skip_data_prep)
    LOGGER.info("Include single dispatch: %s", options.include_single_dispatch)
    LOGGER.info("Project root: %s", project_root)
    LOGGER.info("Config file: %s", project_root / "config" / "config.yaml")
    LOGGER.info(
        "Stage 1 dispatch rule: %s",
        config.get("dispatch", {}).get("rule", "missing"),
    )
    LOGGER.info(
        "Forecast horizon hours: %s",
        config.get("dispatch", {}).get("forecast_horizon_hours", "missing"),
    )

    started = time.perf_counter()
    for step in build_steps(options):
        run_step(step, project_root)

    elapsed = time.perf_counter() - started
    LOGGER.info("Stage 1 workflow completed in %.1f seconds.", elapsed)
    LOGGER.info("Report folder: %s", paths.results_reports)
    LOGGER.info("Figure folder: %s", paths.results_figures / "stage1_calibration")
    LOGGER.info("Table folder: %s", paths.results_tables / "stage1_calibration")


if __name__ == "__main__":
    main()
