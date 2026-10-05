from __future__ import annotations

from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_DIR = BASE_DIR / "inputs"
OUTPUT_DIR = BASE_DIR / "outputs" / "validation"

TECHNOLOGIES = {
    "gas": {
        "production_type": "Fossil Gas",
        "registered_file": INPUT_DIR / "gas_registered_availability.csv",
        "events_file": INPUT_DIR / "entsoe_gas_outages_normalized.csv",
        "production_unit_file": INPUT_DIR / "gas_production_unit_capacity.csv",
        "production_unit_units_file": INPUT_DIR / "entsoe_gas_production_unit_capacity_units_live_2023_2025.csv",
    },
    "hard_coal": {
        "production_type": "Fossil Hard coal",
        "registered_file": INPUT_DIR / "hard_coal_registered_availability.csv",
        "events_file": INPUT_DIR / "entsoe_hard_coal_outages_normalized.csv",
        "production_unit_file": INPUT_DIR / "hard_coal_production_unit_capacity.csv",
        "production_unit_units_file": INPUT_DIR / "entsoe_hard_coal_production_unit_capacity_units_live_2023_2025.csv",
    },
    "lignite": {
        "production_type": "Fossil Brown coal/Lignite",
        "registered_file": INPUT_DIR / "lignite_registered_availability.csv",
        "events_file": INPUT_DIR / "entsoe_lignite_outages_normalized.csv",
        "production_unit_file": INPUT_DIR / "lignite_production_unit_capacity.csv",
        "production_unit_units_file": INPUT_DIR / "entsoe_lignite_production_unit_capacity_units_live_2023_2025.csv",
    },
}


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    comparison = pd.read_csv(
        INPUT_DIR / "thermal_capacity_availability_comparison_2022_2026.csv",
        parse_dates=["DateTime"],
    )

    summary_rows = []
    year_rows = []
    lifecycle_rows = []
    membership_rows = []

    for technology, paths in TECHNOLOGIES.items():
        registered = pd.read_csv(paths["registered_file"], parse_dates=["DateTime"])
        events = pd.read_csv(paths["events_file"], parse_dates=["DateTime", "DateTimeEnd"])
        production_unit_ts = pd.read_csv(paths["production_unit_file"], parse_dates=["DateTime"])
        production_unit_units = pd.read_csv(
            paths["production_unit_units_file"],
            parse_dates=["period_start", "period_end"],
        )

        summary_rows.append(summarize_registered_file(technology, registered))
        year_rows.extend(summarize_years(technology, registered, production_unit_ts, comparison))
        lifecycle_rows.extend(summarize_event_unit_lifecycle(technology, events))
        membership_rows.extend(compare_event_units_to_14_1_b_2025(technology, events, production_unit_units))

    pd.DataFrame(summary_rows).to_csv(OUTPUT_DIR / "registered_capacity_file_summary.csv", index=False)
    pd.DataFrame(year_rows).to_csv(OUTPUT_DIR / "registered_vs_capacity_by_year.csv", index=False)
    pd.DataFrame(lifecycle_rows).to_csv(OUTPUT_DIR / "event_unit_lifecycle_risk.csv", index=False)
    pd.DataFrame(membership_rows).to_csv(OUTPUT_DIR / "event_units_vs_14_1_b_2025.csv", index=False)

    print(f"Wrote validation outputs to {OUTPUT_DIR}")


def summarize_registered_file(technology: str, registered: pd.DataFrame) -> dict[str, object]:
    capacity = pd.to_numeric(registered["gas_outage_registered_capacity"], errors="coerce")
    return {
        "technology": technology,
        "rows": int(len(registered)),
        "first_timestamp": registered["DateTime"].min(),
        "last_timestamp": registered["DateTime"].max(),
        "registered_capacity_unique_values": int(capacity.nunique(dropna=True)),
        "registered_capacity_min_mw": float(capacity.min()),
        "registered_capacity_max_mw": float(capacity.max()),
        "registered_capacity_is_constant": bool(capacity.nunique(dropna=True) == 1),
    }


def summarize_years(
    technology: str,
    registered: pd.DataFrame,
    production_unit_ts: pd.DataFrame,
    comparison: pd.DataFrame,
) -> list[dict[str, object]]:
    registered = registered.copy()
    production_unit_ts = production_unit_ts.copy()
    registered["year"] = registered["DateTime"].dt.year
    production_unit_ts["year"] = production_unit_ts["DateTime"].dt.year

    prod_capacity_col = "gas_production_unit_capacity"
    comp = comparison.loc[comparison["technology"].eq(technology)].copy()
    comp["year"] = comp["DateTime"].dt.year

    rows = []
    for year in [2023, 2024, 2025]:
        reg_year = registered.loc[registered["year"].eq(year)]
        prod_year = production_unit_ts.loc[production_unit_ts["year"].eq(year)]
        comp_year = comp.loc[comp["year"].eq(year)]

        reg_capacity = pd.to_numeric(reg_year["gas_outage_registered_capacity"], errors="coerce").mean()
        reg_available = pd.to_numeric(reg_year["gas_outage_registered_available_capacity"], errors="coerce").mean()
        prod_capacity = pd.to_numeric(prod_year[prod_capacity_col], errors="coerce").mean()
        installed = pd.to_numeric(comp_year["base_capacity_installed_total_mw"], errors="coerce").mean()

        rows.append(
            {
                "technology": technology,
                "year": year,
                "registered_capacity_mean_mw": reg_capacity,
                "registered_available_mean_mw": reg_available,
                "production_unit_14_1_b_capacity_mean_mw": prod_capacity,
                "installed_14_1_a_capacity_mean_mw": installed,
                "registered_div_14_1_b": reg_capacity / prod_capacity if prod_capacity else pd.NA,
                "registered_div_14_1_a": reg_capacity / installed if installed else pd.NA,
                "registered_capacity_minus_14_1_b_mw": reg_capacity - prod_capacity,
            }
        )
    return rows


def summarize_event_unit_lifecycle(technology: str, events: pd.DataFrame) -> list[dict[str, object]]:
    unit = (
        events.groupby("UnitID")
        .agg(
            first_event=("DateTime", "min"),
            last_event=("DateTimeEnd", "max"),
            max_installed_mw=("Installed", "max"),
            events=("UnitID", "size"),
        )
        .reset_index()
    )

    rows = []
    for cutoff in [pd.Timestamp("2024-01-01"), pd.Timestamp("2025-01-01"), pd.Timestamp("2026-01-01")]:
        stale = unit.loc[unit["last_event"] < cutoff]
        rows.append(
            {
                "technology": technology,
                "cutoff": cutoff,
                "units_with_last_event_before_cutoff": int(len(stale)),
                "capacity_with_last_event_before_cutoff_mw": float(stale["max_installed_mw"].sum()),
                "total_event_units": int(len(unit)),
                "total_sum_max_installed_mw": float(unit["max_installed_mw"].sum()),
                "capacity_share_with_last_event_before_cutoff": (
                    float(stale["max_installed_mw"].sum() / unit["max_installed_mw"].sum())
                    if unit["max_installed_mw"].sum()
                    else pd.NA
                ),
            }
        )
    return rows


def compare_event_units_to_14_1_b_2025(
    technology: str,
    events: pd.DataFrame,
    production_unit_units: pd.DataFrame,
) -> list[dict[str, object]]:
    event_units = set(events["UnitID"].dropna().astype(str))
    active_2025 = production_unit_units.loc[
        (production_unit_units["period_start"] < pd.Timestamp("2026-01-01"))
        & (production_unit_units["period_end"] > pd.Timestamp("2025-01-01"))
    ].copy()

    generation_unit_ids: set[str] = set()
    for value in active_2025.get("generation_unit_ids", pd.Series(dtype=str)).dropna().astype(str):
        generation_unit_ids.update(part for part in value.split(";") if part)

    direct_production_unit_ids = set(active_2025["production_unit_id"].dropna().astype(str))
    active_ids = generation_unit_ids | direct_production_unit_ids

    event_unit_capacity = events.groupby("UnitID")["Installed"].max()
    not_in_active = sorted(event_units - active_ids)
    in_active = sorted(event_units & active_ids)

    return [
        {
            "technology": technology,
            "comparison": "event_units_present_in_2025_14_1_b_ids",
            "unit_count": len(in_active),
            "capacity_mw": float(event_unit_capacity.reindex(in_active).sum()),
        },
        {
            "technology": technology,
            "comparison": "event_units_not_found_in_2025_14_1_b_ids",
            "unit_count": len(not_in_active),
            "capacity_mw": float(event_unit_capacity.reindex(not_in_active).sum()),
        },
        {
            "technology": technology,
            "comparison": "active_2025_14_1_b_generation_or_production_unit_ids",
            "unit_count": len(active_ids),
            "capacity_mw": float(active_2025["capacity_mw"].sum()),
        },
    ]


if __name__ == "__main__":
    main()
