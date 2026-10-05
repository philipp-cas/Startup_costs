"""Post-hoc diagnostics of fixed-parameter 2024 results, without parameter fitting.

ID1 mean is an ex-post price sensitivity, not a forecast or a two-stage trading
model. Main DA results and the existing evaluation masks are never modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from evaluation import evaluate_dispatch
from fixed_parameters import cost_inputs
from observations import INDEX_2024
from optimization import optimize_dispatch

ROOT = Path(__file__).resolve().parent


def read_time_csv(path):
    frame = pd.read_csv(path)
    frame.index = pd.to_datetime(frame.pop("timestamp_utc"), utc=True)
    return frame


def decomposition(unit, price_name, variant, frame, dispatch, margin):
    valid = frame.valid_primary
    actual, modeled = frame.observed_online.eq(1), dispatch.online.eq(1)
    err = (dispatch.power_mw - frame.generation_mw).abs()
    total = err.loc[valid].sum()
    row = {"unit_id": unit["unit_id"], "unit_name": unit["name"],
           "price": price_name, "variant": variant, "n_valid_hours": int(valid.sum()),
           "mae_mw": err.loc[valid].mean(),
           "actual_online_hours": int((valid & actual).sum()),
           "modeled_online_hours": int((valid & modeled).sum())}
    for label, mask in {"false_online": modeled & ~actual,
                        "false_offline": actual & ~modeled,
                        "both_online": actual & modeled,
                        "both_offline": ~actual & ~modeled}.items():
        keep = valid & mask
        row[f"{label}_hours"] = int(keep.sum())
        row[f"{label}_absolute_error_mwh"] = err.loc[keep].sum()  # one-hour grid
        row[f"{label}_error_share_percent"] = 100 * err.loc[keep].sum() / total
    row["median_full_margin_false_online_eur_per_mwh"] = margin.loc[valid & modeled & ~actual].median()
    return row


def plot_irsching(frame, output):
    fig, axes = plt.subplots(3, 1, figsize=(12, 8), sharex=True, constrained_layout=True)
    first = frame.loc[frame.unit_name.eq("Irsching 4")]
    for column, label, color in [("da_price_eur_per_mwh", "Day-Ahead", "#315aab"),
                                  ("id1_mean_eur_per_mwh", "Intraday ID1 (Stundenmittel)", "#c75b19"),
                                  ("full_load_cost_eur_per_mwh", "Volllastkosten", "#555555")]:
        axes[0].step(first.index, first[column], where="post", label=label, color=color)
    axes[0].set_ylabel("EUR/MWh")
    axes[0].set_title("Irsching, 17.–18. April 2024: Preise und Erzeugung")
    axes[0].legend(loc="upper right", fontsize=8)
    for axis, name in zip(axes[1:], ["Irsching 4", "Irsching 5"]):
        sub = frame.loc[frame.unit_name.eq(name)]
        for column, label, color in [("observed_capacity_fraction", "Beobachtet", "#222222"),
                                      ("da_with_startup_capacity_fraction", "DA mit Startkosten", "#315aab"),
                                      ("id1_with_startup_capacity_fraction", "ID1 mit Startkosten", "#c75b19")]:
            axis.step(sub.index, 100 * sub[column], where="post", label=label, color=color)
        axis.set_ylabel(name + "\n% installierter MW")
        axis.set_ylim(-5, 110)
        axis.legend(loc="upper right", fontsize=8)
    for axis in axes:
        axis.grid(alpha=.2)
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%d.%m.\n%H:%M", tz=first.index.tz))
    axes[-1].set_xlabel("UTC; gezeigte Stunden ohne Redispatch-/Unverfügbarkeitskennzeichen")
    for ext in ["png", "pdf"]:
        fig.savefig(output / f"irsching_april_2024.{ext}", dpi=180)
    plt.close(fig)


def operating_pauses(unit, frame, selected, prices, costs):
    """Complete observed OFF gaps with valid ON endpoints; conditional economics.

    A gap's online loss versus the following restart bill is descriptive only:
    it cannot identify start costs without the model's behavioral assumptions.
    """
    off = frame.observed_online.eq(0)
    groups = off.ne(off.shift(fill_value=False)).cumsum()
    rows = []
    capacity = unit["nominal_capacity_mw"]
    minimum = unit["minimum_load_mw"] / capacity
    for _, gap in frame.loc[off].groupby(groups.loc[off]):
        before, after = gap.index[0] - pd.Timedelta(hours=1), gap.index[-1] + pd.Timedelta(hours=1)
        if before not in frame.index or after not in frame.index:
            continue
        whole = frame.loc[before:after]
        if (not whole.valid_primary.all() or frame.at[before, "observed_online"] != 1
                or frame.at[after, "observed_online"] != 1):
            continue
        ix = gap.index
        row = {"unit_id": unit["unit_id"], "unit_name": unit["name"],
               "start_utc": str(ix[0]), "end_utc_inclusive": str(ix[-1]), "hours": len(ix),
               "restart_eur_per_mw": costs.prescribed_startup_cost_eur_per_mw.loc[after]}
        for short, name, price in [("da", "day_ahead", prices.DE_LU), ("id1", "id1_mean", prices.id1_mean)]:
            margin = price.loc[ix] - costs.marginal_cost_eur_per_mwh.loc[ix]
            no_load = costs.no_load_cost_eur_per_hour.loc[ix] / capacity
            available_fraction = frame.events_available_capacity_mw.loc[ix] / capacity
            if available_fraction.lt(minimum).any():
                raise ValueError("Scored pause has capacity below minimum load.")
            best_online_profit = np.maximum(minimum * margin, available_fraction * margin) - no_load
            row[f"{short}_bridge_loss_eur_per_mw"] = -best_online_profit.sum()
            dynamic = selected[(name, "with_startup")]
            static = selected[(name, "without_startup")]
            row[f"{short}_model_bridges_whole_pause"] = bool(dynamic.online.loc[before:after].eq(1).all())
            row[f"{short}_static_has_off_hour"] = bool(static.online.loc[ix].eq(0).any())
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=ROOT / "results/fixed_parameters_2024")
    parser.add_argument("--prices", type=Path, default=ROOT.parents[2] / "Efemod-Paper/database/all_prices.parquet")
    parser.add_argument("--output", type=Path, default=ROOT / "results/model_diagnostics_2024")
    args = parser.parse_args()
    run = json.loads((args.baseline / "run_config.json").read_text(encoding="utf-8"))
    config, units = run["parameters"], run["resolved_units"]
    masks = read_time_csv(args.baseline / "sample_masks_2024.csv")
    baseline = read_time_csv(args.baseline / "dispatch_2024.csv")
    market = pd.read_csv(ROOT / "data/market_2024.csv")
    market.index = pd.to_datetime(market.pop("DateTime"), utc=True)
    if not market.index.equals(INDEX_2024):
        raise ValueError("Market input must be the complete 2024 UTC grid.")
    prices = pd.read_parquet(args.prices, columns=["DE_LU", "id1_mean", "id1_min"])
    # Efemod's import uses id1_price_utc.xlsx and joins on its naive UTC index.
    prices.index = pd.to_datetime(prices.index, utc=True)
    if prices.index.has_duplicates:
        raise ValueError("Duplicate source price hours.")
    prices = prices.reindex(INDEX_2024)
    if not np.isfinite(prices.to_numpy()).all():
        raise ValueError("No filling of incomplete ID1/DA inputs is allowed.")
    np.testing.assert_allclose(prices.DE_LU, market.da_price_eur_per_mwh)
    metrics, errors, window_rows, dispatches, irsching, pauses = [], [], [], [], [], []
    for unit in units:
        uid, capacity = unit["unit_id"], unit["nominal_capacity_mw"]
        frame = masks.loc[masks.block_id.eq(uid)]
        if not frame.index.equals(INDEX_2024):
            raise ValueError("Each unit must retain all consecutive 2024 hours.")
        costs = cost_inputs(market[config["thermal_cost_column"]], unit, config)
        full_cost = costs.full_load_cost_eur_per_hour / capacity
        full_margin = prices.DE_LU - full_cost
        selected = {}
        for price_name in ["day_ahead", "id1_mean"]:
            price = prices.DE_LU if price_name == "day_ahead" else prices.id1_mean
            for variant in ["without_startup", "with_startup"]:
                if price_name == "day_ahead":
                    dispatch = baseline.loc[baseline.unit_id.eq(uid) & baseline.variant.eq(variant)]
                    if not dispatch.index.equals(INDEX_2024):
                        raise ValueError("Incomplete baseline dispatch.")
                    np.testing.assert_array_equal(dispatch.valid_for_evaluation, frame.valid_primary)
                    np.testing.assert_allclose(dispatch.generation_mw, frame.generation_mw, equal_nan=True)
                else:
                    result = optimize_dispatch(price,
                        marginal_cost=costs.marginal_cost_eur_per_mwh,
                        no_load_cost=costs.no_load_cost_eur_per_hour,
                        nominal_capacity_mw=capacity, minimum_load_mw=unit["minimum_load_mw"],
                        startup_cost_eur_per_mw=(0. if variant == "without_startup"
                                                else costs.prescribed_startup_cost_eur_per_mw),
                        available_capacity=frame.events_available_capacity_mw,
                        initial_online=config["initial_online"])
                    dispatch = result.dispatch
                    dispatches.append(dispatch[["power_mw", "online", "start", "shutdown",
                                                "profit_eur_per_mw_capacity"]].assign(
                        unit_id=uid, unit_name=unit["name"], variant=variant,
                        valid_for_evaluation=frame.valid_primary))
                selected[(price_name, variant)] = dispatch
                result_metrics = evaluate_dispatch(frame.generation_mw, dispatch, frame.valid_primary)
                metrics.append({"unit_id": uid, "unit_name": unit["name"], "price": price_name,
                                "variant": variant, **result_metrics})
                errors.append(decomposition(unit, price_name, variant, frame, dispatch, price - full_cost))
        pauses.extend(operating_pauses(unit, frame, selected, prices, costs))
        # Same DA-positive observed-OFF windows for both valuations. No time shifting,
        # price-specific reselection, inferred availability, or missing-to-zero filling.
        keep = frame.valid_primary & frame.observed_online.eq(0) & full_margin.gt(0)
        groups = keep.ne(keep.shift(fill_value=False)).cumsum()
        for _, sub in frame.loc[keep].groupby(groups.loc[keep]):
            ix = sub.index
            startup = costs.prescribed_startup_cost_eur_per_mw.loc[ix[0]]
            row = {"unit_id": uid, "unit_name": unit["name"], "start_utc": str(ix[0]),
                   "end_utc_inclusive": str(ix[-1]), "hours": len(ix),
                   "startup_eur_per_mw": startup}
            for name, price in [("da", prices.DE_LU), ("id1_mean", prices.id1_mean)]:
                gross = (price.loc[ix] - full_cost.loc[ix]).sum()
                row[f"{name}_full_load_surplus_eur_per_mw"] = gross
                row[f"{name}_surplus_after_one_start_eur_per_mw"] = gross - startup
            window_rows.append(row)
        if unit["name"] in ["Irsching 4", "Irsching 5"]:
            detail = frame.loc["2024-04-17":"2024-04-18", ["generation_mw", "valid_primary",
                         "redispatch", "unavailability", "events_unavailability_flag"]].copy()
            detail["unit_name"] = unit["name"]
            detail["capacity_mw"] = capacity
            detail["da_price_eur_per_mwh"] = prices.DE_LU
            detail["id1_mean_eur_per_mwh"] = prices.id1_mean
            detail["full_load_cost_eur_per_mwh"] = full_cost
            detail["observed_capacity_fraction"] = detail.generation_mw / capacity
            for name, price_name in [("da", "day_ahead"), ("id1", "id1_mean")]:
                detail[f"{name}_with_startup_capacity_fraction"] = selected[(price_name, "with_startup")].power_mw / capacity
            irsching.append(detail)
        print(f"{unit['name']}: DA/ID1 diagnosis completed, fixed parameters and identical masks", flush=True)

    metric_frame = pd.DataFrame(metrics)
    comparison = metric_frame.pivot(index=["unit_id", "unit_name"], columns=["price", "variant"],
                                   values=["mae_mw", "f1", "modeled_starts"])
    comparison.columns = ["_".join(c) for c in comparison.columns]
    comparison = comparison.reset_index()
    a = masks.loc[masks.block_id.eq("11WD2IRG4000061X")]
    b = masks.loc[masks.block_id.eq("11WD2IRG5000062N")]
    valid = a.valid_primary & b.valid_primary
    pair = {"common_valid_hours": int(valid.sum()),
            "irsching4_online_hours": int(a.loc[valid, "observed_online"].sum()),
            "irsching5_online_hours": int(b.loc[valid, "observed_online"].sum()),
            "different_observed_online_states_hours": int(a.loc[valid, "observed_online"].ne(b.loc[valid, "observed_online"]).sum())}
    args.output.mkdir(parents=True, exist_ok=True)
    for filename, data in [("price_sensitivity_metrics.csv", metric_frame),
                            ("price_sensitivity_comparison.csv", comparison),
                            ("error_decomposition.csv", pd.DataFrame(errors)),
                            ("observed_off_windows.csv", pd.DataFrame(window_rows)),
                            ("observed_operating_pauses.csv", pd.DataFrame(pauses))]:
        data.to_csv(args.output / filename, index=False)
    pd.concat(dispatches).to_csv(args.output / "id1_dispatch_2024.csv", index_label="timestamp_utc")
    detail = pd.concat(irsching)
    detail.to_csv(args.output / "irsching_april_2024.csv", index_label="timestamp_utc")
    prices.to_csv(args.output / "prices_2024.csv", index_label="timestamp_utc")
    (args.output / "matched_irsching_hours.json").write_text(json.dumps(pair, indent=2) + "\n", encoding="utf-8")
    plot_irsching(detail, args.output)
    files = [args.prices, args.baseline / "run_config.json", args.baseline / "dispatch_2024.csv",
             args.baseline / "sample_masks_2024.csv", ROOT / "data/market_2024.csv",
             Path(__file__), ROOT / "optimization.py", ROOT / "fixed_parameters.py", ROOT / "evaluation.py"]
    manifest = {"scope": "post_hoc_ex_post_price_sensitivity_not_forecast_not_causal",
                "parameters_fitted": False, "evaluation_masks_changed": False,
                "id1_definition": "Efemod id1_mean: hourly arithmetic mean of input ID1 observations, not minimum",
                "time_zone": "source naive UTC index, matching Efemod id1_price_utc.xlsx import",
                "sources": []}
    for path in files:
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        manifest["sources"].append({"path": str(path.resolve()), "sha256": digest})
    (args.output / "diagnostic_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(comparison.to_string(index=False), flush=True)
    print(json.dumps(pair), flush=True)


if __name__ == "__main__":
    main()
