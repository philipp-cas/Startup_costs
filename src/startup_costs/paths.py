"""Path resolution and directory creation helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ProjectPaths:
    """Resolved project and output paths."""

    project_root: Path
    parfum_repo: Path
    data_raw: Path
    data_interim: Path
    data_processed: Path
    data_external: Path
    results_figures: Path
    results_tables: Path
    results_reports: Path
    results_logs: Path
    results_diagnostics: Path


def resolve_path(path_value: str | Path, base: Path | None = None) -> Path:
    """Resolve a possibly relative path using pathlib."""
    path = Path(path_value).expanduser()
    if not path.is_absolute() and base is not None:
        path = base / path
    return path.resolve()


def get_project_paths(config: dict[str, Any]) -> ProjectPaths:
    """Build resolved paths from the project configuration."""
    paths_config = config.get("paths", {})
    project_root = resolve_path(paths_config["project_root"])
    parfum_repo = resolve_path(paths_config["parfum_repo"])

    return ProjectPaths(
        project_root=project_root,
        parfum_repo=parfum_repo,
        data_raw=project_root / "data" / "raw",
        data_interim=project_root / "data" / "interim",
        data_processed=project_root / "data" / "processed",
        data_external=project_root / "data" / "external",
        results_figures=project_root / "results" / "figures",
        results_tables=project_root / "results" / "tables",
        results_reports=project_root / "results" / "reports",
        results_logs=project_root / "results" / "logs",
        results_diagnostics=project_root / "results" / "diagnostics",
    )


def ensure_project_directories(paths: ProjectPaths) -> None:
    """Create project output directories if they do not exist."""
    for directory in [
        paths.data_raw,
        paths.data_interim,
        paths.data_processed,
        paths.data_external,
        paths.results_figures,
        paths.results_tables,
        paths.results_reports,
        paths.results_logs,
        paths.results_diagnostics,
    ]:
        directory.mkdir(parents=True, exist_ok=True)


def require_existing_path(path: Path, description: str) -> None:
    """Raise a clear error if a required path does not exist."""
    if not path.exists():
        raise FileNotFoundError(f"{description} does not exist: {path}")
