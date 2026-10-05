from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import argparse
import copy
import logging
import os
from pathlib import Path

import pandas as pd

from startup_costs.config import apply_active_technology_profile, load_config
from startup_costs.data.gas_availability import (
    build_registered_gas_availability_from_events,
    build_production_unit_capacity_timeseries,
    fetch_entsoe_gas_outage_events,
    fetch_entsoe_gas_production_unit_capacity,
)
from startup_costs.development import add_development_arguments, apply_smoke_test_overrides
from startup_costs.logging_utils import setup_logging
from startup_costs.paths import ensure_project_directories, get_project_paths
from startup_costs.utils.time import make_hourly_index


def main() -> None:
    parser = add_development_arguments(argparse.ArgumentParser())
    parser.add_argument("--start-date", default=None, help="Override outage API start date.")
    parser.add_argument("--end-date", default=None, help="Override outage API end date.")
    parser.add_argument(
        "--all-technologies",
        action="store_true",
        help="Fetch outage and 14.1.B capacity artifacts for every configured technology profile.",
    )
    parser.add_argument(
        "--technologies",
        nargs="+",
        default=None,
        help="Technology profile keys to fetch. Defaults to the active profile, or all profiles with --all-technologies.",
    )
    parser.add_argument(
        "--skip-production-unit-capacity",
        action="store_true",
        help="Skip ENTSO-E 14.1.B Installed Capacity Per Production Unit fetch.",
    )
    parser.add_argument(
        "--only-production-unit-capacity",
        action="store_true",
        help="Fetch only ENTSO-E 14.1.B production-unit capacity and skip outage-event outputs.",
    )
    parser.add_argument(
        "--entsoe-timeout",
        type=int,
        default=20,
        help="ENTSO-E API request timeout in seconds.",
    )
    args = parser.parse_args()

    if args.entsoe_timeout != 20:
        from entsoe.config.config import set_config

        set_config(security_token=os.environ.get("ENTSOE_API"), timeout=args.entsoe_timeout)

    config = apply_smoke_test_overrides(load_config(), args.smoke_test)
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "09_fetch_gas_outage_availability.log", logger_name="09_gas_outages")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    fetch_configs = _technology_fetch_configs(config, args)
    reports = [
        _fetch_one_technology(
            tech_config,
            technology_name,
            args,
            logger,
        )
        for technology_name, tech_config in fetch_configs
    ]
    report = pd.DataFrame(reports)
    report_path = _with_smoke_suffix(paths.results_diagnostics / "thermal_outage_api_fetch_report.csv", args.smoke_test)
    report.to_csv(report_path, index=False)
    logger.info("Saved thermal outage API outputs and report to %s.", report_path)


def _technology_fetch_configs(config: dict, args: argparse.Namespace) -> list[tuple[str, dict]]:
    technology = config.get("technology", {})
    profiles = technology.get("profiles", {})
    if args.technologies:
        names = args.technologies
    elif args.all_technologies:
        names = list(profiles)
    else:
        names = [technology.get("active", "gas")]

    fetch_configs: list[tuple[str, dict]] = []
    for name in names:
        if name not in profiles:
            raise KeyError(f"Unknown technology profile: {name}")
        tech_config = copy.deepcopy(config)
        tech_config.setdefault("technology", {})["active"] = name
        tech_config = apply_active_technology_profile(tech_config)
        fetch_configs.append((name, tech_config))
    return fetch_configs


def _fetch_one_technology(
    config: dict,
    technology_name: str,
    args: argparse.Namespace,
    logger,
) -> dict:
    gas_config = config.get("gas_availability", {})
    api_config = gas_config.get("api", {})
    start_date = args.start_date or api_config.get("start_date") or config["project"]["start_date"]
    end_date = args.end_date or api_config.get("end_date") or config["project"]["end_date"]
    production_type = gas_config.get("production_type", "Fossil Gas")
    psr_type = gas_config.get("psr_type", "B04")

    logger.info(
        "Fetching thermal outage API data for technology=%s, %s to %s, production_type=%s, psr_type=%s.",
        technology_name,
        start_date,
        end_date,
        production_type,
        psr_type,
    )
    raw = pd.DataFrame()
    normalized = pd.DataFrame()
    registered = pd.DataFrame()

    raw_path = _resolve_project_output(
        api_config.get("output_raw_file", "data/external/entsoe_gas_outages_raw.csv"),
        config,
        smoke_test=args.smoke_test,
    )
    normalized_path = _resolve_project_output(
        api_config.get("output_normalized_file", "data/external/entsoe_gas_outages_normalized.csv"),
        config,
        smoke_test=args.smoke_test,
    )
    registered_path = _resolve_project_output(
        api_config.get("output_registered_availability_file", "data/processed/gas_registered_availability.csv"),
        config,
        smoke_test=args.smoke_test,
    )

    target_index = make_hourly_index(start_date, end_date, freq=config["project"].get("frequency", "60min"))
    if not args.only_production_unit_capacity:
        raw, normalized = fetch_entsoe_gas_outage_events(start_date, end_date, production_type=production_type)
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        normalized_path.parent.mkdir(parents=True, exist_ok=True)
        registered_path.parent.mkdir(parents=True, exist_ok=True)
        raw.to_csv(raw_path, index=False)
        normalized.to_csv(normalized_path, index=False)
        registered = build_registered_gas_availability_from_events(
            normalized,
            target_index=target_index,
            production_type=production_type,
        )
        registered.to_csv(registered_path, index_label="DateTime")

    production_unit_units_path = _resolve_project_output(
        api_config.get(
            "output_production_unit_capacity_units_file",
            "data/external/entsoe_gas_production_unit_capacity_units.csv",
        ),
        config,
        smoke_test=args.smoke_test,
    )
    production_unit_timeseries_path = _resolve_project_output(
        api_config.get(
            "output_production_unit_capacity_file",
            "data/processed/gas_production_unit_capacity.csv",
        ),
        config,
        smoke_test=args.smoke_test,
    )
    production_unit_units_path.parent.mkdir(parents=True, exist_ok=True)
    production_unit_timeseries_path.parent.mkdir(parents=True, exist_ok=True)
    production_unit_units = pd.DataFrame()
    production_unit_timeseries = pd.DataFrame(index=target_index)

    if not args.skip_production_unit_capacity:
        logger.info("Fetching ENTSO-E 14.1.B production-unit capacity for %s to %s.", start_date, end_date)
        production_unit_units = fetch_entsoe_gas_production_unit_capacity(
            start_date,
            end_date,
            psr_type=psr_type,
        )
        production_unit_units.to_csv(production_unit_units_path, index=False)
        production_unit_timeseries = build_production_unit_capacity_timeseries(
            production_unit_units,
            target_index=target_index,
        )
        production_unit_timeseries.to_csv(production_unit_timeseries_path, index_label="DateTime")

    return {
        "technology": technology_name,
        "start_date": start_date,
        "end_date": end_date,
        "production_type": production_type,
        "psr_type": psr_type,
        "raw_rows": len(raw),
        "normalized_rows": len(normalized),
        "unique_units": int(normalized["UnitID"].nunique()) if "UnitID" in normalized else 0,
        "registered_capacity_mw": float(registered["gas_outage_registered_capacity"].max())
        if "gas_outage_registered_capacity" in registered
        else 0.0,
        "production_unit_capacity_rows": len(production_unit_units),
        "production_unit_capacity_mw": float(production_unit_timeseries["gas_production_unit_capacity"].max())
        if "gas_production_unit_capacity" in production_unit_timeseries
        else 0.0,
        "raw_output": str(raw_path),
        "normalized_output": str(normalized_path),
        "registered_output": str(registered_path),
        "production_unit_capacity_units_output": str(production_unit_units_path),
        "production_unit_capacity_output": str(production_unit_timeseries_path),
    }


def _resolve_project_output(path_value: str, config: dict, *, smoke_test: bool = False) -> Path:
    path = Path(path_value)
    resolved = path if path.is_absolute() else Path(config["paths"]["project_root"]) / path
    return _with_smoke_suffix(resolved, smoke_test)


def _with_smoke_suffix(path: Path, smoke_test: bool) -> Path:
    if not smoke_test:
        return path
    return path.with_name(f"{path.stem}_smoke{path.suffix}")


if __name__ == "__main__":
    main()
