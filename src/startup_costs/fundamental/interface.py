"""Read-only interface and inspection helpers for ParFUM integration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

DEFAULT_PARFUM_SEARCH_TERMS = [
    "gas_avail",
    "gas generation",
    "available capacity",
    "installed capacity",
    "da_price",
    "fuel costs",
    "input_fuel_costs",
    "input_installed_capacity",
    "merit order",
    "price",
    "residual demand",
    "demand",
    "renewables",
    "dispatch",
]


@dataclass
class FundamentalModelInterface:
    """Placeholder interface for connecting to the ParFUM price model."""

    parfum_repo: Path

    def load_inputs(self) -> None:
        """Load fundamental-model inputs.

        TODO: map ParFUM input files and model classes after inspecting the
        repository. This project must not modify ParFUM files.
        """
        raise NotImplementedError("ParFUM input loading is not implemented yet. Use inspection utilities first.")

    def run_price_model(self, dispatch_input: pd.DataFrame) -> pd.Series:
        """Run the fundamental price model for a dispatch input."""
        raise NotImplementedError("ParFUM price-model execution is not implemented yet.")

    def compute_price_for_gas_generation(self, gas_generation_series: pd.Series) -> pd.Series:
        """Compute prices implied by a gas generation path."""
        raise NotImplementedError("Gas-generation-to-price feedback through ParFUM is not implemented yet.")

    def inspect_parfum_repository(self) -> dict[str, pd.DataFrame]:
        """Inspect likely ParFUM data files and code references read-only."""
        return {
            "candidate_files": list_candidate_files(self.parfum_repo),
            "code_references": search_parfum_code(self.parfum_repo, DEFAULT_PARFUM_SEARCH_TERMS),
        }

    def run_price_model_with_gas_override(
        self,
        gas_generation_series: pd.Series,
        start_date: str,
        end_date: str,
    ) -> pd.Series:
        """Run ParFUM prices with an overridden gas generation path."""
        raise NotImplementedError(
            "ParFUM gas-generation override is not implemented yet. Future work must identify "
            "the ParFUM entry point for market clearing, map gas generation into its input schema, "
            f"run the model from {start_date} to {end_date}, and return simulated prices."
        )

    def estimate_price_impact_by_perturbation(
        self,
        base_gas_generation: pd.Series,
        perturbation_mw: float,
        start_date: str,
        end_date: str,
    ) -> pd.Series:
        """Estimate rho_t by perturbing gas generation in ParFUM."""
        raise NotImplementedError(
            "Perturbation-based price-impact estimation is not connected yet. Future work should "
            "run ParFUM for base gas generation and for base + perturbation_mw, then compute "
            "rho_t = -(P_perturbed - P_base) / perturbation_mw."
        )


def list_csv_excel_files(root: str | Path, max_files: int | None = None) -> pd.DataFrame:
    """List CSV and Excel files below a root directory."""
    root_path = Path(root)
    if not root_path.exists():
        raise FileNotFoundError(f"Repository path not found: {root_path}")
    suffixes = {".csv", ".xlsx", ".xls"}
    rows = []
    for file_path in root_path.rglob("*"):
        if file_path.is_file() and file_path.suffix.lower() in suffixes:
            stat = file_path.stat()
            rows.append(
                {
                    "path": str(file_path),
                    "relative_path": str(file_path.relative_to(root_path)),
                    "suffix": file_path.suffix.lower(),
                    "size_mb": stat.st_size / 1_000_000,
                    "modified_time": pd.Timestamp.fromtimestamp(stat.st_mtime),
                }
            )
            if max_files is not None and len(rows) >= max_files:
                break
    return pd.DataFrame(rows).sort_values(["suffix", "relative_path"]) if rows else pd.DataFrame()


def list_candidate_files(parfum_repo: str | Path) -> pd.DataFrame:
    """List candidate data files with simple keyword flags for later mapping."""
    inventory = list_csv_excel_files(parfum_repo)
    if inventory.empty:
        return inventory
    lower = inventory["relative_path"].str.lower()
    inventory["mentions_gas"] = lower.str.contains("gas")
    inventory["mentions_price"] = lower.str.contains("price|da|day")
    inventory["mentions_availability"] = lower.str.contains("avail|outage|capacity")
    inventory["mentions_generation"] = lower.str.contains("generation|gen|actual")
    return inventory


def inspect_columns(file_path: str | Path, sheet_name: str | int = 0, nrows: int = 5) -> dict[str, object]:
    """Inspect columns and a small preview for a CSV or Excel file."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        preview = pd.read_csv(path, nrows=nrows)
    elif suffix in {".xlsx", ".xls"}:
        preview = pd.read_excel(path, sheet_name=sheet_name, nrows=nrows)
    else:
        raise ValueError(f"Unsupported file type: {path}")
    return {
        "path": str(path),
        "columns": list(preview.columns),
        "n_preview_rows": len(preview),
        "preview": preview,
    }


def search_parfum_code(
    parfum_repo: str | Path,
    search_terms: list[str] | None = None,
    suffixes: tuple[str, ...] = (".py", ".yaml", ".yml", ".toml", ".md"),
    max_matches_per_term: int = 100,
) -> pd.DataFrame:
    """Search ParFUM source/config text files for relevant price-model terms."""
    root = Path(parfum_repo)
    if not root.exists():
        raise FileNotFoundError(f"ParFUM repository not found: {root}")
    terms = search_terms or DEFAULT_PARFUM_SEARCH_TERMS
    rows = []
    files = [path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in suffixes]
    for term in terms:
        term_lower = term.lower()
        matches_for_term = 0
        for path in files:
            try:
                lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for line_no, line in enumerate(lines, start=1):
                if term_lower in line.lower():
                    rows.append(
                        {
                            "term": term,
                            "relative_path": str(path.relative_to(root)),
                            "line": line_no,
                            "snippet": line.strip()[:240],
                        }
                    )
                    matches_for_term += 1
                    if matches_for_term >= max_matches_per_term:
                        break
            if matches_for_term >= max_matches_per_term:
                break
    return pd.DataFrame(rows)
