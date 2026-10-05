# Stage 1 Calibration Report

Case name: `full-run_eta_min_0_4_n_classes_50`.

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
- Gas capacity basis: production_unit_available_capacity
- Capacity adjustment: enabled=False, method=none
- Synthetic classes: 20
- eta_full grid: 0.4 to 0.6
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
- Primary objective value: 1677.32

## Fit Metrics At Best Startup Cost

- Mean observed flexible generation: 3116.265 MW
- Mean simulated flexible generation: 2243.570 MW
- RMSE: 1677.323 MW
- NRMSE: 0.538248
- MAE: 1403.422 MW
- Bias: -872.695 MW
- under_MWh: 793226.615
- over_MWh: 184958.450
- total_abs_MWh: 978185.065

`under_MWh` is observed flexible generation above simulated flexible generation. `over_MWh` is simulated flexible generation above observed flexible generation.

## State Diagnostics

- Total starts: 289
- Total shutdowns: 289
- OFF share: 0.745903
- ON_MSO share: 0.056111
- ON_FULL share: 0.197986
- Average online capacity: 2649.003 MW
- Average offline capacity: 7185.379 MW
- Average MSO generation: 173.757 MW
- Average full-load generation: 2069.813 MW

## Static Benchmark

Static merit-order RMSE: 2542.810 MW; total_abs_MWh: 1439218.907.

## Outputs

- Tables: `C:\Users\Philipp.Castro\OneDrive - Universitaet Duisburg-Essen\Dokumente\Git\Startup_costs\results\tables\stage1_calibration\smoke\full-run_eta_min_0_4_n_classes_50`
- Figures: `C:\Users\Philipp.Castro\OneDrive - Universitaet Duisburg-Essen\Dokumente\Git\Startup_costs\results\figures\stage1_calibration\smoke\full-run_eta_min_0_4_n_classes_50`
- Interactive HTML figures: `C:\Users\Philipp.Castro\OneDrive - Universitaet Duisburg-Essen\Dokumente\Git\Startup_costs\results\figures\stage1_calibration\smoke\full-run_eta_min_0_4_n_classes_50`
- Sensitivity rows: 5

## Caveats

- Stage 1 uses observed realized prices as forecast proxies. Prices are exogenous here.
- This is not a price-endogenous ParFUM coupling and not a fixed-point iteration.
- Gas capacity used for dispatch is the configured market-eligible capacity basis after the Startup_costs capacity adjustment, not raw installed capacity directly.
- The final incomplete rolling-horizon hours are excluded from calibration metrics when configured, but remain available in dispatch diagnostics.
