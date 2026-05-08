"""Configuration loading utilities."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml


def default_project_root() -> Path:
    """Return the project root inferred from the installed source layout."""
    return Path(__file__).resolve().parents[2]


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load the YAML project configuration.

    Parameters
    ----------
    config_path:
        Optional path to a YAML config file. If omitted, `config/config.yaml`
        below the project root is used.
    """
    path = Path(config_path) if config_path else default_project_root() / "config" / "config.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    with path.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle) or {}

    if "paths" not in config:
        raise KeyError("Configuration must contain a 'paths' section.")
    if "project" not in config:
        raise KeyError("Configuration must contain a 'project' section.")

    return apply_active_technology_profile(config)


def apply_active_technology_profile(config: dict[str, Any]) -> dict[str, Any]:
    """Apply the configured thermal-technology profile to legacy gas columns.

    The Stage 1 code was originally built for gas and still uses internal
    column names such as ``gas_act`` and ``gas_avail``. To support hard coal and
    lignite without a risky repository-wide rename, technology profiles map the
    selected production type onto those canonical internal columns.
    """
    technology = config.get("technology", {})
    active = technology.get("active")
    if not active:
        return config

    profiles = technology.get("profiles", {})
    if active not in profiles:
        raise KeyError(f"technology.active={active!r} has no matching technology.profiles entry.")

    result = copy.deepcopy(config)
    profile = result["technology"]["profiles"][active] or {}
    result["technology"]["active_profile"] = profile

    defaults = result.setdefault("parfum_default_sources", {})
    for key in [
        "generation_col",
        "availability_factor_col",
        "installed_capacity_col",
        "fuel_cost_col",
    ]:
        if key in profile:
            defaults[key] = profile[key]

    gas_availability = result.setdefault("gas_availability", {})
    for source_key, target_key in [
        ("production_type", "production_type"),
        ("map_code", "map_code"),
        ("capacity_basis", "capacity_basis"),
        ("psr_type", "psr_type"),
        ("production_unit_capacity_file", "production_unit_capacity_file"),
    ]:
        if source_key in profile:
            gas_availability[target_key] = profile[source_key]
    if profile.get("api"):
        gas_availability.setdefault("api", {}).update(profile["api"])

    fuel_costs = result.setdefault("fuel_costs", {})
    if "co2_t_per_mwh_th" in profile:
        fuel_costs["co2_t_per_mwh_th"] = profile["co2_t_per_mwh_th"]
        # Keep the old key in sync because existing code and reports still
        # reference it for the gas baseline.
        fuel_costs["gas_co2_t_per_mwh_th"] = profile["co2_t_per_mwh_th"]
    if "fixed_fuel_cost_eur_per_mwh_th" in profile:
        fuel_costs["fixed_fuel_cost_eur_per_mwh_th"] = profile["fixed_fuel_cost_eur_per_mwh_th"]

    for section in ["fleet", "dispatch", "estimation"]:
        overrides = profile.get(section, {})
        if overrides:
            result.setdefault(section, {}).update(overrides)

    return result


def get_config_value(config: dict[str, Any], section: str, key: str, default: Any = None) -> Any:
    """Read a nested config value with an explicit default."""
    return config.get(section, {}).get(key, default)
