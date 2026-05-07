from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

from startup_costs.config import load_config
from startup_costs.fundamental.parfum_inventory import build_parfum_inventory, write_parfum_inventory_report
from startup_costs.logging_utils import setup_logging
from startup_costs.paths import ensure_project_directories, get_project_paths, require_existing_path


def main() -> None:
    config = load_config()
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "07_inspect_parfum_repository.log", logger_name="07_parfum_inventory")
    require_existing_path(paths.parfum_repo, "ParFUM repository")

    inventory = build_parfum_inventory(paths.parfum_repo)
    report = write_parfum_inventory_report(inventory, paths.results_diagnostics / "parfum_inventory.md")
    inventory["code_references"].to_csv(paths.results_diagnostics / "parfum_inventory_code_references.csv", index=False)
    logger.info("Saved ParFUM inventory report to %s", report)


if __name__ == "__main__":
    main()
