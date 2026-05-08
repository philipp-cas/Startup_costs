# Start-up Costs for Gas-Fired Power Plants

This project estimates and prepares the integration of gas-fired power plant start-up costs in a fundamental electricity market model.

The research question is:

> How can start-up costs of gas-fired power plants be represented in a fundamental merit-order electricity market model, given that start-up decisions are forward-looking, state-dependent, and price-endogenous?

## Why Start-up Costs Matter

Static merit-order models represent fuel and CO2 costs as marginal costs per MWh. Start-up costs are different because they are incurred once when a unit moves from `OFF` to `ON`. A gas unit may therefore stay online at minimum load during a short low-price spell if the loss from remaining online is smaller than the cost of shutting down and restarting later.

The current default specification is an exogenous-price empirical baseline. Observed day-ahead prices are treated as given. The code also contains a local price-impact mode and ParFUM coupling artifacts, but the full endogenous-price fixed point is still a planned extension.

## Baseline Empirical Strategy

The first baseline estimates one aggregate start-up cost parameter in EUR/MW for flexible gas-fired generation.

Main assumptions:

- sample years: 2023, 2024, and 2025
- summer months: May, June, July, and August
- observed prices are exogenous
- aggregate gas generation is used, not plant-level generation
- observed gas generation is decomposed into must-run and flexible generation
- flexible gas capacity is available gas capacity net of must-run
- the flexible fleet is split equally across 100 synthetic efficiency classes
- full-load efficiencies are uniformly spaced from 33.333333% to 60%
- minimum-load output is 30% of flexible class capacity
- minimum-load efficiency is 6 percentage points below full-load efficiency
- one uniform start-up cost parameter is used for all classes
- the default empirical dispatch rule is `rolling_horizon_dp`

This baseline is Stage 1 of the project: historical ex-post calibration and
validation of the rolling 24-hour start-up-cost rule using observed prices.
It does not yet solve price endogeneity and it does not run ParFUM. The output
is a calibrated rule and one uniform `startup_cost_per_mw`, not a fixed
historical gas-state path for later ParFUM runs.

The core decomposition is:

```text
gas_generation_observed = must_run_generation + flexible_gas_generation
flexible_gas_observed = max(gas_generation_observed - estimated_must_run, 0)
flexible_available_gas_capacity = max(available_gas_capacity - estimated_must_run_generation, 0)
```

In the baseline specification, must-run generation is removed before constructing the synthetic flexible gas fleet. This avoids assigning non-price-driven generation to price-responsive efficiency classes. The model is calibrated on flexible gas generation only; total gas generation is reported as a diagnostic after adding must-run back to simulated flexible generation.

## Must-Run Estimation

Must-run handling is configurable in `config/config.yaml`:

```yaml
must_run:
  preferred_method: "quantile_regression"
  methods: ["weekly_minimum", "quantile_regression"]
```

Available methods:

- `quantile_regression`: preferred current baseline. The default style is `parfum_hdd_cdd`, which mirrors the ParFUM must-run logic: aggregate historical gas generation is regressed on a constant, daily heating degree days, and daily cooling degree days using `statsmodels.QuantReg`.
- `weekly_minimum`: transparent benchmark based on weekly minimum observed gas generation.

The ParFUM-style quantile regression reads ParFUM inputs read-only:

- generation: `input_prep/historical_data/historical_data_generation_by_production_type_2019_2025.xlsx`, column `Fossil Gas_Actual`
- temperature: `input_data/input_temperature_2019_2030.csv`, column `DE`

Training windows follow the ParFUM convention:

- 2019-2021: train on 2019-2021
- 2022-2025: train on the previous three years
- 2026-2030: train on 2023-2025

The selected method is saved in `must_run_preferred_method`. The dispatch workflow always uses `must_run_preferred`, subtracts it before constructing the flexible gas fleet, and adds it back only for total-generation diagnostics.

For each class and hour:

```text
mc_full = gas_fuel_cost / eta_full
mc_mso = gas_fuel_cost / eta_mso
```

## Dispatch Rule Hierarchy

The project separates three dispatch rules:

- `rolling_horizon_dp`: preferred empirical rule for calibration and later fundamental-model integration. At each hour and class it solves a short `H`-hour dynamic program, applies only the first action, updates the online state, and repeats. This can choose paths inside the horizon, for example running for several hours, shutting down through a bad-price interval, and restarting later.
- `finite_horizon_dp`: ex-post finite-horizon Bellman benchmark using the realized future price path over the full sample. It is useful for validating the dynamic logic, but it assumes perfect foresight over the sample and should not be interpreted as the preferred operational rule.
- `static_merit_order`: diagnostic benchmark without intertemporal start-up-cost logic.

Default rolling-horizon DP:

- each class keeps a previous online state `0/1`
- at every hour, the model solves a small DP over the next `H` hours with actions `OFF`, `ON_MSO`, and `ON_FULL`
- start-up costs are charged only when the previous state is `OFF` and the selected action is `ON_MSO` or `ON_FULL`
- the rule accepts any externally supplied base price series: observed prices, local price-impact prices, or future ParFUM-generated prices
- if another module already provides action-specific prices, `ON_MSO` and `ON_FULL` prices can be passed directly and are used in the current and forward operating-profit calculations
- terminal value at the end of the rolling window is currently zero
- only the first action from the optimal `H`-hour policy is implemented in the realized path
- `H`, the discount factor, terminal value, initial state, and incomplete-horizon handling are configured in `dispatch`
- if `drop_last_incomplete_horizon` is true, final hours without a complete
  `H`-hour look-ahead are excluded from calibration metrics while remaining in
  dispatch diagnostics

For a previously offline class inside the rolling DP, the first-period value comparison is:

```text
value_OFF_from_OFF  = pi_off  + discounted continuation value offline
value_MSO_from_OFF  = pi_mso  - startup_cost + discounted continuation value online
value_FULL_from_OFF = pi_full - startup_cost + discounted continuation value online
```

For an already online class, no start-up cost is charged:

```text
value_OFF_from_ON  = pi_off  + discounted continuation value offline
value_MSO_from_ON  = pi_mso  + discounted continuation value online
value_FULL_from_ON = pi_full + discounted continuation value online
```

A previously offline class is therefore activated only if the optimal path over the forecast horizon justifies paying the start-up cost. This is the current empirical interpretation of the estimated start-up-cost parameter.

Historical gas-state time series such as online capacity, offline capacity,
MSO generation, headroom, starts, and shutdowns are Stage 1 diagnostics. They
are not later copied into ParFUM. In a later coupling step, only the calibrated
rule and parameter values should be transferred; dynamic states must be
recomputed recursively inside the fundamental-model workflow.

Finite-horizon DP benchmark:

- for each class, solve a finite-horizon dynamic program with previous online state `0/1`
- available actions are `OFF`, `ON_MSO`, and `ON_FULL`
- terminal values are zero
- start-up costs are charged only for transitions from previous state `OFF` to `ON_MSO` or `ON_FULL`
- after the backward recursion, simulate the optimal class path forward from `dispatch.initial_online_state`

For an offline class, the DP compares:

```text
value_OFF_from_OFF  = pi_off  + V_next(0)
value_MSO_from_OFF  = pi_mso  - startup_cost + V_next(1)
value_FULL_from_OFF = pi_full - startup_cost + V_next(1)
```

For an already online class, no start-up cost is charged:

```text
value_OFF_from_ON  = pi_off  + V_next(0)
value_MSO_from_ON  = pi_mso  + V_next(1)
value_FULL_from_ON = pi_full + V_next(1)
```

A positive current full-load margin is therefore not sufficient to start. Starting occurs only when the value of becoming online, including current and future margins, exceeds the value of remaining offline after paying the start-up cost. This creates hysteresis and allows `ON_MSO` operation as a state-preserving mode.

Because this DP uses the realized future price path and terminal value over the sample, it is an ex-post perfect-foresight benchmark. It remains important for checking Bellman logic but is not the default empirical rule.

## Running the Workflow

Run Stage 1 from the project root with one orchestrator script. All substantive
methodological choices remain in `config/config.yaml`; the command only chooses
smoke mode or the full Stage 1 run.

```powershell
python -B scripts/00_run_stage1.py
```

`stage1_run.mode` in the config controls whether this is a smoke test or full
run. Command-line flags can still override the config:

```powershell
python -B scripts/00_run_stage1.py --smoke-test
```

Run the full historical calibration only after the smoke run passes:

```powershell
python -B scripts/00_run_stage1.py --full-run
```

The runner executes the Stage 1 scripts in order:

```text
01_build_dataset.py
02_estimate_must_run.py
03_build_synthetic_fleet.py
05_startup_cost_sensitivity.py
```

The optional single-parameter dispatch script can also be included:

```powershell
python -B scripts/00_run_stage1.py --smoke-test --include-single-dispatch
```

The same Stage 1 machinery can be run for different thermal technologies via
`technology.active` in `config/config.yaml`:

```yaml
technology:
  active: "gas"        # gas, hard_coal, lignite
  profiles:
    gas:
      fleet:
        n_classes: 50
        eta_min: 0.40
        eta_max: 0.60
        delta_eta_mso: 0.06
        mso_frac: 0.30
      dispatch:
        startup_cost_per_mw: 100.0
      estimation:
        startup_cost_grid_min: 0
        startup_cost_grid_max: 200
        startup_cost_grid_step: 20

    hard_coal:
      fleet:
        n_classes: 50
        eta_min: 0.33
        eta_max: 0.46
        delta_eta_mso: 0.05
        mso_frac: 0.35

    lignite:
      fleet:
        n_classes: 50
        eta_min: 0.30
        eta_max: 0.43
        delta_eta_mso: 0.05
        mso_frac: 0.40
```

The code keeps the historical internal names `gas_act`, `gas_avail`, and
`gas_mc` for backwards compatibility. The active technology profile maps those
internal columns to the correct ParFUM production-type columns, fuel-cost
column, CO2 factor, ENTSO-E PSR type, and availability-capacity basis. Gas uses
`NaturalGas`, hard coal uses `HardCoal`, and lignite currently uses a configured
fixed fuel-cost placeholder because the ParFUM fuel-cost table has no explicit
lignite fuel-cost column.

The global `fleet`, `dispatch`, and `estimation` sections remain as fallbacks.
Whenever `technology.active` is set, matching values in
`technology.profiles.<active>.fleet`, `.dispatch`, and `.estimation` override
those fallbacks. This lets each technology keep its own efficiency range,
minimum-load assumption, number of classes, start-up-cost grid, and baseline
dispatch settings without manual edits before every run.

For advanced debugging, the scripts can still be run step by step:

```powershell
python -B scripts/01_build_dataset.py --smoke-test
python -B scripts/02_estimate_must_run.py --smoke-test
python -B scripts/03_build_synthetic_fleet.py --smoke-test
python -B scripts/05_startup_cost_sensitivity.py --smoke-test
```

Use the inspection scripts if the ParFUM data mapping still needs to be checked:

```powershell
python -B scripts/00_check_inputs.py
python -B scripts/07_inspect_parfum_repository.py
```

## ParFUM Input Mappings

ParFUM is used as a read-only reference and data source. The baseline builder uses explicit mappings from `config/config.yaml` when `data_sources.use_parfum_defaults` is `true`.

Current default mappings:

- `da_price`: `input_data/input_da_prices_2019_2025.csv`, column `DE_LU`
- `gas_act`: `input_prep/historical_data/historical_data_generation_by_production_type_2019_2025.xlsx`, column `Fossil Gas_Actual`
- `gas_availability_factor`: `input_data/input_thermal_availability_2019_2030.csv`, column `Fossil Gas_DE_LU`
- `gas_installed_capacity`: `input_data/input_installed_capacity_2019_2030.csv`, column `Fossil Gas_DE_LU`
- `gas_technical_avail`: derived as `gas_availability_factor * gas_installed_capacity`
- `gas_avail`: market-eligible gas capacity after the `capacity_adjustment` step inside `Startup_costs`
- `gas_fuel_cost`: `input_data/input_fuel_costs_2019_2030.csv`, column `NaturalGas`
- `co2_price`: `input_data/input_co2_prices_2019_2030.csv`, column `Co2_EUR_per_tonne`
- `gas_mc`: derived as `gas_fuel_cost + co2_price * gas_co2_t_per_mwh_th`
- `temperature`: `input_data/input_temperature_2019_2030.csv`, column `DE`

The default gas CO2 factor is configured as `fuel_costs.gas_co2_t_per_mwh_th = 0.20196`. If any mapping becomes unclear or should be replaced by a newer ParFUM pipeline output, update the config and regenerate diagnostics:

```powershell
python -B scripts/00_check_inputs.py
python -B scripts/07_inspect_parfum_repository.py
```

After changing data mappings, must-run settings, or the gas-capacity adjustment, rerun scripts `01` to `04` before interpreting dispatch results. Full sensitivity outputs from an older data build should be treated as stale until `05 --full-run` has been rerun.

The mapping table is saved to `results/diagnostics/parfum_default_mappings.csv`, and the broader inventory is saved to `results/diagnostics/input_inventory.csv`.

Important availability convention: the ParFUM thermal-availability input is treated as a technical-availability benchmark, not as final market-eligible dispatch capacity. The Stage 1 baseline now uses the active technology profile's configured capacity basis. For gas, hard coal, and lignite this is `production_unit_available_capacity`: ENTSO-E 14.1.B production-unit capacity net of registered outage unavailability when those outage events are available. The baseline capacity adjustment is implemented explicitly inside `Startup_costs`.

## Market-Eligible Gas Capacity

Installed and technically available gas capacity is not the same as flexible capacity available to the day-ahead merit order. The installed gas fleet can include reserve units, industrial/autoproducer units, heat-led CHP, locally constrained capacity, and capacity that is technically present but not generally price-responsive in the wholesale market.

The project therefore separates:

```text
gas_technical_avail = gas_installed_capacity * outage_based_availability
gas_capacity_basis_mw = configured capacity basis for the start-up project
gas_avail           = market-eligible gas capacity used by the start-up module
```

The gas capacity and outage logic is implemented inside `Startup_costs` in `src/startup_costs/data/gas_availability.py`. It can read saved outage-availability artifacts, build an outage-registered gas capacity from normalized ENTSO-E outage events, and fetch ENTSO-E `14.1.B Installed Capacity Per Production Unit` as an explicit unit-level capacity basis. The outage-registered concept is different from total installed capacity: it measures the capacity of gas units that actually appear in the outage-event data. The `14.1.B` concept measures the installed net capacity of reported production units and is useful because `16.1.A Actual Generation per Generation Unit` provides unit-level generation but does not reliably include installed capacity fields.

The configured capacity basis is controlled in `config/config.yaml`:

```yaml
gas_availability:
  enabled: true
  capacity_basis: "registered_available_capacity"
```

Available capacity-basis options are:

- `canonical_technical`: use `gas_installed_capacity * gas_availability_factor`
- `saved_available_capacity`: use the saved absolute outage-based availability from the thermal-availability pipeline
- `registered_available_capacity`: use capacity of outage-registered gas units net of reported outages, if normalized outage events are configured
- `registered_capacity`: use the installed capacity of outage-registered gas units, if normalized outage events are configured
- `production_unit_capacity`: use ENTSO-E `14.1.B` installed capacity per production unit
- `production_unit_available_capacity`: use ENTSO-E `14.1.B` production-unit capacity net of registered outage unavailability, if outage events are available

The default `capacity_adjustment` is implemented inside `Startup_costs`, not imported from ParFUM. It uses an empirical peak envelope of observed gas generation plus a configurable margin to cap the configured capacity basis:

```yaml
capacity_adjustment:
  enabled: true
  method: "empirical_peak_envelope"
  groupby: "year_month"
  peak_quantile: 0.995
  margin_mw: 500.0
```

This is a deliberate working assumption. It addresses the empirical problem that a technically available gas-capacity series around the installed fleet can imply far more dispatchable capacity than is visible in historical wholesale-market generation. The likely reasons include reserve units, industrial/autoproducer plants, heat-led CHP, units outside normal day-ahead dispatch, and units that are technically installed but not generally available to the public market.

The raw outage-based availability and the adjusted capacity are both saved in `canonical_dataset.csv`:

- `gas_technical_avail`
- `gas_outage_saved_installed_capacity`
- `gas_outage_saved_available_capacity`
- `gas_production_unit_capacity`
- `gas_production_unit_available_capacity`
- `gas_capacity_basis_mw`
- `gas_capacity_basis_source`
- `gas_market_capacity_cap_mw`
- `gas_avail`
- `gas_avail_adjustment_mw`
- `gas_avail_adjustment_method`

Diagnostics are written to `results/diagnostics/gas_capacity_adjustment_summary.csv`, `results/diagnostics/gas_availability_candidates_summary.csv`, and `results/diagnostics/gas_availability_source_comparison_2023_2025_summer.csv`. This design keeps the capacity question explicit instead of silently assuming all installed gas capacity is flexible market capacity.

To fetch and inspect a small ENTSO-E outage and `14.1.B` production-unit capacity sample directly inside `Startup_costs`, run:

```powershell
python -B scripts/09_fetch_gas_outage_availability.py --all-technologies --smoke-test
```

Smoke fetches write `_smoke.csv` files and do not overwrite the full capacity artifacts. To refresh only 14.1.B capacity for all configured technologies over the project period, run:

```powershell
python -B scripts/09_fetch_gas_outage_availability.py --all-technologies --only-production-unit-capacity
```

The full 14.1.B outputs are technology-specific:

- `data/external/entsoe_gas_production_unit_capacity_units.csv`
- `data/processed/gas_production_unit_capacity.csv`
- `data/external/entsoe_hard_coal_production_unit_capacity_units.csv`
- `data/processed/hard_coal_production_unit_capacity.csv`
- `data/external/entsoe_lignite_production_unit_capacity_units.csv`
- `data/processed/lignite_production_unit_capacity.csv`
- `results/diagnostics/thermal_outage_api_fetch_report.csv`

The empirical capacity cap should be treated as an estimable or sensitivity-tested object, not as a final truth. Future versions should compare this approach with plant-status information from administrative sources, reserve classifications, CHP/autoproducer flags, and plant-level availability or generation data.

## Price Endogeneity Modes

The selected price-endogeneity treatment is controlled by one config value:

```yaml
methodology:
  price_endogeneity_mode: "baseline"
```

Available modes:

- `baseline`: observed day-ahead prices are used directly. This is the exogenous-price benchmark.
- `local_price_impact`: each synthetic gas class internalizes a local price impact,
  `p_i,t(a) = p_t^base - rho_t q_i,t(a)`. For full load, `q_i,t(a)` is class capacity; for MSO, it is MSO capacity. This is a local approximation to price endogeneity, not a full equilibrium.
- `fixed_point`: planned full endogenous-price extension. Aggregate simulated gas dispatch will be passed to ParFUM, market-clearing prices will be recomputed, and dispatch/prices will be iterated until convergence. This currently fails fast with a clear `NotImplementedError`.

The distinction matters:

- `local_price_impact` means each class internalizes the estimated marginal price effect of its own generation.
- `fixed_point` means aggregate simulated gas dispatch affects the market model, prices update, and dispatch is recomputed until convergence.

The current project implements `baseline` and `local_price_impact`. For `local_price_impact`, rho can be constant or loaded from a file. The future `parfum_perturbation` option is documented but not yet connected.

## Coupling The Start-Up-Cost Module With ParFUM

ParFUM does not explicitly model start-up costs. It is therefore not sufficient by itself for the intertemporal start-up-cost problem. This project introduces the start-up-cost mechanism outside ParFUM with the Bellman-inspired dispatch module.

The direction of the coupling is:

```text
start-up-cost module -> dynamic gas state / online capacity -> ParFUM market clearing
```

not:

```text
ParFUM -> start-up-cost solution
```

The key economic idea is that start-up costs do not enter as marginal-cost mark-ups on every generated MWh. Instead, they affect which flexible gas capacity is online, offline, or held at minimum stable output. These dynamic gas states can then be passed to ParFUM as modified gas availability or fixed gas generation inputs.

Coupling options prepared in `parfum_coupling`:

- `price_impact_only`: use ParFUM later to estimate the local slope of residual demand / merit order.
- `fixed_generation_override`: feed simulated gas generation from the start-up-cost module into ParFUM.
- `dynamic_online_capacity`: feed online capacity and MSO generation into ParFUM, allowing ParFUM to clear remaining online headroom.

The script:

```powershell
python -B scripts/06_prepare_parfum_coupling.py
```

creates:

- `data/processed/parfum_gas_state_summary.csv`
- `data/processed/parfum_gas_capacity_override.csv`
- `data/processed/parfum_gas_generation_override.csv`
- `results/diagnostics/parfum_coupling_report.md`

For development:

```powershell
python -B scripts/06_prepare_parfum_coupling.py --smoke-test
```

Direct ParFUM execution is not attempted yet. The files and diagnostics are interface artifacts for a later safe ParFUM integration.

## Development and Smoke Tests

Use smoke tests while developing. Smoke mode is configured in `config/config.yaml`
under `development.smoke_test`. The current detailed smoke setting uses June
2024, 20 efficiency classes, a 24-hour rolling horizon, and a small start-up
cost grid so the workflow checks file loading, must-run handling, fleet
construction, dispatch logic, metrics, outputs, plots, and diagnostics without
running the full calibration.

Recommended development command:

```powershell
python -B scripts/00_run_stage1.py --smoke-test
```

The Stage 1 runner writes smoke outputs with a `_smoke` suffix.
It also writes a Stage 1 smoke package under `results/tables/stage1_calibration/smoke/`,
`results/figures/stage1_calibration/smoke/`, and
`results/reports/stage1_calibration_report_smoke.md`.

Optional step-by-step smoke workflow:

```powershell
python -B scripts/01_build_dataset.py --smoke-test
python -B scripts/02_estimate_must_run.py --smoke-test
python -B scripts/03_build_synthetic_fleet.py --smoke-test
python -B scripts/05_startup_cost_sensitivity.py --smoke-test
```

Only run the full Stage 1 calibration after the smoke test passes:

```powershell
python -B scripts/00_run_stage1.py --full-run
```

Without `--smoke-test` or `--full-run`, the Stage 1 runner uses
`stage1_run.mode` from `config/config.yaml`. The sensitivity script itself
still refuses large production runs unless `--full-run` is passed explicitly by
the runner or from the command line.
The full Stage 1 report is written to
`results/reports/stage1_calibration_report.md`.

## Key Outputs

Processed data:

- `data/processed/canonical_dataset.csv`
- `data/processed/must_run.csv`
- `data/processed/dispatch_input.csv`
- `data/processed/flexible_generation_inputs.csv`
- `data/processed/efficiency_classes.csv`
- `data/processed/class_capacity.csv`
- `data/processed/dispatch.csv`
- `data/processed/dispatch_rule_diagnostics.csv`
- `data/processed/dp_value_diagnostics.csv` when `dispatch.rule: "finite_horizon_dp"`
- `data/processed/dispatch_comparison.csv`

The dispatch and comparison outputs include dynamic gas-state variables prepared for later ParFUM coupling:

- `gas_mso_generation_MW`
- `gas_online_headroom_MW`
- `gas_newly_started_capacity_MW`
- `gas_remaining_online_capacity_MW`
- `gas_offline_capacity_MW`
- `gas_dispatchable_capacity_MW`

Tables:

- `results/tables/dispatch_quantity_metrics.csv`
- `results/tables/dispatch_comparison_2023_2025_summer.csv`
- `results/tables/dispatch_balance_summary.csv`
- `results/tables/startup_cost_sensitivity_2023_2025_summer_<price_mode>_<dispatch_rule>.csv`
- `results/tables/best_startup_cost_parameters_2023_2025_summer_<price_mode>_<dispatch_rule>.csv`
- `results/tables/stage1_calibration/startup_cost_sensitivity.csv`
- `results/tables/stage1_calibration/best_startup_cost_parameters.csv`
- `results/tables/stage1_calibration/best_dispatch_summary.csv`
- `results/tables/stage1_calibration/state_transition_summary.csv`

Diagnostics:

- `results/diagnostics/baseline_sample_diagnostics.csv`
- `results/diagnostics/gas_capacity_adjustment_summary.csv`
- `results/diagnostics/gas_availability_source_comparison_2023_2025_summer.csv`
- `results/diagnostics/state_shares_by_class.csv`
- `results/diagnostics/dispatch_transition_diagnostics.csv`
- `results/diagnostics/input_inventory.csv`
- `results/diagnostics/parfum_inventory.md`
- `results/diagnostics/parfum_coupling_report.md`

Figures:

- observed vs simulated flexible gas generation
- observed vs simulated total gas generation
- start-up cost sensitivity
- state-share plot by efficiency class
- state heatmap for a selected summer week
- price and marginal-cost thresholds for selected classes
- Stage 1 objective curve, representative week, scatter, residuals, state shares, starts/shutdowns, and capacity-basis diagnostics under `results/figures/stage1_calibration/`

Metric convention:

- `under_MWh` is the MWh by which the model underestimates observed flexible
  generation: `max(observed - simulated, 0)`.
- `over_MWh` is the MWh by which the model overestimates observed flexible
  generation: `max(simulated - observed, 0)`.
- `total_abs_MWh = under_MWh + over_MWh`.

## Current Limitations

- no endogenous price feedback yet
- no plant-level dispatch yet
- no endogenous expectations yet
- no ramping constraints yet
- no minimum up/down time constraints yet
- one uniform start-up cost parameter only
- the rolling-horizon rules use realized future prices as forecast proxies in the current exogenous-price data run; a true forecast model is not implemented yet
- the finite-horizon DP uses the full realized future sample path and is an ex-post perfect-foresight benchmark
- the market-eligible gas-capacity adjustment is currently empirical and must be validated against plant-status and reserve data

## Planned Next Steps

- integrate the ParFUM fundamental model for price feedback
- use plant-level generation and availability data
- include additional moments such as starts and cycle lengths
- test alternative efficiency distributions
- estimate fuel-dependent or technology-dependent start-up costs
- replace realized-price forecast proxies with explicit price or margin forecasts in `rolling_horizon_dp`

The ParFUM repository is treated as read-only. This project saves intermediate files under `data/` and results under `results/` in `Startup_costs`.
