# Stage 1 Calibration Report

Run type: smoke test.

## Purpose

Stage 1 is the historical ex-post calibration and validation of the rolling 24-hour start-up-cost dispatch rule using observed day-ahead prices.
The empirical exercise validates and calibrates the start-up-cost logic. It does not yet solve price endogeneity. The result is a calibrated rolling-horizon start-up-cost rule, not a fixed historical state path for ParFUM.

Historical gas-state time series such as online capacity, offline capacity, MSO generation, starts, shutdowns, and headroom are diagnostics of this calibration step. They are not later copied into ParFUM. In a later coupling step, only the calibrated rule and parameter values should be transferred, and states should be recomputed recursively inside the model.

## Configuration

- Sample years: [2024]
- Summer months: not restricted
- Price treatment: baseline; observed prices are treated as exogenous in Stage 1.
- ParFUM coupling enabled: False
- Must-run method: quantile_regression
- Gas capacity basis: registered_available_capacity
- Capacity adjustment: enabled=True, method=empirical_peak_envelope
- Synthetic classes: 20
- eta_full grid: 0.33333333 to 0.6
- eta_mso: eta_full - 0.06
- mso_frac: 0.3
- Dispatch rule: rolling_horizon_dp
- Forecast horizon hours: 24
- Discount factor: 1.0
- Initial online state: 0
- Startup-cost grid: [0, 100, 200, 350, 500]
- Primary objective: rmse

The baseline best estimate is selected by RMSE of flexible gas generation.

## Rolling-Horizon DP

The Stage 1 main rule is a receding-horizon DP. For each class and actual hour, the model solves an H-hour dynamic program, implements only the first action, updates the online state, and moves to the next hour. Start-up costs are charged only for OFF-to-online transitions. Terminal value is zero in the current implementation.

## Best Startup Cost

- Best startup_cost_per_mw by primary objective: 100
- Primary objective value: 2008.95

## Fit Metrics At Best Startup Cost

- Mean observed flexible generation: 3116.265 MW
- Mean simulated flexible generation: 1520.303 MW
- RMSE: 2008.948 MW
- NRMSE: 0.644665
- MAE: 1664.492 MW
- Bias: -1595.962 MW
- under_MWh: 1136268.150
- over_MWh: 23882.864
- total_abs_MWh: 1160151.015

`under_MWh` is observed flexible generation above simulated flexible generation. `over_MWh` is simulated flexible generation above observed flexible generation.

## State Diagnostics

- Total starts: 237
- Total shutdowns: 237
- OFF share: 0.803958
- ON_MSO share: 0.042083
- ON_FULL share: 0.153958
- Average online capacity: 1787.630 MW
- Average offline capacity: 6867.077 MW
- Average MSO generation: 114.569 MW
- Average full-load generation: 1405.734 MW

## Static Benchmark

Static merit-order RMSE: 2242.520 MW; total_abs_MWh: 1247375.040.

## Outputs

- Tables: `C:\Users\Philipp.Castro\OneDrive - Universitaet Duisburg-Essen\Dokumente\Git\Startup_costs\results\tables\stage1_calibration\smoke`
- Figures: `C:\Users\Philipp.Castro\OneDrive - Universitaet Duisburg-Essen\Dokumente\Git\Startup_costs\results\figures\stage1_calibration\smoke`
- Sensitivity rows: 5

## Caveats

- Stage 1 uses observed realized prices as forecast proxies. Prices are exogenous here.
- This is not a price-endogenous ParFUM coupling and not a fixed-point iteration.
- Gas capacity used for dispatch is the configured market-eligible capacity basis after the Startup_costs capacity adjustment, not raw installed capacity directly.
- The final incomplete rolling-horizon hours are excluded from calibration metrics when configured, but remain available in dispatch diagnostics.
