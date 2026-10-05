from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from build_registered_availability_from_events import build_registered_availability_from_events


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_DIR = BASE_DIR / "inputs"
GERMANY_AREA_EIC = "10Y1001A1001A82H"
BUSINESS_TYPES = {"A53": "Planned", "A54": "Forced"}

TECHNOLOGIES = {
    "gas": {"production_type": "Fossil Gas", "psr_type": "B04"},
    "hard_coal": {"production_type": "Fossil Hard coal", "psr_type": "B05"},
    "lignite": {"production_type": "Fossil Brown coal/Lignite", "psr_type": "B02"},
    "fossil_oil": {"production_type": "Fossil Oil", "psr_type": "B06"},
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch ENTSO-E outage events and rebuild registered availability inputs."
    )
    parser.add_argument("--start-date", default="2023-01-01 00:00:00")
    parser.add_argument("--end-date", default="2025-12-31 23:00:00")
    parser.add_argument("--technologies", nargs="+", default=list(TECHNOLOGIES))
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--window-months", type=int, default=12)
    args = parser.parse_args()

    from entsoe.config.config import set_config

    set_config(timeout=args.timeout)
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    target_index = pd.date_range(args.start_date, args.end_date, freq="h")

    from entsoe.mappings import PSRTYPE_MAPPINGS

    raw = fetch_raw_outage_events(
        start_date=args.start_date,
        end_date=args.end_date,
        technology="all_technologies",
        window_months=args.window_months,
    )
    raw.to_csv(INPUT_DIR / "entsoe_outages_raw.csv", index=False)

    summaries = []
    for tech_pos, technology in enumerate(args.technologies, start=1):
        if technology not in TECHNOLOGIES:
            raise KeyError(f"Unknown technology: {technology}")

        meta = TECHNOLOGIES[technology]
        print(
            f"[{pd.Timestamp.now():%Y-%m-%d %H:%M:%S}] "
            f"Starting {technology} ({tech_pos}/{len(args.technologies)})",
            flush=True,
        )
        normalized = normalize_entsoe_outage_rows(raw, meta["production_type"], PSRTYPE_MAPPINGS)
        print(
            f"[{pd.Timestamp.now():%Y-%m-%d %H:%M:%S}] "
            f"Building registered availability for {technology}: raw_rows={len(raw)}, normalized_rows={len(normalized)}",
            flush=True,
        )
        registered = build_registered_availability_from_events(
            normalized,
            target_index=target_index,
            production_type=meta["production_type"],
        )

        raw_path = INPUT_DIR / f"entsoe_{technology}_outages_raw.csv"
        normalized_path = INPUT_DIR / f"entsoe_{technology}_outages_normalized.csv"
        registered_path = INPUT_DIR / f"{technology}_registered_availability.csv"
        raw.to_csv(raw_path, index=False)
        normalized.to_csv(normalized_path, index=False)
        registered.to_csv(registered_path, index_label="DateTime")
        print(
            f"[{pd.Timestamp.now():%Y-%m-%d %H:%M:%S}] "
            f"Finished {technology}: registered_rows={len(registered)}, output={registered_path}",
            flush=True,
        )

        summaries.append(
            {
                "technology": technology,
                "raw_rows": len(raw),
                "normalized_rows": len(normalized),
                "unique_units": int(normalized["UnitID"].nunique()) if "UnitID" in normalized else 0,
                "registered_capacity_mw": float(registered["gas_outage_registered_capacity"].max()),
            }
        )

    print(pd.DataFrame(summaries).to_string(index=False))


def fetch_outage_events(
    *,
    start_date: str,
    end_date: str,
    production_type: str,
    technology: str,
    window_months: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    from entsoe.mappings import PSRTYPE_MAPPINGS

    raw = fetch_raw_outage_events(
        start_date=start_date,
        end_date=end_date,
        technology=technology,
        window_months=window_months,
    )
    normalized = normalize_entsoe_outage_rows(raw, production_type, PSRTYPE_MAPPINGS)
    return raw, normalized


def fetch_raw_outage_events(
    *,
    start_date: str,
    end_date: str,
    technology: str,
    window_months: int,
) -> pd.DataFrame:
    from entsoe.Outages import UnavailabilityOfGenerationUnits, UnavailabilityOfProductionUnits
    from entsoe.utils import add_timestamps, extract_records

    endpoint_classes = [
        ("UnavailabilityOfGenerationUnits_15.1.A_B", UnavailabilityOfGenerationUnits),
        ("UnavailabilityOfProductionUnits_15.1.C_D", UnavailabilityOfProductionUnits),
    ]
    start = pd.Timestamp(start_date, tz="UTC")
    end_exclusive = pd.Timestamp(end_date, tz="UTC") + pd.Timedelta(hours=1)
    windows = list(iter_windows(start, end_exclusive, window_months))
    total_queries = len(windows) * len(endpoint_classes) * len(BUSINESS_TYPES)
    query_counter = 0
    frames = []

    for window_pos, (window_start, window_end) in enumerate(windows, start=1):
        print(
            f"[{pd.Timestamp.now():%Y-%m-%d %H:%M:%S}] "
            f"{technology}: window {window_pos}/{len(windows)} "
            f"{window_start:%Y-%m-%d} to {window_end:%Y-%m-%d}",
            flush=True,
        )
        for endpoint_name, endpoint_cls in endpoint_classes:
            for business_type in BUSINESS_TYPES:
                query_counter += 1
                print(
                    f"[{pd.Timestamp.now():%Y-%m-%d %H:%M:%S}] "
                    f"{technology}: query {query_counter}/{total_queries} "
                    f"{endpoint_name} {BUSINESS_TYPES[business_type]}",
                    flush=True,
                )
                result = endpoint_cls(
                    bidding_zone_domain=GERMANY_AREA_EIC,
                    period_start=int(window_start.strftime("%Y%m%d%H%M")),
                    period_end=int(window_end.strftime("%Y%m%d%H%M")),
                    business_type=business_type,
                    doc_status="A05",
                ).query_api()
                rows = add_timestamps(extract_records(result))
                print(
                    f"[{pd.Timestamp.now():%Y-%m-%d %H:%M:%S}] "
                    f"{technology}: query {query_counter}/{total_queries} returned {len(rows)} rows",
                    flush=True,
                )
                if rows:
                    frame = pd.DataFrame(rows)
                    frame["_endpoint"] = endpoint_name
                    frame["_business_type"] = business_type
                    frames.append(frame)

    return pd.concat(frames, ignore_index=True).drop_duplicates() if frames else pd.DataFrame()


def normalize_entsoe_outage_rows(
    raw_events: pd.DataFrame,
    production_type: str,
    psrtype_mappings: dict,
) -> pd.DataFrame:
    required_output = [
        "ProductionType",
        "UnitID",
        "UnitName",
        "DateTime",
        "DateTimeEnd",
        "Available",
        "Installed",
        "ForcedPlanned",
    ]
    if raw_events.empty:
        return pd.DataFrame(columns=required_output)

    events = raw_events.copy()
    psr_col = "time_series.production_registered_resource_p_srtype_psr_type"
    events["ProductionType"] = events[psr_col].map(psrtype_mappings)
    events = events.loc[events["ProductionType"].eq(production_type)].copy()
    if events.empty:
        return pd.DataFrame(columns=required_output)

    events["DateTime"] = pd.to_datetime(events["timestamp"], utc=True, errors="coerce").dt.tz_localize(None)
    events["_AvailablePeriodEnd"] = pd.to_datetime(
        events["time_series.available_period.time_interval.end"],
        utc=True,
        errors="coerce",
    ).dt.tz_localize(None)
    events["Available"] = pd.to_numeric(events["time_series.available_period.point.quantity"], errors="coerce")
    events["Installed"] = pd.to_numeric(
        events["time_series.production_registered_resource_p_srtype_power_system_resources_nominal_p.value"],
        errors="coerce",
    )
    events["UnitID"] = events[
        "time_series.production_registered_resource_p_srtype_power_system_resources_m_rid.value"
    ].fillna(events["time_series.production_registered_resource_m_rid.value"])
    events["UnitName"] = events[
        "time_series.production_registered_resource_p_srtype_power_system_resources_name"
    ].fillna(events["time_series.production_registered_resource_name"])
    events["ForcedPlanned"] = events["_business_type"].map(BUSINESS_TYPES).fillna("Unknown")
    events["_EventID"] = (
        events["_endpoint"].fillna("")
        + "|"
        + events["UnitID"].fillna("")
        + "|"
        + events["time_series.available_period.time_interval.start"].fillna("")
        + "|"
        + events["time_series.available_period.time_interval.end"].fillna("")
        + "|"
        + events["_business_type"].fillna("")
        + "|"
        + events["created_date_time"].fillna("")
    )
    events = events.sort_values(["_EventID", "DateTime", "time_series.available_period.point.position"])
    events["DateTimeEnd"] = events.groupby("_EventID")["DateTime"].shift(-1)
    events["DateTimeEnd"] = events["DateTimeEnd"].fillna(events["_AvailablePeriodEnd"])

    normalized = events[required_output].dropna(
        subset=["DateTime", "DateTimeEnd", "UnitID", "Installed", "Available"]
    ).copy()
    normalized = normalized.loc[normalized["DateTimeEnd"] > normalized["DateTime"]]
    normalized["Available"] = normalized[["Available", "Installed"]].min(axis=1).clip(lower=0)
    return normalized.drop_duplicates().sort_values(["UnitID", "DateTime"])


def iter_windows(start: pd.Timestamp, end_exclusive: pd.Timestamp, window_months: int):
    if window_months < 1:
        raise ValueError("--window-months must be >= 1")
    cursor = start
    while cursor < end_exclusive:
        next_cursor = (cursor + pd.DateOffset(months=window_months)).normalize()
        if next_cursor <= cursor:
            next_cursor = cursor + pd.Timedelta(days=31)
        yield cursor, min(next_cursor, end_exclusive)
        cursor = next_cursor


if __name__ == "__main__":
    main()
