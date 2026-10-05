# Stage 1 Calibration Report

Case name: `full-run_lignite`.

Run type: full Stage 1 calibration.

## Purpose

Stage 1 is the historical ex-post calibration and validation of the rolling 24-hour start-up-cost dispatch rule using observed day-ahead prices.
The empirical exercise validates and calibrates the start-up-cost logic. It does not yet solve price endogeneity. The result is a calibrated rolling-horizon start-up-cost rule, not a fixed historical state path for ParFUM.

Historical gas-state time series such as online capacity, offline capacity, MSO generation, starts, shutdowns, and headroom are diagnostics of this calibration step. They are not later copied into ParFUM. In a later coupling step, only the calibrated rule and parameter values should be transferred, and states should be recomputed recursively inside the model.

## Configuration

- Sample years: [2024]
- Summer months: [5, 6, 7, 8]
- Price treatment: baseline; observed prices are treated as exogenous in Stage 1.
- ParFUM coupling enabled: False
- Must-run method: quantile_regression
- Gas capacity basis: production_unit_available_capacity
- Capacity adjustment: enabled=False, method=none
- Synthetic classes: 50
- eta_full grid: 0.3 to 0.43
- eta_mso: eta_full - 0.05
- mso_frac: 0.4
- Dispatch rule: rolling_horizon_dp
- Forecast horizon hours: 24
- Discount factor: 1.0
- Initial online state: 0
- Startup-cost grid: [0, 500, 50]
- Primary objective: mae

The baseline best estimate is selected by mae.

## Rolling-Horizon DP

The Stage 1 main rule is a receding-horizon DP. For each class and actual hour, the model solves an H-hour dynamic program, implements only the first action, updates the online state, and moves to the next hour. Start-up costs are charged only for OFF-to-online transitions. Terminal value is zero in the current implementation.

## Best Startup Cost

- Best startup_cost_per_mw by primary objective: 500
- Primary objective value: 1620.18

## Fit Metrics At Best Startup Cost

- Mean observed flexible generation: 3452.900 MW
- Mean simulated flexible generation: 4246.901 MW
- RMSE: 2105.195 MW
- NRMSE: 0.609689
- MAE: 1620.183 MW
- Bias: 794.001 MW
- under_MWh: 1209943.535
- over_MWh: 3535571.511
- total_abs_MWh: 4745515.046

`under_MWh` is observed flexible generation above simulated flexible generation. `over_MWh` is simulated flexible generation above observed flexible generation.

## State Diagnostics

- Total starts: 499
- Total shutdowns: 469
- OFF share: 0.547846
- ON_MSO share: 0.092439
- ON_FULL share: 0.359715
- Average online capacity: 4830.260 MW
- Average offline capacity: 5851.611 MW
- Average MSO generation: 388.906 MW
- Average full-load generation: 3857.995 MW

## Static Benchmark

Static merit-order RMSE: 3812.858 MW; total_abs_MWh: 8709586.741.

## Outputs

- Tables: `C:\Users\Philipp.Castro\OneDrive - Universitaet Duisburg-Essen\Dokumente\Git\Startup_costs\results\tables\stage1_calibration\full-run_lignite`
- Figures: `C:\Users\Philipp.Castro\OneDrive - Universitaet Duisburg-Essen\Dokumente\Git\Startup_costs\results\figures\stage1_calibration\full-run_lignite`
- Interactive HTML figures: `C:\Users\Philipp.Castro\OneDrive - Universitaet Duisburg-Essen\Dokumente\Git\Startup_costs\results\figures\stage1_calibration\full-run_lignite`
- Sensitivity rows: 11

## Caveats

- Stage 1 uses observed realized prices as forecast proxies. Prices are exogenous here.
- This is not a price-endogenous ParFUM coupling and not a fixed-point iteration.
- Gas capacity used for dispatch is the configured market-eligible capacity basis after the Startup_costs capacity adjustment, not raw installed capacity directly.
- The final incomplete rolling-horizon hours are excluded from calibration metrics when configured, but remain available in dispatch diagnostics.
