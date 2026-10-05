from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_DIR = BASE_DIR / "inputs"

TECHNOLOGIES = {
    "gas": {
        "production_type": "Fossil Gas",
        "events_file": "entsoe_gas_outages_normalized.csv",
        "output_file": "gas_registered_availability.csv",
    },
    "hard_coal": {
        "production_type": "Fossil Hard coal",
        "events_file": "entsoe_hard_coal_outages_normalized.csv",
        "output_file": "hard_coal_registered_availability.csv",
    },
    "lignite": {
        "production_type": "Fossil Brown coal/Lignite",
        "events_file": "entsoe_lignite_outages_normalized.csv",
        "output_file": "lignite_registered_availability.csv",
    },
    "fossil_oil": {
        "production_type": "Fossil Oil",
        "events_file": "entsoe_fossil_oil_outages_normalized.csv",
        "output_file": "fossil_oil_registered_availability.csv",
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Rebuild registered outage availability time series from normalized ENTSO-E outage events."
    )
    parser.add_argument("--start-date", default="2023-01-01 00:00:00")
    parser.add_argument("--end-date", default="2025-12-31 23:00:00")
    parser.add_argument("--technologies", nargs="+", default=list(TECHNOLOGIES))
    args = parser.parse_args()

    target_index = pd.date_range(args.start_date, args.end_date, freq="h")
    summaries = []
    for technology in args.technologies:
        if technology not in TECHNOLOGIES:
            raise KeyError(f"Unknown technology: {technology}")
        meta = TECHNOLOGIES[technology]
        events = pd.read_csv(INPUT_DIR / meta["events_file"])
        registered = build_registered_availability_from_events(
            events,
            target_index=target_index,
            production_type=meta["production_type"],
        )
        output_path = INPUT_DIR / meta["output_file"]
        registered.to_csv(output_path, index_label="DateTime")
        summaries.append(
            {
                "technology": technology,
                "events": len(events),
                "registered_capacity_mw": float(registered["gas_outage_registered_capacity"].max()),
                "output": str(output_path),
            }
        )

    print(pd.DataFrame(summaries).to_string(index=False))


def build_registered_availability_from_events(
    events: pd.DataFrame,
    *,
    target_index: pd.DatetimeIndex,
    production_type: str,
) -> pd.DataFrame:
    required = ["DateTime", "DateTimeEnd", "UnitID", "Installed", "Available", "ProductionType"]
    missing = [column for column in required if column not in events.columns]
    if missing:
        raise KeyError(f"outage events missing required columns: {missing}")

    tech_events = events.loc[events["ProductionType"].eq(production_type), required].copy()
    tech_events["DateTime"] = pd.to_datetime(tech_events["DateTime"], errors="coerce")
    tech_events["DateTimeEnd"] = pd.to_datetime(tech_events["DateTimeEnd"], errors="coerce")
    tech_events["Installed"] = pd.to_numeric(tech_events["Installed"], errors="coerce")
    tech_events["Available"] = pd.to_numeric(tech_events["Available"], errors="coerce")
    tech_events = tech_events.dropna(subset=["DateTime", "DateTimeEnd", "UnitID", "Installed", "Available"])
    tech_events = tech_events.loc[tech_events["DateTimeEnd"] > tech_events["DateTime"]].copy()
    tech_events["Available"] = tech_events[["Available", "Installed"]].min(axis=1).clip(lower=0)

    installed_by_unit = tech_events.groupby("UnitID")["Installed"].max().clip(lower=0)
    registered_capacity = installed_by_unit.sum()
    unavailable = pd.Series(0.0, index=target_index)

    for unit_id, unit_events in tech_events.sort_values("DateTime").groupby("UnitID"):
        unit_unavailable = pd.Series(0.0, index=target_index)
        unit_installed = float(installed_by_unit.loc[unit_id])
        for _, event in unit_events.iterrows():
            start = max(event["DateTime"], target_index.min())
            end = min(event["DateTimeEnd"], target_index.max() + pd.Timedelta(hours=1))
            if end <= start:
                continue
            mask = (target_index >= start) & (target_index < end)
            outage_mw = min(max(float(event["Installed"] - event["Available"]), 0.0), unit_installed)
            unit_unavailable.loc[mask] = np.maximum(unit_unavailable.loc[mask], outage_mw)
        unavailable = unavailable.add(unit_unavailable, fill_value=0.0)

    result = pd.DataFrame(index=target_index)
    result["gas_outage_registered_capacity"] = float(registered_capacity)
    result["gas_outage_registered_unavailable_capacity"] = unavailable.clip(lower=0)
    result["gas_outage_registered_available_capacity"] = (
        result["gas_outage_registered_capacity"] - result["gas_outage_registered_unavailable_capacity"]
    ).clip(lower=0)
    result["gas_outage_registered_availability_factor"] = (
        result["gas_outage_registered_available_capacity"] / result["gas_outage_registered_capacity"]
    ).replace([np.inf, -np.inf], np.nan)
    return result


if __name__ == "__main__":
    main()
