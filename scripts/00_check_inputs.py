from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

from startup_costs.config import load_config
from startup_costs.fundamental.interface import list_candidate_files
from startup_costs.logging_utils import setup_logging
from startup_costs.paths import ensure_project_directories, get_project_paths, require_existing_path


def main() -> None:
    config = load_config()
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "00_check_inputs.log", logger_name="00_check_inputs")

    logger.info("Project root: %s", paths.project_root)
    logger.info("ParFUM repo: %s", paths.parfum_repo)
    require_existing_path(paths.parfum_repo, "ParFUM repository")

    inventory = list_candidate_files(paths.parfum_repo)
    output = paths.results_diagnostics / "input_inventory.csv"
    inventory.to_csv(output, index=False)
    logger.info("Saved inventory with %s candidate files to %s", len(inventory), output)

    if not inventory.empty:
        preferred = inventory[
            inventory[["mentions_gas", "mentions_price", "mentions_availability", "mentions_generation"]].any(axis=1)
        ]
        preview = preferred if not preferred.empty else inventory
        logger.info("Top candidate files:\n%s", preview.head(50)[["relative_path", "size_mb"]].to_string(index=False))


if __name__ == "__main__":
    main()

