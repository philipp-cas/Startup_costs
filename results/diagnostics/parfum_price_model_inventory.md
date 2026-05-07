# ParFUM Price Model Inventory

Generated read-only. No ParFUM files are modified or executed.

## Purpose

This diagnostic prepares future estimation of rho_t by perturbing gas generation and rerunning the ParFUM market-clearing price model.

## Search Terms

- `gas_avail`
- `gas generation`
- `available capacity`
- `installed capacity`
- `da_price`
- `fuel costs`
- `input_fuel_costs`
- `input_installed_capacity`
- `merit order`
- `price`
- `residual demand`
- `demand`
- `renewables`
- `dispatch`

## Candidate Data Files

| relative_path | suffix | size_mb | gas | price | availability | generation |
| --- | --- | ---: | --- | --- | --- | --- |
| database\2023-ExAnteInformationAvailableCapacityPower-de-20231231100206.csv | .csv | 0.488 | False | True | True | False |
| database\20250326_FeVEA_EU_2023_ts_pt_av_rel.csv | .csv | 3.583 | False | True | False | False |
| database\20250422_FeVEA_EU_2023_ts_pt_av_rel.csv | .csv | 6.184 | False | True | False | False |
| database\chp_must_run_production.csv | .csv | 2.281 | False | True | False | False |
| database\chp_must_run_production_DE.csv | .csv | 4.653 | False | True | False | False |
| database\chp_must_run_production_backup.csv | .csv | 2.242 | False | True | False | False |
| database\historical_thermal_avail_DE_2019_2025.csv | .csv | 5.321 | False | True | True | False |
| database\worldcities.csv | .csv | 4.581 | False | True | False | False |
| input_data\260415_test_25\avail_share_fix_suggestions_260415_test_25_2023_2025.csv | .csv | 0.002 | False | True | True | False |
| input_data\260415_test_25\avail_share_fix_suggestions_260415_test_25_2025.csv | .csv | 0.002 | False | True | True | False |
| input_data\260420_test_25\avail_share_fix_suggestions_260420_test_25_2023_2025.csv | .csv | 0.002 | False | True | True | False |
| input_data\hydro_pumped_storage_regression_coefficients.csv | .csv | 0.005 | False | True | False | False |
| input_data\input_chp_must_run_2021_2030.csv | .csv | 23.240 | False | True | False | False |
| input_data\input_co2_prices_2019_2030.csv | .csv | 4.535 | False | True | False | False |
| input_data\input_da_prices_2019_2025.csv | .csv | 1.961 | False | True | False | False |
| input_data\input_demand_2019_2030.csv | .csv | 8.096 | False | True | False | False |
| input_data\input_fuel_costs_2019_2030.csv | .csv | 7.897 | False | True | False | False |
| input_data\input_hps_2019_2030.csv | .csv | 16.801 | False | True | False | False |
| input_data\input_id1_2019_2025.csv | .csv | 5.196 | False | True | False | False |
| input_data\input_installed_capacity_2019_2030.csv | .csv | 0.026 | False | True | True | False |
| input_data\input_must_run_2019_2030.csv | .csv | 10.939 | False | True | False | False |
| input_data\input_temperature_2019_2030.csv | .csv | 10.126 | False | True | False | False |
| input_data\input_thermal_availability_2019_2030.csv | .csv | 8.946 | False | True | True | False |
| input_data\input_thermal_availability_2021_2030.csv | .csv | 7.323 | False | True | True | False |
| input_data\input_thermal_availability_annual_factors_2019_2030.csv | .csv | 0.002 | False | True | True | False |
| input_data\input_thermal_availability_annual_mw_adjustments_2019_2030.csv | .csv | 0.002 | False | True | True | False |
| input_data\input_trade_2019_2030.csv | .csv | 4.189 | False | True | False | False |
| input_data\must_run_generation_2019_2030.csv | .csv | 34.453 | False | True | False | True |
| input_data\must_run_regression_coefficients.csv | .csv | 0.013 | False | True | False | False |
| input_data\trade_balance_regression_coefficients.csv | .csv | 0.009 | False | True | False | False |
| input_prep\future_data\future_data_co2_prices_2026_2030.csv | .csv | 1.841 | False | True | False | False |
| input_prep\future_data\future_data_fuel_prices_2026_2030.csv | .csv | 2.279 | False | True | False | False |
| input_prep\future_data\future_data_installed_capacity_2026_2030.csv | .csv | 0.012 | False | True | True | False |
| input_prep\future_data\future_data_load_2026_2030.csv | .csv | 4.146 | False | True | False | False |
| input_prep\future_data\future_data_temperature_2026_2030.csv | .csv | 4.225 | False | True | False | False |
| input_prep\future_data\future_data_thermal_availability_2026_2030.csv | .csv | 3.596 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2019-ExAnteInformationAvailableCapacityPower-de-20191231090047.csv | .csv | 0.480 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2020-ExAnteInformationAvailableCapacityPower-de-20201231090242.csv | .csv | 0.458 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2021-ExAnteInformationAvailableCapacityPower-de-20211231090851.csv | .csv | 0.511 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2022-ExAnteInformationAvailableCapacityPower-de-20221230100241.csv | .csv | 0.513 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2023-ExAnteInformationAvailableCapacityPower-de-20231231100206.csv | .csv | 0.488 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2024-ExAnteInformationAvailableCapacityPower-de-20240809080212.csv | .csv | 0.483 | False | True | True | False |
| input_prep\historical_data\historical_data_co2_prices_2019_2025.csv | .csv | 2.694 | False | True | False | False |
| input_prep\historical_data\historical_data_fuel_prices_2019_2025.csv | .csv | 5.654 | False | True | False | False |
| input_prep\historical_data\historical_data_installed_capacity_2019_2025.csv | .csv | 0.014 | False | True | True | False |
| input_prep\historical_data\historical_data_load_2019_2025.csv | .csv | 4.040 | False | True | False | False |
| input_prep\historical_data\historical_data_temperature_2019_2025.csv | .csv | 5.901 | False | True | False | False |
| input_prep\historical_data\historical_hydro_data_2019_2025.csv | .csv | 12.380 | False | True | False | False |
| input_prep\historical_data\historical_id1_data_2019_2025.csv | .csv | 5.196 | False | True | False | False |
| output_analysis\thermal_availability_validation\Fossil_Brown_coal_Lignite_comparison.csv | .csv | 7.470 | False | True | True | False |
| output_analysis\thermal_availability_validation\Fossil_Gas_DE_LU_availability_mw_adjustment_2025.csv | .csv | 0.690 | True | True | True | False |
| output_analysis\thermal_availability_validation\Fossil_Gas_DE_LU_availability_scaling_2025.csv | .csv | 0.694 | True | True | True | False |
| output_analysis\thermal_availability_validation\Fossil_Gas_comparison.csv | .csv | 7.550 | True | True | True | False |
| output_analysis\thermal_availability_validation\Fossil_Hard_coal_comparison.csv | .csv | 7.497 | False | True | True | False |
| output_analysis\thermal_availability_validation\Nuclear_comparison.csv | .csv | 3.942 | False | True | True | False |
| output_analysis\thermal_availability_validation\thermal_availability_mw_adjustment_summary.csv | .csv | 0.002 | False | True | True | False |
| output_analysis\thermal_availability_validation\thermal_availability_scaling_summary.csv | .csv | 0.002 | False | True | True | False |
| output_analysis\thermal_availability_validation\thermal_availability_validation_summary.csv | .csv | 0.001 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist\Fossil_Brown_coal_Lignite_comparison.csv | .csv | 7.470 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist\Fossil_Gas_comparison.csv | .csv | 7.550 | True | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist\Fossil_Hard_coal_comparison.csv | .csv | 7.497 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist\Nuclear_comparison.csv | .csv | 3.942 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist\thermal_availability_validation_summary.csv | .csv | 0.001 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist_fullaxis\Fossil_Brown_coal_Lignite_comparison.csv | .csv | 7.470 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist_fullaxis\Fossil_Gas_comparison.csv | .csv | 7.550 | True | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist_fullaxis\Fossil_Hard_coal_comparison.csv | .csv | 7.497 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist_fullaxis\Nuclear_comparison.csv | .csv | 3.942 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist_fullaxis\thermal_availability_validation_summary.csv | .csv | 0.001 | False | True | True | False |
| output_data\20260416_hist_DE_2019_2025_ts_pt_av_rel.csv | .csv | 5.321 | False | True | False | False |
| output_data\20260416_hist_DE_LU_2019_2025\20260416_hist_DE_LU_2019_2025_ts_ins.csv | .csv | 3.191 | False | True | False | False |
| output_data\20260416_hist_DE_LU_2019_2025\20260416_hist_DE_LU_2019_2025_ts_pt_av_abs.csv | .csv | 5.232 | False | True | False | False |
| output_data\20260416_hist_DE_LU_2019_2025\20260416_hist_DE_LU_2019_2025_ts_pt_av_rel.csv | .csv | 5.321 | False | True | False | False |
| output_data\20260416_hist_DE_LU_2019_2025\20260416_hist_DE_LU_2019_2025_ts_pt_gen_units.csv | .csv | 1.534 | False | True | False | True |
| output_data\20260416_smoke\20260416_test_DE_2024_smoke_ts_pt_av_rel.csv | .csv | 0.588 | False | True | False | False |
| output_data\20260416_smoke\20260416_test_DE_LU_2024_smoke\20260416_test_DE_LU_2024_smoke_ts_ins.csv | .csv | 0.439 | False | True | False | False |
| output_data\20260416_smoke\20260416_test_DE_LU_2024_smoke\20260416_test_DE_LU_2024_smoke_ts_pt_av_abs.csv | .csv | 0.532 | False | True | False | False |
| output_data\20260416_smoke\20260416_test_DE_LU_2024_smoke\20260416_test_DE_LU_2024_smoke_ts_pt_av_rel.csv | .csv | 0.588 | False | True | False | False |
| output_data\20260416_smoke\20260416_test_DE_LU_2024_smoke\20260416_test_DE_LU_2024_smoke_ts_pt_gen_units.csv | .csv | 0.220 | False | True | False | True |
| output_data\260205_test\run_specs_260205_test.csv | .csv | 0.000 | False | True | False | False |
| output_data\260415_test_25\intraday_id1_260415_test_25_2025_smoke.csv | .csv | 14.148 | False | True | False | False |
| output_data\260415_test_25\run_specs_260415_test_25.csv | .csv | 0.000 | False | True | False | False |
| output_data\260420_test_25\intraday_id1_260420_test_25_2025.csv | .csv | 27.247 | False | True | False | False |
| output_data\260420_test_25\run_specs_260420_test_25.csv | .csv | 0.001 | False | True | False | False |
| output_data\avail_check_compat.csv | .csv | 7.281 | False | True | True | False |
| output_data\avail_check_fixed_shares.csv | .csv | 0.002 | False | True | True | False |
| output_data\avail_check_full.csv | .csv | 8.893 | False | True | True | False |
| output_data\avail_check_future.csv | .csv | 3.578 | False | True | True | False |
| output_data\intraday_id1_smoke_2025.csv | .csv | 19.932 | False | True | False | False |
| output_data\tmp_future_availability_2026_2030.csv | .csv | 3.578 | False | True | True | False |
| output_data\tmp_future_availability_2026_2030_v2.csv | .csv | 3.578 | False | True | True | False |
| output_data\tmp_future_availability_pkg.csv | .csv | 3.578 | False | True | True | False |
| output_data\tmp_input_thermal_availability_2019_2030.csv | .csv | 8.893 | False | True | True | False |
| output_data\tmp_input_thermal_availability_2019_2030_v2.csv | .csv | 8.893 | False | True | True | False |
| output_data\tmp_input_thermal_availability_2021_2030.csv | .csv | 7.281 | False | True | True | False |
| output_data\tmp_input_thermal_availability_2021_2030_v2.csv | .csv | 7.281 | False | True | True | False |
| output_data\tmp_input_thermal_availability_pkg.csv | .csv | 8.893 | False | True | True | False |
| output_data\tmp_input_thermal_availability_pkg_compat.csv | .csv | 7.281 | False | True | True | False |
| ChangeLog.xlsx | .xlsx | 0.218 | False | False | False | False |
| database\20250326_available_capacity_2023_ENTSOE_ADDINFO.xlsx | .xlsx | 1.136 | False | True | True | False |
| database\250604_EU_new_hps_fit_avail_hps_fit.xlsx | .xlsx | 0.009 | False | True | True | False |

## Code References

| term | relative_path | line | snippet |
| --- | --- | ---: | --- |
| available capacity | README.md | 85 | `In ParFuM, **two separate options** are implemented to account for **CHP must-run** and **Non-CHP must-run** generation, which reduces the available capacity included in the merit order.` |
| available capacity | README.md | 87 | `In each time step, the available capacity per production type to be included in the merit-order is calculated depending on:` |
| available capacity | README.md | 89 | `1. Technically available capacity` |
| available capacity | README.md | 128 | `- ```chp_mustrun_corrected_capacities```: Technically available capacity - inflexible CHP must-run capacity` |
| available capacity | functions\get_input.py | 26 | `Fixed share of available capacity used, if avail_is_fix is True` |
| available capacity | input_prep\README.md | 36 | `- Aim: Historical time series of relative available capacity per production type and map code` |
| available capacity | input_prep\README.md | 114 | `1. Load regression fit and independent variables of scenario year, applies regression model to calc available capacity of hydro pumped storage capacities` |
| available capacity | input_prep\README.md | 122 | `\| `database/ts_pt_av_rel.to_csv(FILE_NAME + "_ts_pt_av_rel.csv")` \| Time series of historical available capacity per production type and map code \|` |
| available capacity | output_analysis\validate_thermal_availability.py | 9 | `- MW: available capacity vs realized output` |
| available capacity | output_analysis\validate_thermal_availability.py | 10 | `- a scatter plot: available capacity vs realized output` |
| available capacity | output_analysis\validate_thermal_availability.py | 417 | `label="Available Capacity (MW)",` |
| available capacity | output_analysis\validate_thermal_availability.py | 446 | `"""Create a scatter plot of available capacity vs realized output."""` |
| available capacity | output_analysis\validate_thermal_availability.py | 464 | `ax.set_xlabel("Available Capacity (MW)")` |
| available capacity | output_analysis\validate_thermal_availability.py | 466 | `ax.set_title(f"{technology.label}: Available Capacity vs Realized Output")` |
| available capacity | parfum\parfum.py | 1074 | `# Make sure the share is not bigger than the available capacity` |
| available capacity | input_prep\availability\thermal_availability.py | 37 | `9. Derive available capacity for the production type as:` |
| available capacity | input_prep\availability\thermal_availability.py | 80 | `- ``*_ts_pt_av_abs.csv``   available capacity in MW` |
| installed capacity | README.md | 74 | `If the field chp_is_absolute is set in the power_plants list, the constant value specified there (relative to installed capacity) is used as a fixed must-run factor. Otherwise, the value calculated by the regression in MW is used.` |
| installed capacity | functions\get_input.py | 293 | `"Replace installed capacity of %s (%s MW) with default value: %s",` |
| installed capacity | functions\get_input.py | 301 | `"Added production type %s with default installed capacity: %s",` |
| installed capacity | functions\get_input.py | 329 | `logger.warning("Installed capacity of %s not in power plants", key)` |
| installed capacity | functions\get_input.py | 464 | `logger.warning("No installed capacity for %s, using 0 availability", pt_key)` |
| installed capacity | input_prep\README.md | 17 | `- `availability/fixed_availability_shares.py` – estimate `avail_share_fix` for fixed-availability technologies from historical output divided by installed capacity` |
| installed capacity | input_prep\README.md | 80 | `1. Load historical generation and installed capacity` |
| installed capacity | output_analysis\validate_thermal_availability.py | 8 | `- relative: availability vs realized output / installed capacity` |
| installed capacity | output_analysis\validate_thermal_availability.py | 404 | `label="Realized Output / Installed Capacity",` |
| installed capacity | parfum\inputs.py | 190 | `"""Installed Capacity of production types"""` |
| installed capacity | input_prep\availability\annual_thermal_availability_scaling.py | 501 | `ax.set_ylabel("Share of installed capacity")` |
| installed capacity | input_prep\availability\fixed_availability_shares.py | 125 | `"installed capacity for one case-specific power_plants workbook."` |
| installed capacity | input_prep\availability\fixed_availability_shares.py | 238 | `"""Load installed capacity and align it to the generation index."""` |
| installed capacity | input_prep\availability\fixed_availability_shares.py | 239 | `require_input_file(path, "installed capacity CSV")` |
| installed capacity | input_prep\availability\fixed_availability_shares.py | 444 | `logger.info("Loading installed capacity for %s-%s", args.start_year, args.end_year)` |
| installed capacity | input_prep\availability\thermal_availability.py | 81 | `- ``*_ts_ins.csv``         installed capacity in MW` |
| installed capacity | input_prep\availability\thermal_availability.py | 868 | `- subtract unavailable MW from installed capacity` |
| installed capacity | input_prep\future_data\future_installed_capacity_generator.py | 194 | `logger.info("Saved future installed capacity to %s", FUTURE_CSV)` |
| installed capacity | input_prep\future_data\future_installed_capacity_generator.py | 200 | `logger.info("Saved combined installed capacity to %s", OUTPUT_CSV)` |
| installed capacity | input_prep\future_data\future_installed_capacity_generator.py | 202 | `print("\nFuture installed capacity generator summary")` |
| installed capacity | input_prep\historical_data\historical_installed_capacity_fetcher.py | 299 | `print("\nHistorical installed capacity fetcher summary")` |
| da_price | main.py | 145 | `da_prices_file = os.path.join("input_data", "input_da_prices_2019_2025.csv")` |
| da_price | main.py | 146 | `da_prices_raw = pd.read_csv(da_prices_file, parse_dates=["DateTime"])` |
| da_price | main.py | 147 | `da_prices_raw.set_index("DateTime", inplace=True)` |
| da_price | main.py | 151 | `da_start = da_prices_raw.index.min()` |
| da_price | main.py | 152 | `da_end = da_prices_raw.index.max()` |
| da_price | main.py | 159 | `da_prices = da_prices_raw.loc[overlap_start:overlap_end, ["DE_LU"]].copy()` |
| da_price | main.py | 160 | `da_prices.index = da_prices.index.tz_localize(None)` |
| da_price | main.py | 168 | `da_prices.index.min():da_prices.index.max(), config_model["case_name"]` |
| da_price | main.py | 170 | `da_prices[config_model["case_name"]] = sim_overlap.values` |
| da_price | main.py | 176 | `plot_hourly_mean(da_prices, config_model["case_name"], output_directory)` |
| da_price | main.py | 180 | `da_prices, REFERENCE, config_model["case_name"], output_directory` |
| da_price | main.py | 184 | `da_prices, config_model["case_name"], REFERENCE, output_directory, grouped_df` |
| da_price | main.py | 187 | `da_prices, config_model["case_name"], REFERENCE, output_directory, grouped_df` |
| da_price | main.py | 190 | `da_prices, config_model["case_name"], REFERENCE, output_directory, eval_stats_ext` |
| da_price | main.py | 193 | `da_prices, REFERENCE, config_model["case_name"], output_directory` |
| da_price | functions\get_input.py | 354 | `da_file = os.path.join("input_data", "input_da_prices_2019_2025.csv")` |
| da_price | functions\get_input.py | 356 | `da_prices = pd.read_csv(da_file, parse_dates=["DateTime"])` |
| da_price | functions\get_input.py | 357 | `da_prices.set_index("DateTime", inplace=True)` |
| da_price | functions\get_input.py | 358 | `pt_values = da_prices["DE_LU"].clip(lower=0)` |
| da_price | intraday\intraday_modelling.py | 31 | ```input_data/input_da_prices_2019_2025.csv``` |
| da_price | intraday\intraday_modelling.py | 65 | `price_spread = id1_price - da_price` |
| da_price | intraday\intraday_modelling.py | 69 | `- ``da_price`` is the historical hourly day-ahead price expanded to the same` |
| da_price | intraday\intraday_modelling.py | 80 | `- ``da_price``` |
| da_price | intraday\intraday_modelling.py | 168 | `id1_price_qXX = da_price + spread_qXX` |
| da_price | intraday\intraday_modelling.py | 180 | `4. adds them to ``da_price``` |
| da_price | intraday\intraday_modelling.py | 256 | `DEFAULT_DA_HISTORY = ROOT / "input_data" / "input_da_prices_2019_2025.csv"` |
| da_price | intraday\intraday_modelling.py | 262 | `"da_price",` |
| da_price | intraday\intraday_modelling.py | 351 | `da.name = "da_price"` |
| da_price | intraday\intraday_modelling.py | 437 | `covariates["da_price"] = price_series.astype(float)` |
| da_price | intraday\intraday_modelling.py | 475 | `train["price_spread"] = train["id1_price"] - train["da_price"]` |
| da_price | intraday\intraday_modelling.py | 506 | `series = pd.Series(prices, index=dates, name="da_price")` |
| da_price | intraday\intraday_modelling.py | 537 | `series.name = "da_price"` |
| da_price | intraday\intraday_modelling.py | 644 | `out["spread_actual"] = out["id1_price_actual"] - out["da_price"]` |
| da_price | intraday\intraday_modelling.py | 708 | `result[f"id1_price_{suffix}"] = result["da_price"] + result[f"spread_{suffix}"]` |
| da_price | intraday\intraday_modelling.py | 717 | `result[column.replace("spread_", "id1_price_")] = result["da_price"] + result[column]` |
| da_price | input_prep\historical_data\historical_da_prices_fetcher.py | 51 | `OUTPUT_CSV_PATH = "input_data/input_da_prices_2019_2025.csv"` |
| da_price | input_prep\historical_data\historical_da_prices_fetcher.py | 227 | `def fetch_historical_da_prices(credentials: dict, map_codes: list[str]) -> pd.DataFrame:` |
| da_price | input_prep\historical_data\historical_da_prices_fetcher.py | 306 | `prices = fetch_historical_da_prices(credentials, map_codes)` |
| fuel costs | functions\get_input.py | 23 | `- fuel_costs_is_fix: @ get_FuelCosts -> identify if fuel costs are fixed` |
| fuel costs | functions\get_input.py | 32 | `Otherwise fetches fuel costs from datastream via DSEE db:` |
| fuel costs | functions\get_input.py | 335 | `# Load fuel costs from global CSV (already in €/MWh)` |
| fuel costs | functions\get_input.py | 337 | `logger.info("Fuel Costs: Load from CSV: %s", csv_file)` |
| input_fuel_costs | functions\get_input.py | 336 | `csv_file = os.path.join("input_data", "input_fuel_costs_2019_2030.csv")` |
| input_fuel_costs | input_prep\future_data\future_fuel_prices_generator.py | 13 | `input_data/input_fuel_costs_2019_2030.csv` |
| input_fuel_costs | input_prep\future_data\future_fuel_prices_generator.py | 68 | `OUTPUT_CSV     = _REPO_ROOT / "input_data" / "input_fuel_costs_2019_2030.csv"` |
| input_fuel_costs | input_prep\model_extensions\trade_module.py | 40 | `5) input_data/input_fuel_costs_2019_2030.csv` |
| input_fuel_costs | input_prep\model_extensions\trade_module.py | 128 | `FUEL_FILE = INPUT_DATA_DIR / "input_fuel_costs_2019_2030.csv"` |
| input_installed_capacity | functions\get_input.py | 263 | `csv_file = os.path.join("input_data", "input_installed_capacity_2019_2030.csv")` |
| input_installed_capacity | output_analysis\validate_thermal_availability.py | 562 | `default=str(INPUT_DATA_DIR / "input_installed_capacity_2019_2030.csv"),` |
| input_installed_capacity | input_prep\availability\fixed_availability_shares.py | 81 | `DEFAULT_INSTALLED_CAPACITY_FILE = INPUT_DATA_DIR / "input_installed_capacity_2019_2030.csv"` |
| input_installed_capacity | input_prep\availability\fixed_availability_shares.py | 159 | `help="Installed-capacity CSV. Default: input_data/input_installed_capacity_2019_2030.csv",` |
| input_installed_capacity | input_prep\availability\prepare_availability_inputs.py | 219 | `REPO_ROOT / "input_data" / "input_installed_capacity_2019_2030.csv",` |
| input_installed_capacity | input_prep\availability\thermal_availability.py | 19 | ```input_data/input_installed_capacity_2019_2030.csv``.` |
| input_installed_capacity | input_prep\availability\thermal_availability.py | 573 | `future_file = INPUT_DATA_DIR / "input_installed_capacity_2019_2030.csv"` |
| input_installed_capacity | input_prep\future_data\future_installed_capacity_generator.py | 15 | `input_data/input_installed_capacity_2019_2030.csv` |
| input_installed_capacity | input_prep\future_data\future_installed_capacity_generator.py | 39 | `# Default values are taken from input_installed_capacity_2021_2030.csv (2026 row).` |
| input_installed_capacity | input_prep\future_data\future_installed_capacity_generator.py | 106 | `OUTPUT_CSV     = _REPO_ROOT / "input_data" / "input_installed_capacity_2019_2030.csv"` |
| merit order | README.md | 85 | `In ParFuM, **two separate options** are implemented to account for **CHP must-run** and **Non-CHP must-run** generation, which reduces the available capacity included in the merit order.` |
| merit order | README.md | 117 | `- added to merit order` |
| merit order | README.md | 139 | `- **New ```cmax```** to reflect everything leaves the merit order to non-chp must-run` |
| merit order | README.md | 140 | `- assumption: Online capacities are the cheapest available. This adjustment accounts for the fact that for non-chp mustrun, everything else leaves the merit order -> only the cheapest x% remain!` |
| merit order | README.md | 185 | `## Steps to include additional countries to the Merit Order` |
| merit order | parfum\merit_order.py | 25 | `merit order` |
| merit order | parfum\merit_order.py | 122 | `raise Exception("Decreasing cost segments in merit order")` |
| merit order | parfum\parfum.py | 195 | `"Costs are constant and there is no must-run, will only calculate merit order once"` |
| merit order | parfum\parfum.py | 205 | `"Costs are not constant or there is mustrun, will calculate merit order for every timestep"` |
| merit order | parfum\parfum.py | 670 | `* Create merit order segments` |
| merit order | parfum\parfum.py | 723 | `# Prices are calculated by interpolating between the merit order breakpoints at the` |
| merit order | parfum\parfum.py | 1031 | `# leaves the merit order -> only the cheapest x% remain!` |
| price | main.py | 11 | `plot_annual_prices_with_quantiles: Plots daily mean prices over the year with 10% and 90% quantile bands for both reference and model.` |
| price | main.py | 12 | `plot_price_duration_curve: Plots the price duration curve` |
| price | main.py | 33 | `from intraday.intraday_modelling import estimate_intraday_prices, resolve_training_years` |
| price | main.py | 40 | `plot_annual_prices_with_quantiles,` |
| price | main.py | 41 | `plot_price_duration_curve,` |
| price | main.py | 94 | `results_prices, results_utilization = get_results(` |
| price | main.py | 97 | `logger.info("Results: \n%s", results_prices.describe())` |
| price | main.py | 100 | `# Estimate quarter-hourly intraday prices from ParFuM day-ahead prices` |
| price | main.py | 101 | `if config_model["estimate_intraday_prices"]:` |
| price | main.py | 102 | `results_prices_file = os.path.join(` |
| price | main.py | 103 | `output_directory, f"results_prices_{config_model['case_name']}.xlsx"` |
| price | main.py | 105 | `results_prices_datetimes = (` |
| price | main.py | 106 | `pd.to_datetime(results_prices["datetimes"], utc=True)` |
| price | main.py | 107 | `if "datetimes" in results_prices.columns` |
| price | main.py | 108 | `else pd.to_datetime(results_prices.index, utc=True)` |
| price | main.py | 110 | `results_prices_years = sorted(` |
| price | main.py | 111 | `results_prices_datetimes.year` |
| price | main.py | 117 | `for target_year in results_prices_years:` |
| price | main.py | 124 | `"Estimate intraday prices for %s using ParFuM prices from %s and training years %s-%s",` |
| price | main.py | 126 | `results_prices_file,` |
| price | main.py | 130 | `estimate_intraday_prices(` |
| price | main.py | 132 | `price_path=results_prices_file,` |
| price | main.py | 139 | `price_column=config_model["case_name"],` |
| price | main.py | 142 | `logger.info("Skipping intraday price estimation because estimate_intraday_prices=false.")` |
| price | main.py | 144 | `# Load DA prices for comparison (only if simulation dates overlap with available data)` |
| price | main.py | 145 | `da_prices_file = os.path.join("input_data", "input_da_prices_2019_2025.csv")` |
| price | main.py | 146 | `da_prices_raw = pd.read_csv(da_prices_file, parse_dates=["DateTime"])` |
| price | main.py | 147 | `da_prices_raw.set_index("DateTime", inplace=True)` |
| price | main.py | 151 | `da_start = da_prices_raw.index.min()` |
| price | main.py | 152 | `da_end = da_prices_raw.index.max()` |
| price | main.py | 159 | `da_prices = da_prices_raw.loc[overlap_start:overlap_end, ["DE_LU"]].copy()` |
| price | main.py | 160 | `da_prices.index = da_prices.index.tz_localize(None)` |
| price | main.py | 162 | `# Align simulated prices to the same overlapping period` |
| price | main.py | 163 | `sim_prices = results_prices.copy()` |
| price | main.py | 164 | `sim_prices.index = pd.to_datetime(sim_prices.index)` |
| price | main.py | 165 | `if sim_prices.index.tz is not None:` |
| price | main.py | 166 | `sim_prices.index = sim_prices.index.tz_localize(None)` |
| price | main.py | 167 | `sim_overlap = sim_prices.loc[` |
| price | main.py | 168 | `da_prices.index.min():da_prices.index.max(), config_model["case_name"]` |
| price | main.py | 170 | `da_prices[config_model["case_name"]] = sim_overlap.values` |
| price | main.py | 176 | `plot_hourly_mean(da_prices, config_model["case_name"], output_directory)` |
| price | main.py | 180 | `da_prices, REFERENCE, config_model["case_name"], output_directory` |
| price | main.py | 184 | `da_prices, config_model["case_name"], REFERENCE, output_directory, grouped_df` |
| price | main.py | 187 | `da_prices, config_model["case_name"], REFERENCE, output_directory, grouped_df` |
| price | main.py | 189 | `plot_annual_prices_with_quantiles(` |
| price | main.py | 190 | `da_prices, config_model["case_name"], REFERENCE, output_directory, eval_stats_ext` |
| price | main.py | 192 | `plot_price_duration_curve(` |
| price | main.py | 193 | `da_prices, REFERENCE, config_model["case_name"], output_directory` |
| price | main.py | 197 | `"Simulation period (%s to %s) does not overlap with available DA prices (%s to %s). "` |
| price | main.py | 198 | `"Skipping price comparison.",` |
| price | main.py | 202 | `if config_model["estimate_intraday_prices"]:` |
| price | main.py | 204 | `for target_year in results_prices_years if "results_prices_years" in locals() else []:` |
| price | main.py | 212 | `required_cols = {"id1_price_actual", "id1_price_median"}` |
| price | main.py | 220 | `intraday_df = intraday_df[["DateTime", "id1_price_actual", "id1_price_median"]].copy()` |
| price | main.py | 221 | `intraday_df.dropna(subset=["id1_price_actual", "id1_price_median"], inplace=True)` |
| price | main.py | 231 | `intraday_reference = "id1_price_actual"` |
| price | main.py | 232 | `intraday_case = "id1_price_median"` |
| price | main.py | 233 | `intraday_summary = f"summary_intraday_prices_{config_model['case_name']}.xlsx"` |
| price | main.py | 259 | `plot_annual_prices_with_quantiles(` |
| price | main.py | 266 | `title="Annual Intraday Price Trend with 10% and 90% Quantiles",` |
| price | main.py | 268 | `plot_price_duration_curve(` |
| price | main.py | 274 | `title="Intraday Price Duration Curve",` |
| price | main.py | 278 | `"Skipping intraday comparison because no overlapping modeled and actual intraday prices were found."` |
| price | parfum_config.yaml | 21 | `estimate_intraday_prices: true` |
| price | README.md | 163 | `In each time step, the electricity demand marketed at the spot market is reduced by $y_{pl,t}^{CHP \ MR}$ and $y_{pl,t}^{Non-CHP \ MR}$. That is, ParFuM calculates the demand that determines the price as:` |
| price | README.md | 176 | `Interestingly, this model can be also used inversely, meaning that based on prices, this model can calculate the load. This can be done after having executed a regular run. To do so, the following steps are necessary:` |
| price | README.md | 178 | `- The input folder must include the ```results_prices_case_name.xlsx```` |
| price | README.md | 181 | `- In the get_demand function, the SWITCH_INVERSE option must be set to True. The correct results_prices file must be linked in the get_demand function` |
| price | functions\analyze_results.py | 56 | `excel_file = os.path.join(output_directory, f"summary_prices_{case_name}.xlsx")` |
| price | functions\analyze_results.py | 116 | `summary_filename = f"summary_prices_{case_name}.xlsx"` |
| price | functions\analyze_results.py | 170 | `logger.info("Plot hourly prices by quarter for weekdays")` |
| price | functions\analyze_results.py | 182 | `plt.ylabel("Mean Price [€/MWh]")` |
| price | functions\analyze_results.py | 183 | `plt.title(f"Hourly Prices – Weekdays – Q{q}")` |
| price | functions\analyze_results.py | 198 | `logger.info("Plot hourly prices by quarter for weekends")` |
| price | functions\analyze_results.py | 210 | `plt.ylabel("Mean Price [€/MWh]")` |
| price | functions\analyze_results.py | 211 | `plt.title(f"Hourly Prices – Weekends – Q{q}")` |
| price | functions\analyze_results.py | 223 | `def plot_annual_prices_with_quantiles(` |
| price | functions\analyze_results.py | 230 | `title="Annual Price Trend with 10% and 90% Quantiles",` |
| price | functions\analyze_results.py | 232 | `logger.info("Plot annual price trend with quantiles")` |
| price | functions\analyze_results.py | 258 | `plt.ylabel("Daily Mean Price [€/MWh]")` |
| price | functions\analyze_results.py | 265 | `plot_dir, f"{plot_prefix}annual_prices_quantiles_{case_name}.png"` |
| price | functions\analyze_results.py | 271 | `def plot_price_duration_curve(` |
| price | functions\analyze_results.py | 277 | `title="Price Duration Curve",` |
| price | functions\analyze_results.py | 279 | `logger.info("Plot price duration curve for %s vs. %s", reference, case_name)` |
| price | functions\analyze_results.py | 291 | `plt.ylabel("Price [€/MWh]")` |
| price | functions\analyze_results.py | 298 | `plot_dir, f"{plot_prefix}price_duration_curve_{case_name}.png"` |
| price | functions\analyze_results.py | 305 | `logger.info("Plot hourly mean prices for %s", case_name)` |
| price | functions\analyze_results.py | 320 | `plt.ylabel("Mean Day-Ahead Price [€/MWh]")` |
| price | functions\analyze_results.py | 321 | `plt.title("Hourly Mean Day-Ahead Price")` |
| price | functions\analyze_results.py | 326 | `plot_path = os.path.join(plot_dir, f"hourly_mean_price_{case_name}.png")  # <— Jetzt im "plots" Ordner` |
| price | functions\analyze_results.py | 339 | `# ====== Prices ======` |
| price | functions\analyze_results.py | 340 | `res_prices = pd.DataFrame({` |
| price | functions\analyze_results.py | 343 | `config_model["case_name"]: parfum_output.prices.reshape(len(parfum_output.dates)),` |
| price | functions\analyze_results.py | 346 | `excel_file = os.path.join(output_directory, f"summary_prices_{config_model['case_name']}.xlsx")` |
| price | functions\analyze_results.py | 347 | `save_statistics(res_prices, excel_file)` |
| price | functions\analyze_results.py | 349 | `res_prices["datetimes"] = pd.to_datetime(res_prices["datetimes"]).dt.strftime("%Y-%m-%d %H:%M:%S")` |
| price | functions\analyze_results.py | 350 | `res_prices.set_index("datetimes", inplace=True)` |
| price | functions\analyze_results.py | 351 | `res_prices.to_excel(os.path.join(output_directory, f"results_prices_{config_model['case_name']}.xlsx"))` |
| price | functions\analyze_results.py | 365 | `return res_prices, res_utilization` |
| price | functions\get_input.py | 34 | `get_Co2Price(config_model, credentials, datetimes):` |
| residual demand | README.md | 167 | `timestep_parameters.demand          # Residual demand` |
| residual demand | README.md | 170 | `+ (-negative_caps_per_szenario.T)   # Correct for negative residual demand` |
| residual demand | functions\get_input.py | 672 | `Positive values mean net generation and should reduce residual demand.` |
| residual demand | functions\get_input.py | 673 | `Negative values mean net consumption and should increase residual demand.` |
| demand | main.py | 62 | `timestep_details_demand_step=0,` |
| demand | parfum_config.yaml | 17 | `demand_steps: None` |
| demand | parfum_config_template.yaml | 17 | `demand_steps: None` |
| demand | README.md | 69 | `Using the script must_run.py, a quantile regression is performed based on heating degree days and cooling degree days for each combination of countries and production technologies. The goal of this regression is in particular to capture the` |
| demand | README.md | 94 | `and implemented in the function  ```parfum.correct_capacities_and_demand```` |
| demand | README.md | 143 | `The mustrun offset has to be added to demand later on` |
| demand | README.md | 144 | `- **Must-run offset** (= MW/h to adjust demand for)` |
| demand | README.md | 163 | `In each time step, the electricity demand marketed at the spot market is reduced by $y_{pl,t}^{CHP \ MR}$ and $y_{pl,t}^{Non-CHP \ MR}$. That is, ParFuM calculates the demand that determines the price as:` |
| demand | README.md | 166 | `demand_corrected = (` |
| demand | README.md | 167 | `timestep_parameters.demand          # Residual demand` |
| demand | README.md | 170 | `+ (-negative_caps_per_szenario.T)   # Correct for negative residual demand` |
| demand | README.md | 181 | `- In the get_demand function, the SWITCH_INVERSE option must be set to True. The correct results_prices file must be linked in the get_demand function` |
| demand | functions\analyze_results.py | 342 | `"load_forecast": parfum_input.demand.values.reshape(-1),` |
| demand | functions\get_input.py | 36 | `get_Demand(config_model, credentials):` |
| demand | functions\get_input.py | 44 | `get_TradeBalance(config_model, credentials, pf_demand, pf_fuel_costs, pf_co2_price, avail_abs, datetimes):` |
| demand | functions\get_input.py | 129 | `demand=inputs.Demand(values=np.array(0), datetimes=[]),` |
| demand | functions\get_input.py | 144 | `pf_demand = get_Demand(config_model)` |
| demand | functions\get_input.py | 145 | `datetimes = pf_demand.datetimes` |
| demand | functions\get_input.py | 168 | `pf_demand,` |
| demand | functions\get_input.py | 182 | `demand=pf_demand,` |
| demand | functions\get_input.py | 393 | `def get_Demand(config_model):` |
| demand | functions\get_input.py | 394 | `csv_file = os.path.join("input_data", "input_demand_2019_2030.csv")` |
| demand | functions\get_input.py | 403 | `demand = df.loc[` |
| demand | functions\get_input.py | 404 | `(df.index >= date_start) & (df.index <= date_end), "Demand_MW_dayahead"` |
| demand | functions\get_input.py | 408 | `if demand.isna().any():` |
| demand | functions\get_input.py | 410 | `demand = demand.interpolate()` |
| demand | functions\get_input.py | 412 | `logger.info("Load forecast: %d hourly values", len(demand))` |
| demand | functions\get_input.py | 413 | `logger.info("Load forecast: \n%s", demand.describe())` |
| demand | functions\get_input.py | 418 | `for dt in demand.index.values` |
| demand | functions\get_input.py | 420 | `values = demand.to_numpy()` |
| demand | functions\get_input.py | 422 | `pf_demand = inputs.Demand(` |
| demand | functions\get_input.py | 426 | `return pf_demand` |
| demand | functions\get_input.py | 672 | `Positive values mean net generation and should reduce residual demand.` |
| demand | functions\get_input.py | 673 | `Negative values mean net consumption and should increase residual demand.` |
| demand | functions\get_input.py | 729 | `pf_demand,` |
| demand | functions\get_input.py | 763 | `demand_values = np.asarray(pf_demand.values).reshape(-1)` |
| demand | functions\get_input.py | 765 | `if len(demand_values) != len(net_imports):` |
| demand | functions\get_input.py | 767 | `"Trade balance plausibility check skipped because demand and trade lengths differ: %s vs %s",` |
| demand | functions\get_input.py | 768 | `len(demand_values),` |
| demand | functions\get_input.py | 773 | `import_exceeds_demand = positive_imports & (net_imports.values > demand_values)` |
| demand | functions\get_input.py | 775 | `if import_exceeds_demand.any():` |
| demand | functions\get_input.py | 776 | `excess_mw = net_imports.values[import_exceeds_demand] - demand_values[import_exceeds_demand]` |
| demand | functions\get_input.py | 778 | `flagged_datetimes = net_imports.index[import_exceeds_demand]` |
| demand | functions\get_input.py | 780 | `worst_import = net_imports.values[import_exceeds_demand][worst_idx]` |
| demand | functions\get_input.py | 781 | `worst_demand = demand_values[import_exceeds_demand][worst_idx]` |
| demand | functions\get_input.py | 784 | `"Trade balance plausibility: %d hours with net imports above demand. "` |
| demand | functions\get_input.py | 785 | `"Worst case at %s: import=%.2f MW, demand=%.2f MW, exceedance=%.2f MW. "` |
| demand | functions\get_input.py | 786 | `"Values are not clipped here; ParFuM will later cap negative corrected demand near zero.",` |
| demand | functions\get_input.py | 787 | `int(import_exceeds_demand.sum()),` |
| demand | functions\get_input.py | 790 | `float(worst_demand),` |
| demand | functions\get_input.py | 795 | `"Trade balance plausibility: no hours with net imports above demand."` |
| demand | input_prep\README.md | 100 | `- #TODO Reevaluate use as availability rather than actual generation (subtract from demand at some point)` |
| demand | intraday\intraday_modelling.py | 13 | `3. Use hourly day-ahead prices plus exogenous demand / renewable forecast` |
| demand | intraday\intraday_modelling.py | 32 | `- Hourly day-ahead demand:` |
| demand | intraday\intraday_modelling.py | 33 | ```input_data/input_demand_2019_2030.csv``` |
| demand | intraday\intraday_modelling.py | 47 | `- Demand and RES predictors for the target year still come from the input files` |
| demand | intraday\intraday_modelling.py | 104 | `The explanatory variables from demand / RES / ParFuM are hourly, but the target` |
| demand | intraday\intraday_modelling.py | 219 | `- Demand and RES drivers are still exogenous.` |
| demand | intraday\intraday_modelling.py | 223 | `are built around German ID1 and German demand / RES series.` |
| demand | intraday\intraday_modelling.py | 257 | `DEFAULT_DEMAND = ROOT / "input_data" / "input_demand_2019_2030.csv"` |
| demand | intraday\intraday_modelling.py | 395 | `def load_demand_features(path: Path) -> pd.DataFrame:` |
| demand | intraday\intraday_modelling.py | 398 | `out = df[["Demand_MW_dayahead"]].rename(columns={"Demand_MW_dayahead": "load_da_mw"})` |
| demand | intraday\intraday_modelling.py | 426 | `demand_path: Path,` |
| demand | intraday\intraday_modelling.py | 429 | `covariates = load_demand_features(demand_path).join(` |
| demand | intraday\intraday_modelling.py | 459 | `demand_path: Path,` |
| demand | intraday\intraday_modelling.py | 471 | `covariates_hourly = assemble_hourly_covariates(da_history, demand_path, res_path)` |
| demand | intraday\intraday_modelling.py | 549 | `demand_path: Path,` |
| demand | intraday\intraday_modelling.py | 554 | `covariates_hourly = assemble_hourly_covariates(hourly_prices, demand_path, res_path)` |
| demand | intraday\intraday_modelling.py | 660 | `demand_path: Path = DEFAULT_DEMAND,` |
| demand | intraday\intraday_modelling.py | 667 | `demand_path = Path(demand_path)` |
| demand | intraday\intraday_modelling.py | 686 | `demand_path=demand_path,` |
| demand | intraday\intraday_modelling.py | 695 | `demand_path=demand_path,` |
| demand | parfum\config.py | 31 | `"demand_steps": None,` |
| demand | parfum\config.py | 149 | `"config_demand_steps": config_model["demand_steps"],` |
| demand | parfum\inputs.py | 300 | `class Demand(DatedParameter):` |
| demand | parfum\inputs.py | 301 | `"""Electricity demand per timestep"""` |
| demand | parfum\inputs.py | 410 | `Demand` |
| demand | parfum\inputs.py | 422 | `Demand` |
| demand | parfum\inputs.py | 433 | `demand: Demand` |
| demand | parfum\parfum.py | 44 | `demand: np.array` |
| demand | parfum\parfum.py | 69 | `price_demand: pd.Series` |
| demand | parfum\parfum.py | 109 | `timestep_details_demand_step: int = 0` |
| demand | parfum\parfum.py | 150 | `demand_steps=None,` |
| demand | parfum\parfum.py | 172 | `datetimes, demand = interpolate_inputs(` |
| demand | parfum\parfum.py | 178 | `if demand_steps is None:` |
| demand | parfum\parfum.py | 179 | `demand_steps = np.array([0])` |
| demand | parfum\parfum.py | 198 | `demand, 0, draw_subset, input_data` |
| demand | parfum\parfum.py | 210 | `num_dimensions = demand.shape[1]` |
| demand | parfum\parfum.py | 247 | `get_sorted_plant_timestep_parameters(demand, idx, draw_subset, input_data)` |

## TODO

- Identify the ParFUM market-clearing entry point.
- Identify how gas generation can be overridden without modifying ParFUM inputs in place.
- Run baseline and perturbed price simulations in a controlled temporary output location.
- Compute `rho_t = -(P_perturbed - P_base) / perturbation_mw`.
