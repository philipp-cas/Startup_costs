from __future__ import annotations

import argparse
import os
import zipfile
from io import BytesIO
from pathlib import Path
import xml.etree.ElementTree as ET

import httpx
import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_DIR = BASE_DIR / "inputs"

ENTSOE_ENDPOINT = "https://web-api.tp.entsoe.eu/api"
GERMANY_AREA_EIC = "10Y1001A1001A82H"

TECHNOLOGIES = {
    "gas": {"psr_type": "B04", "prefix": "gas"},
    "hard_coal": {"psr_type": "B05", "prefix": "hard_coal"},
    "lignite": {"psr_type": "B02", "prefix": "lignite"},
    "fossil_oil": {"psr_type": "B06", "prefix": "fossil_oil"},
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch ENTSO-E 14.1.B production-unit capacity into this folder's input snapshot."
    )
    parser.add_argument("--start-date", default="2023-01-01 00:00:00")
    parser.add_argument("--end-date", default="2025-12-31 23:00:00")
    parser.add_argument("--technologies", nargs="+", default=list(TECHNOLOGIES))
    parser.add_argument("--timeout", type=int, default=90)
    args = parser.parse_args()

    token = os.environ.get("ENTSOE_API")
    if not token:
        raise RuntimeError("Set ENTSOE_API to fetch ENTSO-E 14.1.B data.")

    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    label = date_label(pd.Timestamp(args.start_date), pd.Timestamp(args.end_date))
    target_index = pd.date_range(args.start_date, args.end_date, freq="h")

    summaries = []
    for technology in args.technologies:
        if technology not in TECHNOLOGIES:
            raise KeyError(f"Unknown technology: {technology}")

        meta = TECHNOLOGIES[technology]
        units = fetch_14_1_b_units(
            token=token,
            psr_type=meta["psr_type"],
            start=pd.Timestamp(args.start_date),
            end=pd.Timestamp(args.end_date),
            timeout=args.timeout,
        )
        timeseries = build_production_unit_capacity_timeseries(units, target_index)

        units_path = INPUT_DIR / f"entsoe_{technology}_production_unit_capacity_units_live_{label}.csv"
        timeseries_path = INPUT_DIR / f"{technology}_production_unit_capacity.csv"
        units.to_csv(units_path, index=False)
        timeseries.to_csv(timeseries_path, index_label="DateTime")

        summaries.append(
            {
                "technology": technology,
                "psr_type": meta["psr_type"],
                "unit_rows": len(units),
                "capacity_min_mw": float(timeseries["gas_production_unit_capacity"].min()),
                "capacity_max_mw": float(timeseries["gas_production_unit_capacity"].max()),
                "units_output": str(units_path),
                "timeseries_output": str(timeseries_path),
            }
        )

    print(pd.DataFrame(summaries).to_string(index=False))


def date_label(start: pd.Timestamp, end: pd.Timestamp) -> str:
    return f"{start.year}_{end.year}"


def fetch_14_1_b_units(
    *,
    token: str,
    psr_type: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
    timeout: int,
) -> pd.DataFrame:
    frames = []
    for year in range(start.year, end.year + 1):
        params = {
            "documentType": "A71",
            "processType": "A33",
            "periodStart": pd.Timestamp(year=year, month=1, day=1).strftime("%Y%m%d%H%M"),
            "periodEnd": pd.Timestamp(year=year + 1, month=1, day=1).strftime("%Y%m%d%H%M"),
            "in_Domain": GERMANY_AREA_EIC,
            "psrType": psr_type,
            "securityToken": token,
        }
        response = httpx.get(ENTSOE_ENDPOINT, params=params, timeout=timeout)
        response.raise_for_status()
        for xml_text in response_xml_documents(response.content):
            parsed = parse_14_1_b_xml(xml_text)
            if not parsed.empty:
                frames.append(parsed)

    if not frames:
        return pd.DataFrame()
    return (
        pd.concat(frames, ignore_index=True)
        .drop_duplicates()
        .sort_values(["period_start", "production_unit_id"])
        .reset_index(drop=True)
    )


def response_xml_documents(content: bytes) -> list[str]:
    if content.startswith(b"PK"):
        documents = []
        with zipfile.ZipFile(BytesIO(content)) as archive:
            for name in archive.namelist():
                if name.lower().endswith(".xml"):
                    documents.append(archive.read(name).decode("utf-8", errors="replace"))
        return documents
    return [content.decode("utf-8", errors="replace")]


def parse_14_1_b_xml(xml_text: str) -> pd.DataFrame:
    root = ET.fromstring(xml_text)
    rows = []
    for timeseries in children_by_local_name(root, "TimeSeries"):
        mkt_psr = first_child_by_local_name(timeseries, "MktPSRType")
        resources = children_by_local_name(mkt_psr, "PowerSystemResources") if mkt_psr is not None else []
        generation_unit_ids = [child_text(resource, "mRID") for resource in resources]
        generation_unit_names = [child_text(resource, "name") for resource in resources]
        generation_unit_capacities = [to_float(child_text(resource, "nominalP")) for resource in resources]

        common = {
            "source": "ENTSO-E 14.1.B Installed Capacity Per Production Unit",
            "production_unit_id": child_text(timeseries, "registeredResource.mRID"),
            "production_unit_name": child_text(timeseries, "registeredResource.name"),
            "in_domain": child_text(timeseries, "inBiddingZone_Domain.mRID"),
            "psr_type": child_text(mkt_psr, "psrType") if mkt_psr is not None else None,
            "nominal_ip_mw": to_float(child_text(mkt_psr, "nominalIP_PowerSystemResources.nominalP")) if mkt_psr is not None else pd.NA,
            "high_voltage_limit_kv": to_float(child_text(mkt_psr, "production_PowerSystemResources.highVoltageLimit")) if mkt_psr is not None else pd.NA,
            "generation_unit_count": len(resources),
            "generation_unit_ids": ";".join(value for value in generation_unit_ids if value),
            "generation_unit_names": ";".join(value for value in generation_unit_names if value),
            "generation_unit_capacities_mw": ";".join(
                "" if pd.isna(value) else str(value) for value in generation_unit_capacities
            ),
        }
        for period in children_by_local_name(timeseries, "Period"):
            period_start = parse_xml_datetime(child_text(period, "timeInterval.start") or child_text(period, "start"))
            period_end = parse_xml_datetime(child_text(period, "timeInterval.end") or child_text(period, "end"))
            resolution = child_text(period, "resolution")
            for point in children_by_local_name(period, "Point"):
                rows.append(
                    {
                        **common,
                        "period_start": period_start,
                        "period_end": period_end,
                        "resolution": resolution,
                        "position": to_float(child_text(point, "position")),
                        "capacity_mw": to_float(child_text(point, "quantity")),
                    }
                )

    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    return frame.dropna(subset=["production_unit_id", "period_start", "period_end", "capacity_mw"])


def build_production_unit_capacity_timeseries(
    units: pd.DataFrame,
    target_index: pd.DatetimeIndex,
) -> pd.DataFrame:
    result = pd.DataFrame(index=target_index)
    result["gas_production_unit_capacity"] = 0.0
    result["gas_production_unit_count"] = 0
    if units.empty:
        return result

    rows = units.copy()
    rows["period_start"] = pd.to_datetime(rows["period_start"], errors="coerce")
    rows["period_end"] = pd.to_datetime(rows["period_end"], errors="coerce")
    rows["capacity_mw"] = pd.to_numeric(rows["capacity_mw"], errors="coerce")
    rows = rows.dropna(subset=["period_start", "period_end", "capacity_mw", "production_unit_id"])
    rows = rows.loc[rows["period_end"] > rows["period_start"]]

    for _, row in rows.iterrows():
        start = max(row["period_start"], target_index.min())
        end = min(row["period_end"], target_index.max() + pd.Timedelta(hours=1))
        if end <= start:
            continue
        mask = (target_index >= start) & (target_index < end)
        result.loc[mask, "gas_production_unit_capacity"] += float(row["capacity_mw"])
        result.loc[mask, "gas_production_unit_count"] += 1
    return result


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def children_by_local_name(element: ET.Element | None, name: str) -> list[ET.Element]:
    if element is None:
        return []
    return [child for child in list(element) if local_name(child.tag) == name]


def first_child_by_local_name(element: ET.Element | None, name: str) -> ET.Element | None:
    matches = children_by_local_name(element, name)
    return matches[0] if matches else None


def child_text(element: ET.Element | None, name: str) -> str | None:
    child = first_child_by_local_name(element, name)
    if child is None or child.text is None:
        return None
    return child.text.strip()


def to_float(value: str | None) -> float:
    if value is None or value == "":
        return float("nan")
    return float(value)


def parse_xml_datetime(value: str | None) -> pd.Timestamp | pd.NaT:
    if value is None:
        return pd.NaT
    return pd.to_datetime(value, utc=True, errors="coerce").tz_localize(None)


if __name__ == "__main__":
    main()
