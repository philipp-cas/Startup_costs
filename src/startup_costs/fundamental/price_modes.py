"""Configuration helpers for price-endogeneity modes."""

from __future__ import annotations

SUPPORTED_PRICE_MODES = {"baseline", "local_price_impact", "fixed_point"}


def validate_price_endogeneity_mode(mode: str) -> str:
    """Validate and normalize the configured price-endogeneity mode."""
    normalized = str(mode).strip().lower()
    if normalized not in SUPPORTED_PRICE_MODES:
        raise ValueError(
            f"Unsupported price_endogeneity_mode '{mode}'. "
            f"Expected one of {sorted(SUPPORTED_PRICE_MODES)}."
        )
    return normalized


def get_price_endogeneity_mode(config: dict) -> str:
    """Return the selected price-endogeneity mode from config."""
    methodology = config.get("methodology", {})
    return validate_price_endogeneity_mode(methodology.get("price_endogeneity_mode", "baseline"))


def get_price_mode_config(config: dict) -> dict:
    """Return the nested config for the selected price-endogeneity mode."""
    mode = get_price_endogeneity_mode(config)
    methodology = config.get("methodology", {})
    mode_config = methodology.get(mode, {})
    if not isinstance(mode_config, dict):
        raise TypeError(f"methodology.{mode} must be a mapping.")
    return {"price_endogeneity_mode": mode, **mode_config}


def is_baseline_mode(config: dict) -> bool:
    """Return True if observed prices are treated as exogenous."""
    return get_price_endogeneity_mode(config) == "baseline"


def is_local_price_impact_mode(config: dict) -> bool:
    """Return True if local own-quantity price impact is selected."""
    return get_price_endogeneity_mode(config) == "local_price_impact"


def is_fixed_point_mode(config: dict) -> bool:
    """Return True if the future fixed-point mode is selected."""
    return get_price_endogeneity_mode(config) == "fixed_point"


def fail_if_fixed_point_selected(config: dict) -> None:
    """Raise a clear placeholder error for the not-yet-connected fixed-point mode."""
    if is_fixed_point_mode(config):
        fixed = config.get("methodology", {}).get("fixed_point", {})
        raise NotImplementedError(
            "methodology.price_endogeneity_mode='fixed_point' is configured, but the full "
            "ParFUM endogenous-price iteration is not connected yet. Required future steps: "
            "pass aggregate simulated gas dispatch to ParFUM, run market-clearing prices, "
            f"iterate until tolerance={fixed.get('tolerance', 0.01)} with max_iterations="
            f"{fixed.get('max_iterations', 20)} and damping={fixed.get('damping', 0.5)}."
        )
