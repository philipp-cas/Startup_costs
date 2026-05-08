"""Gas capacity, outage, and availability candidates for the start-up project.

This module is intentionally implemented inside `Startup_costs`. ParFUM can be
used as a read-only source of already exported data, but the start-up-cost model
needs its own explicit capacity concept:

    total installed gas capacity
    outage-based technical availability
    outage-registered gas capacity, if unit-level outage events are available
    market-eligible capacity used by the start-up module

The outage-registered capacity is methodologically important because not every
installed gas unit is necessarily part of the flexible day-ahead gas fleet.
Reserve units, industrial/autoproducer plants, heat-led CHP, and local units can
be technically installed but not price-responsive in the modelled market segment.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)

GERMANY_AREA_EIC = "10Y1001A1001A82H"
GAS_PSR_TYPE = "B04"
API_ENDPOINTS = [
    ("UnavailabilityOfGenerationUnits_15.1.A_B", "A80"),
    ("UnavailabilityOfProductionUnits_15.1.C_D", "A77"),
]
BUSINESS_TYPES = {"A53": "Planned", "A54": "Forced"}


def add_gas_availability_candidates(
    dataset: pd.DataFrame,
    config: dict[str, Any],
    target_index: pd.DatetimeIndex,
) -> pd.DataFrame:
    """Add configured gas capacity and outage-availability candidate columns.

    The function never modifies ParFUM files. It reads optional saved artifacts
    and optional outage-event files, then writes only additional columns to the
    in-memory canonical dataset.
    """
    gas_config = config.get("gas_availability", {})
    if not gas_config.get("enabled", False):
        return dataset

    result = dataset.copy()
    sources_used: list[str] = []

    saved = gas_config.get("saved_outputs", {})
    if saved.get("enabled", False):
        saved_candidates = load_saved_availability_outputs(config, target_index)
        result = result.join(saved_candidates, how="left")
        sources_used.append("saved_outputs")

    event_file = gas_config.get("outage_events_file")
    if event_file:
        events = load_outage_events_file(resolve_project_or_parfum_path(event_file, config))
        registered = build_registered_gas_availability_from_events(
            events,
            target_index=target_index,
            production_type=gas_config.get("production_type", "Fossil Gas"),
        )
        result = result.join(registered, how="left")
        sources_used.append("outage_events_file")
    else:
        registered_path_value = gas_config.get("registered_availability_file") or gas_config.get("api", {}).get(
            "output_registered_availability_file"
        )
        if registered_path_value:
            registered_path = resolve_project_or_parfum_path(registered_path_value, config)
            if registered_path.exists():
                registered = load_registered_availability_outputs(registered_path, target_index)
                result = result.join(registered, how="left")
                sources_used.append("registered_availability_file")
            elif gas_config.get("capacity_basis") in {"registered_available_capacity", "registered_capacity"}:
                LOGGER.warning("Configured registered gas availability file is missing: %s", registered_path)

    production_unit_file = gas_config.get("production_unit_capacity_file")
    if production_unit_file:
        production_unit_path = resolve_project_or_parfum_path(production_unit_file, config)
        if production_unit_path.exists():
            production_unit_capacity = load_production_unit_capacity_outputs(
                production_unit_path,
                target_index,
            )
            result = result.join(production_unit_capacity, how="left")
            sources_used.append("production_unit_capacity_file")
        else:
            LOGGER.warning("Configured production-unit capacity file is missing: %s", production_unit_path)

    if "gas_production_unit_capacity" in result.columns:
        unavailable, unavailable_source = _production_unit_unavailable_capacity(result)
        if unavailable is not None:
            result["gas_production_unit_available_capacity"] = (
                result["gas_production_unit_capacity"] - unavailable
            ).clip(lower=0)
            result["gas_production_unit_available_capacity_unavailable_source"] = unavailable_source

    result["gas_capacity_basis_mw"] = choose_capacity_basis(result, gas_config)
    result["gas_capacity_basis_source"] = gas_config.get("capacity_basis", "canonical_technical")
    LOGGER.info(
        "Added gas availability candidates from %s; capacity basis=%s.",
        sources_used or ["canonical_only"],
        gas_config.get("capacity_basis", "canonical_technical"),
    )
    return result


def load_saved_availability_outputs(config: dict[str, Any], target_index: pd.DatetimeIndex) -> pd.DataFrame:
    """Load saved thermal-availability artifacts as gas capacity candidates."""
    gas_config = config.get("gas_availability", {})
    saved = gas_config.get("saved_outputs", {})
    production_type = gas_config.get("production_type", "Fossil Gas")

    frames: list[pd.Series] = []
    ts_ins_file = saved.get("ts_ins_file")
    ts_abs_file = saved.get("ts_pt_av_abs_file")
    ts_rel_file = saved.get("ts_pt_av_rel_file")

    if ts_ins_file:
        installed = _read_production_type_series(
            resolve_project_or_parfum_path(ts_ins_file, config),
            production_type,
            target_index,
        ).rename("gas_outage_saved_installed_capacity")
        frames.append(installed)
    if ts_abs_file:
        available_abs = _read_production_type_series(
            resolve_project_or_parfum_path(ts_abs_file, config),
            production_type,
            target_index,
        ).rename("gas_outage_saved_available_capacity")
        frames.append(available_abs)
    if ts_rel_file:
        available_rel = _read_production_type_series(
            resolve_project_or_parfum_path(ts_rel_file, config),
            production_type,
            target_index,
        ).rename("gas_outage_saved_availability_factor")
        frames.append(available_rel)

    if not frames:
        LOGGER.warning("gas_availability.saved_outputs is enabled, but no saved files are configured.")
        return pd.DataFrame(index=target_index)

    result = pd.concat(frames, axis=1)
    if {"gas_outage_saved_installed_capacity", "gas_outage_saved_available_capacity"}.issubset(result.columns):
        result["gas_outage_saved_unavailable_capacity"] = (
            result["gas_outage_saved_installed_capacity"] - result["gas_outage_saved_available_capacity"]
        ).clip(lower=0)
    return result


def build_registered_gas_availability_from_events(
    events: pd.DataFrame,
    target_index: pd.DatetimeIndex,
    production_type: str = "Fossil Gas",
) -> pd.DataFrame:
    """Build outage-registered gas capacity and availability from unit events.

    Required event columns are `DateTime`, `DateTimeEnd`, `UnitID`, `Installed`,
    `Available`, and `ProductionType`. For each gas unit observed in the outage
    events, the registered installed capacity is its maximum reported installed
    MW. Hourly registered availability is:

        registered_available = registered_installed_capacity - outage_unavailable

    This is different from using total system installed capacity as the
    denominator. It describes the subset of gas capacity for which outage
    availability information is actually observed.
    """
    required = ["DateTime", "DateTimeEnd", "UnitID", "Installed", "Available", "ProductionType"]
    missing = [column for column in required if column not in events.columns]
    if missing:
        raise KeyError(f"outage events missing required columns: {missing}")

    gas_events = events.loc[events["ProductionType"].eq(production_type), required].copy()
    if gas_events.empty:
        LOGGER.warning("No outage events found for production type %s.", production_type)
        return pd.DataFrame(index=target_index)

    gas_events["DateTime"] = pd.to_datetime(gas_events["DateTime"], errors="coerce")
    gas_events["DateTimeEnd"] = pd.to_datetime(gas_events["DateTimeEnd"], errors="coerce")
    gas_events["Installed"] = pd.to_numeric(gas_events["Installed"], errors="coerce")
    gas_events["Available"] = pd.to_numeric(gas_events["Available"], errors="coerce")
    gas_events = gas_events.dropna(subset=["DateTime", "DateTimeEnd", "UnitID", "Installed", "Available"])
    gas_events = gas_events.loc[gas_events["DateTimeEnd"] > gas_events["DateTime"]].copy()
    gas_events["Available"] = gas_events[["Available", "Installed"]].min(axis=1).clip(lower=0)

    installed_by_unit = gas_events.groupby("UnitID")["Installed"].max().clip(lower=0)
    registered_capacity = installed_by_unit.sum()
    unavailable = pd.Series(0.0, index=target_index)
    for unit_id, unit_events in gas_events.sort_values("DateTime").groupby("UnitID"):
        # ENTSO-E can return overlapping document revisions or overlapping
        # generation-/production-unit messages. For one physical unit and hour,
        # unavailable MW must not be summed across overlapping documents. We use
        # the maximum reported outage for that unit-hour as a conservative
        # technical unavailability signal.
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


def load_registered_availability_outputs(path: Path, target_index: pd.DatetimeIndex) -> pd.DataFrame:
    """Load a saved registered gas availability time series.

    This lets the canonical dataset use the registered outage available capacity
    that was fetched and normalized inside `Startup_costs` without rerunning the
    ENTSO-E API request every time the dataset is rebuilt.
    """
    frame = pd.read_csv(path, parse_dates=["DateTime"])
    frame = frame.set_index("DateTime").sort_index()
    columns = [
        "gas_outage_registered_capacity",
        "gas_outage_registered_unavailable_capacity",
        "gas_outage_registered_available_capacity",
        "gas_outage_registered_availability_factor",
    ]
    existing = [column for column in columns if column in frame.columns]
    if not existing:
        raise KeyError(f"{path} does not contain registered gas availability columns.")
    if frame.index.min() > target_index.min() or frame.index.max() < target_index.max():
        LOGGER.warning(
            "Registered availability file %s covers %s to %s, not full target %s to %s. "
            "Registered outage availability will only be used where fully covered.",
            path,
            frame.index.min(),
            frame.index.max(),
            target_index.min(),
            target_index.max(),
        )
    return frame[existing].reindex(target_index)


def choose_capacity_basis(df: pd.DataFrame, gas_config: dict[str, Any]) -> pd.Series:
    """Select the configured gas-capacity basis from available candidates."""
    basis = gas_config.get("capacity_basis", "canonical_technical")
    mapping = {
        "canonical_technical": "gas_technical_avail",
        "saved_available_capacity": "gas_outage_saved_available_capacity",
        "registered_available_capacity": "gas_outage_registered_available_capacity",
        "registered_capacity": "gas_outage_registered_capacity",
        "production_unit_capacity": "gas_production_unit_capacity",
        "production_unit_available_capacity": "gas_production_unit_available_capacity",
    }
    if basis not in mapping:
        raise ValueError(f"Unsupported gas_availability.capacity_basis: {basis}")
    column = mapping[basis]
    if column not in df.columns:
        fallback = "gas_technical_avail"
        LOGGER.warning("Configured capacity basis %s is missing; falling back to %s.", column, fallback)
        column = fallback
    return pd.to_numeric(df[column], errors="coerce").clip(lower=0).rename("gas_capacity_basis_mw")


def _production_unit_unavailable_capacity(df: pd.DataFrame) -> tuple[pd.Series | None, str | None]:
    """Return the best outage-unavailable series to net from 14.1.B capacity.

    Prefer normalized ENTSO-E unit outage events when they are available for the
    full active technology. Fall back to the saved thermal-availability pipeline
    unavailability, which is already available for gas, hard coal, and lignite.
    """
    candidates = [
        ("gas_outage_registered_unavailable_capacity", "registered_outage_events"),
        ("gas_outage_saved_unavailable_capacity", "saved_thermal_availability"),
    ]
    for column, source in candidates:
        if column not in df.columns:
            continue
        series = pd.to_numeric(df[column], errors="coerce")
        if source == "registered_outage_events" and not series.notna().all():
            LOGGER.warning(
                "Registered outage unavailability is incomplete; using saved thermal-availability "
                "unavailability for production-unit available capacity if available."
            )
            continue
        if series.notna().any():
            return series.ffill().bfill().fillna(0.0).clip(lower=0), source
    return None, None


def summarize_gas_availability_candidates(df: pd.DataFrame) -> pd.DataFrame:
    """Summarize gas capacity and availability candidate columns."""
    columns = [
        "gas_installed_capacity",
        "gas_technical_avail",
        "gas_outage_saved_installed_capacity",
        "gas_outage_saved_available_capacity",
        "gas_outage_registered_capacity",
        "gas_outage_registered_available_capacity",
        "gas_production_unit_capacity",
        "gas_production_unit_available_capacity",
        "gas_capacity_basis_mw",
        "gas_avail",
        "gas_act",
    ]
    existing = [column for column in columns if column in df.columns]
    if not existing:
        return pd.DataFrame()
    summary = df[existing].describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95]).T
    if {"gas_act", "gas_capacity_basis_mw"}.issubset(df.columns):
        summary.loc["max_generation_to_capacity_basis", "mean"] = (
            df["gas_act"] / df["gas_capacity_basis_mw"].replace(0, np.nan)
        ).max()
    return summary


def load_outage_events_file(path: Path) -> pd.DataFrame:
    """Load an outage-event CSV or Excel file."""
    if not path.exists():
        raise FileNotFoundError(f"Outage events file does not exist: {path}")
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path)
    if path.suffix.lower() in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    raise ValueError(f"Unsupported outage events file type: {path}")


def fetch_entsoe_gas_outage_events(
    start_date: str,
    end_date: str,
    production_type: str = "Fossil Gas",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fetch and normalize German gas outage events from ENTSO-E.

    This is a Startup_costs-native implementation of the relevant data access
    pattern. It is intentionally narrow: Germany/DE_LU, active planned/forced
    generation and production-unit unavailability documents, and one production
    type by default. It returns both the raw flattened API rows and the
    normalized outage-event table used by this project.
    """
    try:
        from entsoe.Outages import UnavailabilityOfGenerationUnits, UnavailabilityOfProductionUnits
        from entsoe.mappings import PSRTYPE_MAPPINGS
        from entsoe.utils import add_timestamps, extract_records
    except ImportError as exc:
        raise ImportError("ENTSO-E outage fetching requires the entsoe package installed in the environment.") from exc

    endpoint_classes = {
        "A80": UnavailabilityOfGenerationUnits,
        "A77": UnavailabilityOfProductionUnits,
    }
    start = pd.Timestamp(start_date, tz="UTC")
    end_exclusive = pd.Timestamp(end_date, tz="UTC") + pd.Timedelta(hours=1)
    frames: list[pd.DataFrame] = []

    for window_start, window_end in _iter_monthly_windows(start, end_exclusive):
        LOGGER.info("Fetching ENTSO-E DE_LU outages %s -> %s.", window_start, window_end)
        for endpoint_name, document_type in API_ENDPOINTS:
            endpoint_cls = endpoint_classes[document_type]
            for business_type in BUSINESS_TYPES:
                result = endpoint_cls(
                    bidding_zone_domain=GERMANY_AREA_EIC,
                    period_start=int(window_start.strftime("%Y%m%d%H%M")),
                    period_end=int(window_end.strftime("%Y%m%d%H%M")),
                    business_type=business_type,
                    doc_status="A05",
                ).query_api()
                rows = add_timestamps(extract_records(result))
                if rows:
                    frame = pd.DataFrame(rows)
                    frame["_endpoint"] = endpoint_name
                    frame["_business_type"] = business_type
                    frames.append(frame)

    raw = pd.concat(frames, ignore_index=True).drop_duplicates() if frames else pd.DataFrame()
    normalized = normalize_entsoe_outage_rows(raw, production_type, PSRTYPE_MAPPINGS)
    return raw, normalized


def fetch_entsoe_gas_production_unit_capacity(
    start_date: str,
    end_date: str,
    psr_type: str = GAS_PSR_TYPE,
    in_domain: str = GERMANY_AREA_EIC,
) -> pd.DataFrame:
    """Fetch German gas capacity from ENTSO-E 14.1.B as raw XML and parse it.

    ENTSO-E item 14.1.B is "Installed Capacity Per Production Unit". It is a
    better capacity basis for this project than actual generation data, because
    16.1.A contains hourly generation by unit but does not reliably include the
    installed-capacity fields. The current `entsoe-apy` parser can fail on the
    14.1.B XML schema, so this function deliberately fetches and parses the XML
    directly while keeping the implementation local to `Startup_costs`.
    """
    try:
        import httpx
        from entsoe.config.config import get_config
    except ImportError as exc:
        raise ImportError("Fetching ENTSO-E production-unit capacity requires httpx and entsoe.") from exc

    start = pd.Timestamp(start_date, tz="UTC")
    end = pd.Timestamp(end_date, tz="UTC")
    api_config = get_config()
    frames: list[pd.DataFrame] = []
    for year in range(start.year, end.year + 1):
        period_start = int(pd.Timestamp(year=year, month=1, day=1, tz="UTC").strftime("%Y%m%d%H%M"))
        period_end = int(pd.Timestamp(year=year + 1, month=1, day=1, tz="UTC").strftime("%Y%m%d%H%M"))
        params = {
            "documentType": "A71",
            "processType": "A33",
            "periodStart": period_start,
            "periodEnd": period_end,
            "in_Domain": in_domain,
            "psrType": psr_type,
        }
        response = httpx.get(
            api_config.endpoint_url,
            params={**params, "securityToken": api_config.security_token},
            timeout=api_config.timeout,
        )
        if response.status_code == 400:
            LOGGER.warning("ENTSO-E 14.1.B returned HTTP 400 for year %s; skipping this year.", year)
            continue
        response.raise_for_status()
        parsed = parse_entsoe_production_unit_capacity_xml(response.text)
        if not parsed.empty:
            frames.append(parsed)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True).drop_duplicates().sort_values(
        ["period_start", "production_unit_id"]
    ).reset_index(drop=True)


def parse_entsoe_production_unit_capacity_xml(xml_text: str) -> pd.DataFrame:
    """Parse ENTSO-E 14.1.B XML into production-unit capacity rows."""
    if not xml_text.strip():
        return pd.DataFrame()

    root = ET.fromstring(xml_text)
    rows: list[dict[str, Any]] = []
    for timeseries in _xml_children_by_local_name(root, "TimeSeries"):
        mkt_psr = _xml_first_child_by_local_name(timeseries, "MktPSRType")
        power_resources = _xml_children_by_local_name(mkt_psr, "PowerSystemResources") if mkt_psr is not None else []
        generation_unit_ids = []
        generation_unit_names = []
        generation_unit_capacities = []
        for resource in power_resources:
            generation_unit_ids.append(_xml_child_text(resource, "mRID"))
            generation_unit_names.append(_xml_child_text(resource, "name"))
            generation_unit_capacities.append(_to_float(_xml_child_text(resource, "nominalP")))

        common = {
            "source": "ENTSO-E 14.1.B Installed Capacity Per Production Unit",
            "production_unit_id": _xml_child_text(timeseries, "registeredResource.mRID"),
            "production_unit_name": _xml_child_text(timeseries, "registeredResource.name"),
            "in_domain": _xml_child_text(timeseries, "inBiddingZone_Domain.mRID"),
            "psr_type": _xml_child_text(mkt_psr, "psrType") if mkt_psr is not None else None,
            "nominal_ip_mw": _to_float(_xml_child_text(mkt_psr, "nominalIP_PowerSystemResources.nominalP")) if mkt_psr is not None else np.nan,
            "high_voltage_limit_kv": _to_float(_xml_child_text(mkt_psr, "production_PowerSystemResources.highVoltageLimit")) if mkt_psr is not None else np.nan,
            "generation_unit_count": len(power_resources),
            "generation_unit_ids": ";".join(value for value in generation_unit_ids if value),
            "generation_unit_names": ";".join(value for value in generation_unit_names if value),
            "generation_unit_capacities_mw": ";".join("" if pd.isna(value) else str(value) for value in generation_unit_capacities),
        }
        for period in _xml_children_by_local_name(timeseries, "Period"):
            period_start = _parse_xml_datetime(_xml_child_text(period, "timeInterval.start") or _xml_child_text(period, "start"))
            period_end = _parse_xml_datetime(_xml_child_text(period, "timeInterval.end") or _xml_child_text(period, "end"))
            resolution = _xml_child_text(period, "resolution")
            for point in _xml_children_by_local_name(period, "Point"):
                capacity_mw = _to_float(_xml_child_text(point, "quantity"))
                rows.append(
                    {
                        **common,
                        "period_start": period_start,
                        "period_end": period_end,
                        "resolution": resolution,
                        "position": _to_float(_xml_child_text(point, "position")),
                        "capacity_mw": capacity_mw,
                    }
                )

    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    frame = frame.dropna(subset=["production_unit_id", "period_start", "period_end", "capacity_mw"])
    frame = frame.drop_duplicates(
        subset=["production_unit_id", "period_start", "period_end", "capacity_mw"],
    )
    return frame.sort_values(["period_start", "production_unit_id"]).reset_index(drop=True)


def build_production_unit_capacity_timeseries(
    units: pd.DataFrame,
    target_index: pd.DatetimeIndex,
) -> pd.DataFrame:
    """Convert 14.1.B production-unit capacity rows to an hourly capacity series."""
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


def load_production_unit_capacity_outputs(path: Path, target_index: pd.DatetimeIndex) -> pd.DataFrame:
    """Load saved 14.1.B capacity output as an hourly production-unit capacity series."""
    frame = pd.read_csv(path)
    if "DateTime" in frame.columns and "gas_production_unit_capacity" in frame.columns:
        frame["DateTime"] = pd.to_datetime(frame["DateTime"], errors="coerce")
        frame = frame.set_index("DateTime").sort_index()
        columns = ["gas_production_unit_capacity"]
        if "gas_production_unit_count" in frame.columns:
            columns.append("gas_production_unit_count")
        return frame[columns].reindex(target_index).ffill().bfill()
    return build_production_unit_capacity_timeseries(frame, target_index)


def normalize_entsoe_outage_rows(
    raw_events: pd.DataFrame,
    production_type: str,
    psrtype_mappings: dict,
) -> pd.DataFrame:
    """Normalize flattened ENTSO-E outage API rows to project event columns."""
    required_output = ["ProductionType", "UnitID", "UnitName", "DateTime", "DateTimeEnd", "Available", "Installed", "ForcedPlanned"]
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

    normalized = events[required_output].dropna(subset=["DateTime", "DateTimeEnd", "UnitID", "Installed", "Available"]).copy()
    normalized = normalized.loc[normalized["DateTimeEnd"] > normalized["DateTime"]]
    normalized["Available"] = normalized[["Available", "Installed"]].min(axis=1).clip(lower=0)
    return normalized.drop_duplicates().sort_values(["UnitID", "DateTime"])


def resolve_project_or_parfum_path(path_value: str | Path, config: dict[str, Any]) -> Path:
    """Resolve paths relative to project root first, then ParFUM repo."""
    path = Path(path_value)
    if path.is_absolute():
        return path
    project_path = Path(config["paths"]["project_root"]) / path
    if project_path.exists():
        return project_path
    return Path(config["paths"]["parfum_repo"]) / path


def _read_production_type_series(path: Path, production_type: str, target_index: pd.DatetimeIndex) -> pd.Series:
    frame = pd.read_csv(path)
    datetime_col = "DateTime" if "DateTime" in frame.columns else frame.columns[0]
    frame[datetime_col] = pd.to_datetime(frame[datetime_col], errors="coerce")
    frame = frame.set_index(datetime_col).sort_index()
    if production_type not in frame.columns:
        raise KeyError(f"{path} does not contain production type column {production_type!r}.")
    series = pd.to_numeric(frame[production_type], errors="coerce")
    return series.reindex(target_index).ffill().bfill()


def _iter_monthly_windows(start: pd.Timestamp, end_exclusive: pd.Timestamp):
    cursor = start
    while cursor < end_exclusive:
        next_cursor = (cursor + pd.offsets.MonthBegin(1)).normalize()
        if next_cursor <= cursor:
            next_cursor = cursor + pd.Timedelta(days=31)
        yield cursor, min(next_cursor, end_exclusive)
        cursor = next_cursor


def _xml_local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml_children_by_local_name(element: ET.Element | None, local_name: str) -> list[ET.Element]:
    if element is None:
        return []
    return [child for child in list(element) if _xml_local_name(child.tag) == local_name]


def _xml_first_child_by_local_name(element: ET.Element | None, local_name: str) -> ET.Element | None:
    children = _xml_children_by_local_name(element, local_name)
    return children[0] if children else None


def _xml_child_text(element: ET.Element | None, local_name: str) -> str | None:
    child = _xml_first_child_by_local_name(element, local_name)
    if child is None or child.text is None:
        return None
    return child.text.strip()


def _to_float(value: str | None) -> float:
    if value is None or value == "":
        return np.nan
    try:
        return float(value)
    except ValueError:
        return np.nan


def _parse_xml_datetime(value: str | None) -> pd.Timestamp | pd.NaT:
    if value is None:
        return pd.NaT
    return pd.to_datetime(value, utc=True, errors="coerce").tz_localize(None)
