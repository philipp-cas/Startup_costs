"""Construction of the canonical hourly dataset."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd

from startup_costs.data.capacity_adjustment import apply_market_capacity_adjustment
from startup_costs.data.gas_availability import add_gas_availability_candidates
from startup_costs.data.loaders import (
    align_to_index,
    check_required_columns,
    read_csv_with_datetime,
    read_excel_with_datetime,
    resample_to_frequency,
)
from startup_costs.utils.time import make_hourly_index

LOGGER = logging.getLogger(__name__)


def build_canonical_dataset(config: dict[str, Any]) -> pd.DataFrame:
    """Build a canonical time-indexed dataset from configured data sources.

    If `data_sources.canonical_input_file` is set, that file is loaded directly.
    Otherwise this function attempts to merge individually configured source files.
    Exact ParFUM column mappings must be provided in `config/config.yaml`.
    """
    project = config["project"]
    columns = config.get("columns", {})
    data_sources = config.get("data_sources", {})
    freq = project.get("frequency", "60min")
    target_index = make_hourly_index(project["start_date"], project["end_date"], freq=freq)

    canonical_file = data_sources.get("canonical_input_file")
    datetime_col = columns.get("datetime", "DateTime")
    if canonical_file:
        df = _read_table(canonical_file, datetime_col=datetime_col)
        df = _make_index_naive(df)
        df = resample_to_frequency(df, freq)
        df = align_to_index(df, target_index)
        LOGGER.info("Loaded canonical input file: %s", canonical_file)
        return df

    if data_sources.get("use_parfum_defaults", False):
        return build_canonical_dataset_from_parfum_defaults(config, target_index=target_index, freq=freq)

    frames: list[pd.DataFrame] = []
    source_specs = [
        ("price_file", columns.get("price")),
        ("generation_file", columns.get("observed_generation")),
        ("availability_file", columns.get("availability")),
        ("fuel_cost_file", columns.get("fuel_cost")),
        ("weather_file", columns.get("temperature")),
    ]
    for source_key, required_column in source_specs:
        source_path = data_sources.get(source_key)
        if not source_path:
            LOGGER.warning("No %s configured. This column must be added before full workflow runs.", source_key)
            continue
        frame = _read_table(source_path, datetime_col=datetime_col)
        frame = _make_index_naive(frame)
        if required_column:
            check_required_columns(frame, [required_column])
            frame = frame[[required_column]]
        frame = align_to_index(resample_to_frequency(frame, freq), target_index)
        frames.append(frame)

    if not frames:
        raise ValueError(
            "No canonical dataset could be built. Set data_sources.canonical_input_file "
            "or configure individual source files in config/config.yaml."
        )

    dataset = pd.concat(frames, axis=1)
    dataset = dataset.loc[:, ~dataset.columns.duplicated()]
    LOGGER.info("Built canonical dataset with columns: %s", list(dataset.columns))
    return dataset


def build_canonical_dataset_from_parfum_defaults(
    config: dict[str, Any],
    target_index: pd.DatetimeIndex,
    freq: str,
) -> pd.DataFrame:
    """Build the canonical dataset from explicit ParFUM default file mappings."""
    paths = config["paths"]
    parfum_repo = Path(paths["parfum_repo"])
    sources = config.get("parfum_default_sources", {})
    columns = config.get("columns", {})
    fuel_config = config.get("fuel_costs", {})

    price = _load_mapped_series(parfum_repo / sources["price_file"], sources["price_col"], "da_price", freq, target_index)
    generation = _load_mapped_series(
        parfum_repo / sources["generation_file"],
        sources["generation_col"],
        "gas_act",
        freq,
        target_index,
    )
    availability_factor = _load_mapped_series(
        parfum_repo / sources["availability_factor_file"],
        sources["availability_factor_col"],
        "gas_availability_factor",
        freq,
        target_index,
    )
    installed_capacity = _load_installed_capacity(
        parfum_repo / sources["installed_capacity_file"],
        sources["installed_capacity_col"],
        target_index,
    )
    fuel_cost_col = sources.get("fuel_cost_col")
    if fuel_cost_col:
        fuel_cost = _load_mapped_series(
            parfum_repo / sources["fuel_cost_file"],
            fuel_cost_col,
            "gas_fuel_cost",
            freq,
            target_index,
        )
    else:
        fixed_fuel_cost = fuel_config.get("fixed_fuel_cost_eur_per_mwh_th")
        if fixed_fuel_cost is None:
            raise ValueError(
                "No fuel_cost_col is configured for the active technology and "
                "fuel_costs.fixed_fuel_cost_eur_per_mwh_th is missing."
            )
        fuel_cost = pd.Series(
            float(fixed_fuel_cost),
            index=target_index,
            name="gas_fuel_cost",
        )
        LOGGER.warning(
            "Using fixed fuel cost %.4f EUR/MWh_th for the active technology.",
            float(fixed_fuel_cost),
        )
    co2_price = _load_mapped_series(
        parfum_repo / sources["co2_price_file"],
        sources["co2_price_col"],
        "co2_price",
        freq,
        target_index,
    )
    temperature = _load_mapped_series(
        parfum_repo / sources["temperature_file"],
        sources["temperature_col"],
        columns.get("temperature", "temperature"),
        freq,
        target_index,
    )

    dataset = pd.concat([price, generation, availability_factor, installed_capacity, fuel_cost, co2_price, temperature], axis=1)
    dataset["gas_technical_avail"] = (
        dataset["gas_availability_factor"] * dataset["gas_installed_capacity"]
    ).clip(lower=0)
    dataset = add_gas_availability_candidates(dataset, config, target_index)
    adjustment = config.get("capacity_adjustment", {})
    technical_col = adjustment.get("technical_availability_col", "gas_technical_avail")
    if technical_col not in dataset.columns:
        LOGGER.warning(
            "Configured capacity_adjustment.technical_availability_col=%s missing; falling back to gas_technical_avail.",
            technical_col,
        )
        technical_col = "gas_technical_avail"
    dataset = apply_market_capacity_adjustment(
        dataset,
        config,
        technical_col=technical_col,
        generation_col="gas_act",
        output_col=columns.get("availability", "gas_avail"),
    )

    if fuel_config.get("include_co2", True):
        factor = float(
            fuel_config.get(
                "co2_t_per_mwh_th",
                fuel_config.get("gas_co2_t_per_mwh_th", 0.20196),
            )
        )
        dataset[columns.get("fuel_cost", "gas_mc")] = dataset["gas_fuel_cost"] + dataset["co2_price"] * factor
        LOGGER.info("Built gas_mc as configured fuel cost + CO2 * %.5f t/MWh_th.", factor)
    else:
        dataset[columns.get("fuel_cost", "gas_mc")] = dataset["gas_fuel_cost"]
        LOGGER.warning("Built gas_mc from gas fuel cost only because fuel_costs.include_co2 is false.")

    dataset = dataset.rename(
        columns={
            "da_price": columns.get("price", "da_price"),
            "gas_act": columns.get("observed_generation", "gas_act"),
        }
    )
    LOGGER.info("Built canonical dataset from ParFUM defaults with columns: %s", list(dataset.columns))
    return dataset


def validate_required_canonical_columns(df: pd.DataFrame, config: dict[str, Any]) -> None:
    """Validate columns required for the exogenous-price dispatch workflow."""
    dispatch = config.get("dispatch", {})
    required = [
        dispatch.get("price_col", "da_price"),
        dispatch.get("fuel_cost_col", "gas_mc"),
        dispatch.get("availability_col", "gas_avail"),
        dispatch.get("observed_generation_col", "gas_act"),
    ]
    check_required_columns(df, required)


def _read_table(path: str | Path, datetime_col: str) -> pd.DataFrame:
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        return read_csv_with_datetime(file_path, datetime_col=datetime_col)
    if suffix in {".xlsx", ".xls"}:
        return read_excel_with_datetime(file_path, datetime_col=datetime_col)
    raise ValueError(f"Unsupported input file type for {file_path}. Expected CSV or Excel.")


def _load_mapped_series(
    path: Path,
    source_col: str,
    output_col: str,
    freq: str,
    target_index: pd.DatetimeIndex,
) -> pd.Series:
    frame = _make_index_naive(_read_table(path, datetime_col="DateTime"))
    check_required_columns(frame, [source_col])
    series = pd.to_numeric(frame[source_col], errors="coerce").rename(output_col)
    regular = series.to_frame().resample(freq).mean(numeric_only=True)[output_col]
    return regular.reindex(target_index).rename(output_col)


def _load_installed_capacity(path: Path, source_col: str, target_index: pd.DatetimeIndex) -> pd.Series:
    frame = _make_index_naive(_read_table(path, datetime_col="DateTime"))
    check_required_columns(frame, [source_col])
    series = pd.to_numeric(frame[source_col], errors="coerce").sort_index()
    installed = series.reindex(target_index, method="ffill").rename("gas_installed_capacity")
    if installed.isna().any():
        installed = installed.bfill()
        LOGGER.warning("Installed gas capacity required backfilling at the start of the target index.")
    return installed


def _make_index_naive(df: pd.DataFrame) -> pd.DataFrame:
    """Convert timezone-aware timestamps to timezone-naive timestamps."""
    df = df.copy()
    if isinstance(df.index, pd.DatetimeIndex) and df.index.tz is not None:
        df.index = df.index.tz_convert(None)
    return df
