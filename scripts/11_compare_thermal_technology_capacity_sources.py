from __future__ import annotations

from _bootstrap import add_src_to_path

add_src_to_path()

import argparse
import copy
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from startup_costs.config import apply_active_technology_profile, load_config
from startup_costs.paths import ensure_project_directories, get_project_paths


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare generation, capacity, and availability for configured thermal technologies."
    )
    parser.add_argument("--start-date", default="2022-01-01 00:00:00")
    parser.add_argument("--end-date", default=None)
    parser.add_argument(
        "--technologies",
        nargs="+",
        default=None,
        help="Technology profile keys to plot. Defaults to all configured profiles.",
    )
    args = parser.parse_args()

    base_config = load_config()
    paths = get_project_paths(base_config)
    ensure_project_directories(paths)

    profiles = base_config.get("technology", {}).get("profiles", {})
    technologies = args.technologies or list(profiles)
    frames = []
    for technology in technologies:
        if technology not in profiles:
            raise KeyError(f"Unknown technology profile: {technology}")
        tech_config = copy.deepcopy(base_config)
        tech_config["technology"]["active"] = technology
        tech_config = apply_active_technology_profile(tech_config)
        frames.append(build_technology_comparison(tech_config, technology))

    combined = pd.concat(frames, axis=0).sort_index()
    combined = combined.loc[combined.index >= pd.Timestamp(args.start_date)]
    if args.end_date:
        combined = combined.loc[combined.index <= pd.Timestamp(args.end_date)]

    output_dir = paths.results_figures / "thermal_capacity_availability_comparison_2022_2026"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_csv = paths.results_diagnostics / "thermal_capacity_availability_comparison_2022_2026.csv"
    combined.to_csv(output_csv, index_label="DateTime")

    plot_all_technologies(
        combined,
        output_dir / "thermal_capacity_availability_generation_all_technologies_hourly.png",
        resample_freq=None,
        title="Thermal capacity, availability, and actual output by technology, hourly",
    )
    for technology in technologies:
        tech_frame = combined.loc[combined["technology"].eq(technology)].copy()
        plot_single_technology(
            tech_frame,
            output_dir / f"{technology}_capacity_availability_generation_hourly.png",
            resample_freq=None,
            title=f"{technology}: capacity, availability, and actual output, hourly",
        )

    summary = summarize(combined)
    summary_path = paths.results_diagnostics / "thermal_capacity_availability_comparison_summary_2022_2026.csv"
    summary.to_csv(summary_path, index=False)
    print(f"Saved comparison data to {output_csv}")
    print(f"Saved summary to {summary_path}")
    print(f"Saved figures to {output_dir}")


def build_technology_comparison(config: dict, technology: str) -> pd.DataFrame:
    paths = get_project_paths(config)
    parfum_repo = Path(config["paths"]["parfum_repo"])
    sources = config["parfum_default_sources"]
    gas_config = config["gas_availability"]
    saved = gas_config.get("saved_outputs", {})
    production_type = gas_config["production_type"]

    generation = _read_table(parfum_repo / sources["generation_file"])
    index = generation.index
    result = pd.DataFrame(index=index)
    result["technology"] = technology
    result["production_type"] = production_type
    result["actual_generation_mw"] = _series(generation, sources["generation_col"])

    availability_factor = _series(
        _read_table(parfum_repo / sources["availability_factor_file"]),
        sources["availability_factor_col"],
    ).reindex(index)
    installed = _series(
        _read_table(parfum_repo / sources["installed_capacity_file"]),
        sources["installed_capacity_col"],
    ).sort_index().reindex(index, method="ffill").bfill()
    result["installed_capacity_mw"] = installed
    result["base_capacity_installed_total_mw"] = installed
    result["availability_factor"] = availability_factor
    result["technical_available_capacity_mw"] = (
        installed * availability_factor
    ).clip(lower=0)
    result["available_capacity_installed_times_availability_factor_mw"] = result[
        "technical_available_capacity_mw"
    ]

    if saved.get("enabled", False):
        result["saved_outage_installed_capacity_mw"] = _read_saved_production_type_series(
            _resolve_path(saved.get("ts_ins_file"), config),
            production_type,
            index,
        )
        result["saved_outage_available_capacity_mw"] = _read_saved_production_type_series(
            _resolve_path(saved.get("ts_pt_av_abs_file"), config),
            production_type,
            index,
        )
        result["outage_unavailable_capacity_saved_mw"] = (
            result["saved_outage_installed_capacity_mw"] - result["saved_outage_available_capacity_mw"]
        ).clip(lower=0)
        result["base_capacity_saved_installed_mw"] = result["saved_outage_installed_capacity_mw"]
        result["available_capacity_saved_installed_minus_outages_mw"] = result[
            "saved_outage_available_capacity_mw"
        ]

    production_unit_file = gas_config.get("production_unit_capacity_file")
    if production_unit_file:
        production_unit_path = _resolve_path(production_unit_file, config)
        if production_unit_path.exists():
            production_unit = _read_table(production_unit_path)
            if "gas_production_unit_capacity" in production_unit.columns:
                result["production_unit_capacity_14_1_b_mw"] = _series(
                    production_unit,
                    "gas_production_unit_capacity",
                ).reindex(index).ffill().bfill()
                result["base_capacity_entsoe_14_1_b_mw"] = result["production_unit_capacity_14_1_b_mw"]
                if "outage_unavailable_capacity_saved_mw" in result:
                    result["available_capacity_14_1_b_minus_saved_outages_mw"] = (
                        result["base_capacity_entsoe_14_1_b_mw"] - result["outage_unavailable_capacity_saved_mw"]
                    ).clip(lower=0)

    registered_path = _resolve_path(
        gas_config.get("registered_availability_file")
        or gas_config.get("api", {}).get("output_registered_availability_file"),
        config,
    )
    if (
        gas_config.get("capacity_basis") in {"registered_available_capacity", "registered_capacity", "production_unit_available_capacity"}
        and registered_path
        and registered_path.exists()
    ):
        registered = _read_table(registered_path)
        column_map = {
            "gas_outage_registered_capacity": "registered_outage_capacity_mw",
            "gas_outage_registered_available_capacity": "registered_outage_available_capacity_mw",
            "gas_outage_registered_unavailable_capacity": "registered_outage_unavailable_capacity_mw",
        }
        for source_col, target_col in column_map.items():
            if source_col in registered.columns:
                result[target_col] = _series(registered, source_col).reindex(index).ffill().bfill()
        if "registered_outage_capacity_mw" in result:
            result["base_capacity_outage_registered_mw"] = result["registered_outage_capacity_mw"]
        if "registered_outage_available_capacity_mw" in result:
            result["available_capacity_outage_registered_minus_outages_mw"] = result[
                "registered_outage_available_capacity_mw"
            ]

    result["generation_to_installed_ratio"] = (
        result["actual_generation_mw"] / result["installed_capacity_mw"].replace(0, pd.NA)
    )
    result["generation_to_saved_available_ratio"] = (
        result["actual_generation_mw"]
        / result.get("saved_outage_available_capacity_mw", pd.Series(index=index, dtype=float)).replace(0, pd.NA)
    )
    return result


def plot_all_technologies(
    df: pd.DataFrame,
    output_path: Path,
    resample_freq: str | None,
    title: str,
) -> None:
    technologies = list(dict.fromkeys(df["technology"].dropna()))
    fig, axes = plt.subplots(len(technologies), 1, figsize=(13, 4.0 * len(technologies)), sharex=True)
    if len(technologies) == 1:
        axes = [axes]
    for ax, technology in zip(axes, technologies):
        plot_single_technology_on_axis(df.loc[df["technology"].eq(technology)], ax, technology, resample_freq)
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_single_technology(
    df: pd.DataFrame,
    output_path: Path,
    resample_freq: str | None,
    title: str,
) -> None:
    fig, ax = plt.subplots(figsize=(13, 5.5))
    technology = str(df["technology"].dropna().iloc[0]) if not df.empty else "technology"
    plot_single_technology_on_axis(df, ax, technology, resample_freq)
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_single_technology_on_axis(
    df: pd.DataFrame,
    ax,
    technology: str,
    resample_freq: str | None,
) -> None:
    plot_data = df.drop(columns=["technology", "production_type"], errors="ignore")
    if resample_freq:
        plot_data = plot_data.resample(resample_freq).mean(numeric_only=True)
    columns = [
        ("actual_generation_mw", "actual generation", "black", 1.3, "-"),
        ("base_capacity_installed_total_mw", "base: installed total capacity", "tab:gray", 1.0, ":"),
        (
            "available_capacity_installed_times_availability_factor_mw",
            "available: installed * availability factor",
            "tab:blue",
            1.2,
            "-",
        ),
        (
            "available_capacity_saved_installed_minus_outages_mw",
            "available: saved installed capacity minus saved outages",
            "tab:green",
            1.5,
            "-",
        ),
        ("base_capacity_entsoe_14_1_b_mw", "base: ENTSO-E 14.1.B production units", "tab:purple", 1.0, ":"),
        (
            "available_capacity_14_1_b_minus_saved_outages_mw",
            "available: 14.1.B capacity minus saved outages",
            "tab:purple",
            1.2,
            "--",
        ),
        ("base_capacity_outage_registered_mw", "base: outage-registered units", "tab:red", 1.0, ":"),
        (
            "available_capacity_outage_registered_minus_outages_mw",
            "available: outage-registered units minus registered outages",
            "tab:red",
            1.2,
            "--",
        ),
    ]
    for column, label, color, linewidth, linestyle in columns:
        if column in plot_data.columns and plot_data[column].notna().any():
            ax.plot(plot_data.index, plot_data[column], label=label, color=color, linewidth=linewidth, linestyle=linestyle)
    ax.set_title(technology)
    ax.set_ylabel("MW")
    ax.grid(True, alpha=0.25)
    ax.legend(loc="upper left", ncol=2, fontsize=8)


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for technology, group in df.groupby("technology"):
        row = {"technology": technology, "production_type": group["production_type"].iloc[0]}
        for column in [
            "actual_generation_mw",
            "base_capacity_installed_total_mw",
            "available_capacity_installed_times_availability_factor_mw",
            "base_capacity_saved_installed_mw",
            "outage_unavailable_capacity_saved_mw",
            "available_capacity_saved_installed_minus_outages_mw",
            "base_capacity_entsoe_14_1_b_mw",
            "available_capacity_14_1_b_minus_saved_outages_mw",
            "base_capacity_outage_registered_mw",
            "registered_outage_unavailable_capacity_mw",
            "available_capacity_outage_registered_minus_outages_mw",
            "generation_to_installed_ratio",
            "generation_to_saved_available_ratio",
        ]:
            if column in group:
                values = pd.to_numeric(group[column], errors="coerce")
                row[f"{column}_mean"] = values.mean()
                row[f"{column}_max"] = values.max()
        rows.append(row)
    return pd.DataFrame(rows)


def _read_table(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in {".xlsx", ".xls"}:
        frame = pd.read_excel(path)
    else:
        frame = pd.read_csv(path)
    datetime_col = "DateTime" if "DateTime" in frame.columns else frame.columns[0]
    frame[datetime_col] = pd.to_datetime(frame[datetime_col], errors="coerce")
    frame = frame.set_index(datetime_col).sort_index()
    if isinstance(frame.index, pd.DatetimeIndex) and frame.index.tz is not None:
        frame.index = frame.index.tz_convert(None)
    return frame


def _series(frame: pd.DataFrame, column: str) -> pd.Series:
    if column not in frame.columns:
        raise KeyError(f"Missing column {column!r}. Available columns: {list(frame.columns)}")
    return pd.to_numeric(frame[column], errors="coerce")


def _read_saved_production_type_series(path: Path, production_type: str, index: pd.DatetimeIndex) -> pd.Series:
    frame = _read_table(path)
    return _series(frame, production_type).reindex(index).ffill().bfill()


def _resolve_path(path_value: str | None, config: dict) -> Path:
    if not path_value:
        return Path()
    path = Path(path_value)
    if path.is_absolute():
        return path
    project_path = Path(config["paths"]["project_root"]) / path
    if project_path.exists():
        return project_path
    return Path(config["paths"]["parfum_repo"]) / path


if __name__ == "__main__":
    main()
