"""Configuration loading utilities."""

from __future__ import annotations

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

    return config


def get_config_value(config: dict[str, Any], section: str, key: str, default: Any = None) -> Any:
    """Read a nested config value with an explicit default."""
    return config.get(section, {}).get(key, default)

