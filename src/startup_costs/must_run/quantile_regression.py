"""Quantile-regression must-run estimation."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

from startup_costs.data.loaders import check_required_columns, ensure_datetime_index

LOGGER = logging.getLogger(__name__)


def compute_daily_degree_days(
    temperature: pd.Series,
    heating_base: float = 15,
    cooling_base: float = 25,
) -> pd.DataFrame:
    """Compute daily average temperature, HDD, and CDD."""
    temperature = temperature.copy()
    if not isinstance(temperature.index, pd.DatetimeIndex):
        raise TypeError("Temperature series must have a DatetimeIndex.")
    daily_temp = pd.to_numeric(temperature, errors="coerce").resample("d").mean()
    features = pd.DataFrame(index=daily_temp.index)
    features["temperature_mean"] = daily_temp
    features["hdd"] = (heating_base - daily_temp).clip(lower=0)
    features["cdd"] = (daily_temp - cooling_base).clip(lower=0)
    return features


def build_quantile_features(
    df: pd.DataFrame,
    temperature_col: str,
    heating_base: float,
    cooling_base: float,
    target_index: pd.DatetimeIndex,
) -> pd.DataFrame:
    """Build hourly features for the must-run quantile regression."""
    df = ensure_datetime_index(df)
    check_required_columns(df, [temperature_col])
    daily = compute_daily_degree_days(df[temperature_col], heating_base, cooling_base)
    features = daily.reindex(target_index.normalize()).copy()
    features.index = target_index
    features["hour"] = target_index.hour
    features["weekday"] = target_index.weekday
    features["month"] = target_index.month
    features["constant"] = 1.0
    return features


def training_years_for_prediction(
    prediction_year: int,
    available_years: Iterable[int],
    early_years: list[int],
    rolling_window_years: int,
    future_train_years: list[int],
) -> list[int]:
    """Return training years for a prediction year using the configured scheme."""
    available = set(available_years)
    if prediction_year <= max(early_years):
        return [year for year in early_years if year in available]
    if prediction_year > max(available):
        return [year for year in future_train_years if year in available]
    years = list(range(prediction_year - rolling_window_years, prediction_year))
    return [year for year in years if year in available]


def estimate_quantile_must_run(
    df: pd.DataFrame,
    target_col: str,
    temperature_col: str,
    quantile: float = 0.05,
    heating_base: float = 15,
    cooling_base: float = 25,
    early_years: list[int] | None = None,
    rolling_window_years: int = 3,
    future_train_years: list[int] | None = None,
    coefficient_output_path: str | Path | None = None,
) -> pd.Series:
    """Estimate a must-run series with simple yearly-window QuantReg models."""
    try:
        import statsmodels.api as sm
    except ImportError as exc:
        raise ImportError("statsmodels is required for quantile-regression must-run estimation.") from exc

    df = ensure_datetime_index(df)
    check_required_columns(df, [target_col, temperature_col])
    early_years = early_years or [2019, 2020, 2021]
    future_train_years = future_train_years or [2023, 2024, 2025]

    y = pd.to_numeric(df[target_col], errors="coerce").clip(lower=0)
    features = build_quantile_features(df, temperature_col, heating_base, cooling_base, df.index)
    model_data = pd.concat({"target": y}, axis=1).join(features)
    feature_cols = ["constant", "hdd", "cdd", "hour", "weekday", "month"]

    predicted = pd.Series(index=df.index, dtype=float, name="must_run_quantile_regression")
    coefficients: list[dict[str, float | int]] = []
    available_years = sorted(model_data.index.year.unique())

    for prediction_year in sorted(model_data.index.year.unique()):
        train_years = training_years_for_prediction(
            prediction_year,
            available_years,
            early_years,
            rolling_window_years,
            future_train_years,
        )
        if not train_years:
            LOGGER.warning("No training years available for prediction year %s.", prediction_year)
            continue

        train = model_data[model_data.index.year.isin(train_years)].dropna(subset=["target", *feature_cols])
        predict = model_data[model_data.index.year == prediction_year].dropna(subset=feature_cols)
        if train.empty or predict.empty:
            LOGGER.warning("Skipping quantile regression for %s because train or prediction data is empty.", prediction_year)
            continue

        model = sm.QuantReg(train["target"], train[feature_cols])
        result = model.fit(q=quantile)
        year_prediction = result.predict(predict[feature_cols]).clip(lower=0)
        predicted.loc[year_prediction.index] = year_prediction

        row = {"prediction_year": prediction_year, "quantile": quantile}
        row.update({f"coef_{name}": value for name, value in result.params.items()})
        coefficients.append(row)
        LOGGER.info("Estimated must-run QuantReg for %s using years %s.", prediction_year, train_years)

    if coefficient_output_path is not None:
        path = Path(coefficient_output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(coefficients).to_csv(path, index=False)
        LOGGER.info("Saved quantile-regression coefficients to %s.", path)

    missing = int(predicted.isna().sum())
    if missing:
        LOGGER.warning("Quantile-regression must-run has %s missing predictions.", missing)
    return predicted


def estimate_parfum_style_quantile_must_run(
    config: dict,
    target_index: pd.DatetimeIndex,
    coefficient_output_path: str | Path | None = None,
) -> pd.Series:
    """Estimate gas must-run with the ParFUM-style HDD/CDD QuantReg approach.

    This mirrors the logic in ParFUM's `must_run_module.py`: historical
    generation is regressed on a constant, daily HDD, and daily CDD. Training
    windows are 2019-2021 for early years, rolling previous three years for
    2022-2025, and 2023-2025 for future years. The function reads ParFUM inputs
    read-only and returns predictions aligned to `target_index`.
    """
    try:
        import statsmodels.api as sm
    except ImportError as exc:
        raise ImportError("statsmodels is required for quantile-regression must-run estimation.") from exc

    if not isinstance(target_index, pd.DatetimeIndex):
        raise TypeError("target_index must be a DatetimeIndex.")

    must_run_config = config.get("must_run", {})
    qr_config = must_run_config.get("quantile_regression", {})
    scheme = must_run_config.get("training_scheme", {})
    freq = config.get("project", {}).get("frequency", "60min")

    generation, temperature = _load_parfum_style_sources(config)
    generation = _make_index_naive(generation)
    temperature = _make_index_naive(temperature)
    generation = _resample_to_freq(generation, freq)
    temperature = _resample_to_freq(temperature, freq)

    target_col = _parfum_quantile_target_col(config)
    temperature_col = _parfum_quantile_temperature_col(config)
    check_required_columns(generation, [target_col])
    check_required_columns(temperature, [temperature_col])

    full_index = temperature.index.union(generation.index).union(target_index).sort_values()
    temp_features = _parfum_style_temperature_features(
        temperature[temperature_col],
        heating_base=must_run_config.get("heating_base", 15),
        cooling_base=must_run_config.get("cooling_base", 25),
        target_index=full_index,
    )
    y = pd.to_numeric(generation[target_col], errors="coerce").clip(lower=0).rename("target")

    model_data = pd.concat({"target": y}, axis=1).join(temp_features, how="right")
    feature_cols = qr_config.get("feature_columns", ["constant", "hdd", "cdd"])
    missing_features = [column for column in feature_cols if column not in model_data.columns]
    if missing_features:
        raise KeyError(f"Missing quantile-regression feature columns: {missing_features}")

    predicted = pd.Series(index=target_index, dtype=float, name="must_run_quantile_regression")
    coefficients: list[dict[str, object]] = []
    quantile = must_run_config.get("quantile", 0.05)
    available_years = sorted(model_data.loc[model_data["target"].notna()].index.year.unique())

    for prediction_year in sorted(set(target_index.year)):
        train_years = training_years_for_prediction(
            prediction_year=prediction_year,
            available_years=available_years,
            early_years=scheme.get("early_years", [2019, 2020, 2021]),
            rolling_window_years=scheme.get("rolling_window_years", 3),
            future_train_years=scheme.get("future_train_years", [2023, 2024, 2025]),
        )
        if not train_years:
            raise ValueError(f"No training years available for must-run QuantReg prediction year {prediction_year}.")

        train = model_data[model_data.index.year.isin(train_years)].dropna(subset=["target", *feature_cols])
        predict_index = target_index[target_index.year == prediction_year]
        predict = model_data.reindex(predict_index).dropna(subset=feature_cols)
        if train.empty:
            raise ValueError(f"No valid QuantReg training data for year {prediction_year} and train years {train_years}.")
        if predict.empty:
            raise ValueError(f"No valid QuantReg prediction features for year {prediction_year}.")

        model = sm.QuantReg(train["target"], train[feature_cols])
        result = model.fit(q=quantile)
        year_prediction = result.predict(predict[feature_cols]).clip(lower=0)
        predicted.loc[year_prediction.index] = year_prediction

        row: dict[str, object] = {
            "prediction_year": prediction_year,
            "quantile": quantile,
            "train_years": ",".join(str(year) for year in train_years),
            "style": qr_config.get("style", "parfum_hdd_cdd"),
        }
        row.update({f"coef_{name}": value for name, value in result.params.items()})
        coefficients.append(row)
        LOGGER.info("Estimated ParFUM-style must-run QuantReg for %s using years %s.", prediction_year, train_years)

    if coefficient_output_path is not None:
        path = Path(coefficient_output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(coefficients).to_csv(path, index=False)
        LOGGER.info("Saved ParFUM-style QuantReg coefficients to %s.", path)

    missing = int(predicted.isna().sum())
    if missing:
        raise ValueError(f"ParFUM-style QuantReg produced {missing} missing must-run predictions.")
    return predicted.clip(lower=0)


def _load_parfum_style_sources(config: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    paths = config.get("paths", {})
    parfum_repo = Path(paths["parfum_repo"])
    qr_config = config.get("must_run", {}).get("quantile_regression", {})
    defaults = config.get("parfum_default_sources", {})

    generation_file = qr_config.get("target_generation_file") or defaults.get("generation_file")
    temperature_file = qr_config.get("temperature_file") or defaults.get("temperature_file")
    if not generation_file or not temperature_file:
        raise ValueError("Must-run QuantReg source files are not configured.")

    generation = _read_table(parfum_repo / generation_file)
    temperature = _read_table(parfum_repo / temperature_file)
    return generation, temperature


def _parfum_quantile_target_col(config: dict) -> str:
    qr_config = config.get("must_run", {}).get("quantile_regression", {})
    defaults = config.get("parfum_default_sources", {})
    return qr_config.get("target_generation_col") or defaults.get("generation_col", "Fossil Gas_Actual")


def _parfum_quantile_temperature_col(config: dict) -> str:
    qr_config = config.get("must_run", {}).get("quantile_regression", {})
    defaults = config.get("parfum_default_sources", {})
    return qr_config.get("temperature_col") or defaults.get("temperature_col", "DE")


def _parfum_style_temperature_features(
    temperature: pd.Series,
    heating_base: float,
    cooling_base: float,
    target_index: pd.DatetimeIndex,
) -> pd.DataFrame:
    daily = compute_daily_degree_days(temperature, heating_base, cooling_base)
    features = daily[["hdd", "cdd"]].reindex(target_index.normalize()).copy()
    features.index = target_index
    features["constant"] = 1.0
    return features[["constant", "hdd", "cdd"]]


def _read_table(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Must-run QuantReg input file not found: {path}")
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path)
    elif path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(path)
    else:
        raise ValueError(f"Unsupported must-run QuantReg input type: {path}")
    if "DateTime" not in df.columns:
        raise KeyError(f"Expected DateTime column in {path}")
    df["DateTime"] = pd.to_datetime(df["DateTime"])
    return df.set_index("DateTime").sort_index()


def _make_index_naive(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if isinstance(df.index, pd.DatetimeIndex) and df.index.tz is not None:
        df.index = df.index.tz_convert(None)
    return df


def _resample_to_freq(df: pd.DataFrame, freq: str) -> pd.DataFrame:
    if len(df.index) < 2:
        return df.resample(freq).mean(numeric_only=True)
    source_step = df.index.to_series().diff().dropna().median()
    target_step = pd.Timedelta(freq)
    if target_step < source_step:
        return df.resample(freq).ffill()
    return df.resample(freq).mean(numeric_only=True)
