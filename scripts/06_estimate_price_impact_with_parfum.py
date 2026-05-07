from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

from startup_costs.config import load_config
from startup_costs.fundamental.interface import DEFAULT_PARFUM_SEARCH_TERMS, list_candidate_files, search_parfum_code
from startup_costs.logging_utils import setup_logging
from startup_costs.paths import ensure_project_directories, get_project_paths, require_existing_path


def main() -> None:
    """Inspect ParFUM read-only for future perturbation-based rho_t estimation."""
    config = load_config()
    paths = get_project_paths(config)
    ensure_project_directories(paths)
    logger = setup_logging(paths.results_logs / "06_estimate_price_impact_with_parfum.log", logger_name="06_price_impact")
    require_existing_path(paths.parfum_repo, "ParFUM repository")

    files = list_candidate_files(paths.parfum_repo)
    code_refs = search_parfum_code(paths.parfum_repo, DEFAULT_PARFUM_SEARCH_TERMS)
    report = paths.results_diagnostics / "parfum_price_model_inventory.md"

    with report.open("w", encoding="utf-8") as handle:
        handle.write("# ParFUM Price Model Inventory\n\n")
        handle.write("Generated read-only. No ParFUM files are modified or executed.\n\n")
        handle.write("## Purpose\n\n")
        handle.write(
            "This diagnostic prepares future estimation of rho_t by perturbing gas generation "
            "and rerunning the ParFUM market-clearing price model.\n\n"
        )
        handle.write("## Search Terms\n\n")
        for term in DEFAULT_PARFUM_SEARCH_TERMS:
            handle.write(f"- `{term}`\n")
        handle.write("\n## Candidate Data Files\n\n")
        if files.empty:
            handle.write("No candidate CSV/Excel files found.\n")
        else:
            cols = ["relative_path", "suffix", "size_mb", "mentions_gas", "mentions_price", "mentions_availability", "mentions_generation"]
            handle.write("| relative_path | suffix | size_mb | gas | price | availability | generation |\n")
            handle.write("| --- | --- | ---: | --- | --- | --- | --- |\n")
            for _, row in files.head(100)[cols].iterrows():
                handle.write(
                    f"| {row['relative_path']} | {row['suffix']} | {row['size_mb']:.3f} | "
                    f"{row['mentions_gas']} | {row['mentions_price']} | {row['mentions_availability']} | {row['mentions_generation']} |\n"
                )
        handle.write("\n## Code References\n\n")
        if code_refs.empty:
            handle.write("No code references found for the configured search terms.\n")
        else:
            handle.write("| term | relative_path | line | snippet |\n")
            handle.write("| --- | --- | ---: | --- |\n")
            for _, row in code_refs.head(300).iterrows():
                snippet = str(row["snippet"]).replace("|", "\\|")
                handle.write(f"| {row['term']} | {row['relative_path']} | {row['line']} | `{snippet}` |\n")
        handle.write("\n## TODO\n\n")
        handle.write("- Identify the ParFUM market-clearing entry point.\n")
        handle.write("- Identify how gas generation can be overridden without modifying ParFUM inputs in place.\n")
        handle.write("- Run baseline and perturbed price simulations in a controlled temporary output location.\n")
        handle.write("- Compute `rho_t = -(P_perturbed - P_base) / perturbation_mw`.\n")

    code_refs.to_csv(paths.results_diagnostics / "parfum_price_model_code_references.csv", index=False)
    logger.info("Saved ParFUM price model inventory to %s", report)


if __name__ == "__main__":
    main()
