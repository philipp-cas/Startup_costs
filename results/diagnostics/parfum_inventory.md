# ParFUM Inventory

Generated read-only. No ParFUM files are modified or executed.

## Possible Input Mappings

| target | likely_file_or_term | status |
| --- | --- | --- |
| day-ahead prices | input_data/input_da_prices_2019_2025.csv | used by current baseline as observed price input |
| gas generation | historical_data_generation_by_production_type_2019_2025.xlsx | used by current baseline as aggregate observed gas generation |
| gas available capacity | historical_thermal_avail_DE_2019_2025.csv and input_installed_capacity_2019_2030.csv | used by current baseline as availability factor times installed capacity |
| fuel and CO2 costs | input_fuel_costs_2019_2030.csv and input_co2_prices_2019_2030.csv | used by current baseline to derive gas_mc |
| market-clearing / price formation | search code references for merit order, price, ParfumInput | TODO for fixed-point coupling |

## Candidate Data Files

| relative_path | suffix | size_mb | mentions_gas | mentions_price | mentions_availability | mentions_generation |
| --- | --- | --- | --- | --- | --- | --- |
| database\2023-ExAnteInformationAvailableCapacityPower-de-20231231100206.csv | .csv | 0.488287 | False | True | True | False |
| database\20250326_FeVEA_EU_2023_ts_pt_av_rel.csv | .csv | 3.582916 | False | True | False | False |
| database\20250422_FeVEA_EU_2023_ts_pt_av_rel.csv | .csv | 6.183866 | False | True | False | False |
| database\chp_must_run_production.csv | .csv | 2.281095 | False | True | False | False |
| database\chp_must_run_production_DE.csv | .csv | 4.652547 | False | True | False | False |
| database\chp_must_run_production_backup.csv | .csv | 2.242332 | False | True | False | False |
| database\historical_thermal_avail_DE_2019_2025.csv | .csv | 5.320635 | False | True | True | False |
| database\worldcities.csv | .csv | 4.581116 | False | True | False | False |
| input_data\260415_test_25\avail_share_fix_suggestions_260415_test_25_2023_2025.csv | .csv | 0.001686 | False | True | True | False |
| input_data\260415_test_25\avail_share_fix_suggestions_260415_test_25_2025.csv | .csv | 0.001519 | False | True | True | False |
| input_data\260420_test_25\avail_share_fix_suggestions_260420_test_25_2023_2025.csv | .csv | 0.002151 | False | True | True | False |
| input_data\hydro_pumped_storage_regression_coefficients.csv | .csv | 0.004755 | False | True | False | False |
| input_data\input_chp_must_run_2021_2030.csv | .csv | 23.240222 | False | True | False | False |
| input_data\input_co2_prices_2019_2030.csv | .csv | 4.534788 | False | True | False | False |
| input_data\input_da_prices_2019_2025.csv | .csv | 1.96141 | False | True | False | False |
| input_data\input_demand_2019_2030.csv | .csv | 8.09649 | False | True | False | False |
| input_data\input_fuel_costs_2019_2030.csv | .csv | 7.89705 | False | True | False | False |
| input_data\input_hps_2019_2030.csv | .csv | 16.801382 | False | True | False | False |
| input_data\input_id1_2019_2025.csv | .csv | 5.196246 | False | True | False | False |
| input_data\input_installed_capacity_2019_2030.csv | .csv | 0.025806 | False | True | True | False |
| input_data\input_must_run_2019_2030.csv | .csv | 10.938695 | False | True | False | False |
| input_data\input_temperature_2019_2030.csv | .csv | 10.126256 | False | True | False | False |
| input_data\input_thermal_availability_2019_2030.csv | .csv | 8.945546 | False | True | True | False |
| input_data\input_thermal_availability_2021_2030.csv | .csv | 7.322515 | False | True | True | False |
| input_data\input_thermal_availability_annual_factors_2019_2030.csv | .csv | 0.002306 | False | True | True | False |
| input_data\input_thermal_availability_annual_mw_adjustments_2019_2030.csv | .csv | 0.002397 | False | True | True | False |
| input_data\input_trade_2019_2030.csv | .csv | 4.189209 | False | True | False | False |
| input_data\must_run_generation_2019_2030.csv | .csv | 34.453122 | False | True | False | True |
| input_data\must_run_regression_coefficients.csv | .csv | 0.012986 | False | True | False | False |
| input_data\trade_balance_regression_coefficients.csv | .csv | 0.009379 | False | True | False | False |
| input_prep\future_data\future_data_co2_prices_2026_2030.csv | .csv | 1.840644 | False | True | False | False |
| input_prep\future_data\future_data_fuel_prices_2026_2030.csv | .csv | 2.27889 | False | True | False | False |
| input_prep\future_data\future_data_installed_capacity_2026_2030.csv | .csv | 0.011809 | False | True | True | False |
| input_prep\future_data\future_data_load_2026_2030.csv | .csv | 4.145839 | False | True | False | False |
| input_prep\future_data\future_data_temperature_2026_2030.csv | .csv | 4.224861 | False | True | False | False |
| input_prep\future_data\future_data_thermal_availability_2026_2030.csv | .csv | 3.595667 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2019-ExAnteInformationAvailableCapacityPower-de-20191231090047.csv | .csv | 0.480213 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2020-ExAnteInformationAvailableCapacityPower-de-20201231090242.csv | .csv | 0.458124 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2021-ExAnteInformationAvailableCapacityPower-de-20211231090851.csv | .csv | 0.511248 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2022-ExAnteInformationAvailableCapacityPower-de-20221230100241.csv | .csv | 0.512935 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2023-ExAnteInformationAvailableCapacityPower-de-20231231100206.csv | .csv | 0.488287 | False | True | True | False |
| input_prep\historical_data\EEX_Available_Capacity\2024-ExAnteInformationAvailableCapacityPower-de-20240809080212.csv | .csv | 0.482734 | False | True | True | False |
| input_prep\historical_data\historical_data_co2_prices_2019_2025.csv | .csv | 2.69418 | False | True | False | False |
| input_prep\historical_data\historical_data_fuel_prices_2019_2025.csv | .csv | 5.654106 | False | True | False | False |
| input_prep\historical_data\historical_data_installed_capacity_2019_2025.csv | .csv | 0.014395 | False | True | True | False |
| input_prep\historical_data\historical_data_load_2019_2025.csv | .csv | 4.040287 | False | True | False | False |
| input_prep\historical_data\historical_data_temperature_2019_2025.csv | .csv | 5.90145 | False | True | False | False |
| input_prep\historical_data\historical_hydro_data_2019_2025.csv | .csv | 12.379612 | False | True | False | False |
| input_prep\historical_data\historical_id1_data_2019_2025.csv | .csv | 5.196246 | False | True | False | False |
| output_analysis\thermal_availability_validation\Fossil_Brown_coal_Lignite_comparison.csv | .csv | 7.470088 | False | True | True | False |
| output_analysis\thermal_availability_validation\Fossil_Gas_DE_LU_availability_mw_adjustment_2025.csv | .csv | 0.690074 | True | True | True | False |
| output_analysis\thermal_availability_validation\Fossil_Gas_DE_LU_availability_scaling_2025.csv | .csv | 0.693785 | True | True | True | False |
| output_analysis\thermal_availability_validation\Fossil_Gas_comparison.csv | .csv | 7.54986 | True | True | True | False |
| output_analysis\thermal_availability_validation\Fossil_Hard_coal_comparison.csv | .csv | 7.496609 | False | True | True | False |
| output_analysis\thermal_availability_validation\Nuclear_comparison.csv | .csv | 3.941885 | False | True | True | False |
| output_analysis\thermal_availability_validation\thermal_availability_mw_adjustment_summary.csv | .csv | 0.002397 | False | True | True | False |
| output_analysis\thermal_availability_validation\thermal_availability_scaling_summary.csv | .csv | 0.002306 | False | True | True | False |
| output_analysis\thermal_availability_validation\thermal_availability_validation_summary.csv | .csv | 0.001319 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist\Fossil_Brown_coal_Lignite_comparison.csv | .csv | 7.470088 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist\Fossil_Gas_comparison.csv | .csv | 7.54986 | True | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist\Fossil_Hard_coal_comparison.csv | .csv | 7.496609 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist\Nuclear_comparison.csv | .csv | 3.941885 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist\thermal_availability_validation_summary.csv | .csv | 0.001319 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist_fullaxis\Fossil_Brown_coal_Lignite_comparison.csv | .csv | 7.470088 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist_fullaxis\Fossil_Gas_comparison.csv | .csv | 7.54986 | True | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist_fullaxis\Fossil_Hard_coal_comparison.csv | .csv | 7.496609 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist_fullaxis\Nuclear_comparison.csv | .csv | 3.941885 | False | True | True | False |
| output_analysis\thermal_availability_validation_20260416_hist_fullaxis\thermal_availability_validation_summary.csv | .csv | 0.001319 | False | True | True | False |
| output_data\20260416_hist_DE_2019_2025_ts_pt_av_rel.csv | .csv | 5.320635 | False | True | False | False |
| output_data\20260416_hist_DE_LU_2019_2025\20260416_hist_DE_LU_2019_2025_ts_ins.csv | .csv | 3.191056 | False | True | False | False |
| output_data\20260416_hist_DE_LU_2019_2025\20260416_hist_DE_LU_2019_2025_ts_pt_av_abs.csv | .csv | 5.232091 | False | True | False | False |
| output_data\20260416_hist_DE_LU_2019_2025\20260416_hist_DE_LU_2019_2025_ts_pt_av_rel.csv | .csv | 5.320603 | False | True | False | False |
| output_data\20260416_hist_DE_LU_2019_2025\20260416_hist_DE_LU_2019_2025_ts_pt_gen_units.csv | .csv | 1.534264 | False | True | False | True |
| output_data\20260416_smoke\20260416_test_DE_2024_smoke_ts_pt_av_rel.csv | .csv | 0.588329 | False | True | False | False |
| output_data\20260416_smoke\20260416_test_DE_LU_2024_smoke\20260416_test_DE_LU_2024_smoke_ts_ins.csv | .csv | 0.439264 | False | True | False | False |
| output_data\20260416_smoke\20260416_test_DE_LU_2024_smoke\20260416_test_DE_LU_2024_smoke_ts_pt_av_abs.csv | .csv | 0.531966 | False | True | False | False |
| output_data\20260416_smoke\20260416_test_DE_LU_2024_smoke\20260416_test_DE_LU_2024_smoke_ts_pt_av_rel.csv | .csv | 0.588297 | False | True | False | False |
| output_data\20260416_smoke\20260416_test_DE_LU_2024_smoke\20260416_test_DE_LU_2024_smoke_ts_pt_gen_units.csv | .csv | 0.219664 | False | True | False | True |
| output_data\260205_test\run_specs_260205_test.csv | .csv | 0.000481 | False | True | False | False |
| output_data\260415_test_25\intraday_id1_260415_test_25_2025_smoke.csv | .csv | 14.14803 | False | True | False | False |
| output_data\260415_test_25\run_specs_260415_test_25.csv | .csv | 0.000496 | False | True | False | False |
| output_data\260420_test_25\intraday_id1_260420_test_25_2025.csv | .csv | 27.24678 | False | True | False | False |
| output_data\260420_test_25\run_specs_260420_test_25.csv | .csv | 0.00078 | False | True | False | False |
| output_data\avail_check_compat.csv | .csv | 7.281457 | False | True | True | False |
| output_data\avail_check_fixed_shares.csv | .csv | 0.001598 | False | True | True | False |
| output_data\avail_check_full.csv | .csv | 8.893189 | False | True | True | False |
| output_data\avail_check_future.csv | .csv | 3.577795 | False | True | True | False |
| output_data\intraday_id1_smoke_2025.csv | .csv | 19.931558 | False | True | False | False |
| output_data\tmp_future_availability_2026_2030.csv | .csv | 3.577795 | False | True | True | False |
| output_data\tmp_future_availability_2026_2030_v2.csv | .csv | 3.577795 | False | True | True | False |
| output_data\tmp_future_availability_pkg.csv | .csv | 3.577795 | False | True | True | False |
| output_data\tmp_input_thermal_availability_2019_2030.csv | .csv | 8.893189 | False | True | True | False |
| output_data\tmp_input_thermal_availability_2019_2030_v2.csv | .csv | 8.893189 | False | True | True | False |
| output_data\tmp_input_thermal_availability_2021_2030.csv | .csv | 7.281457 | False | True | True | False |
| output_data\tmp_input_thermal_availability_2021_2030_v2.csv | .csv | 7.281457 | False | True | True | False |
| output_data\tmp_input_thermal_availability_pkg.csv | .csv | 8.893189 | False | True | True | False |
| output_data\tmp_input_thermal_availability_pkg_compat.csv | .csv | 7.281457 | False | True | True | False |
| ChangeLog.xlsx | .xlsx | 0.21811 | False | False | False | False |
| database\20250326_available_capacity_2023_ENTSOE_ADDINFO.xlsx | .xlsx | 1.135686 | False | True | True | False |
| database\250604_EU_new_hps_fit_avail_hps_fit.xlsx | .xlsx | 0.008724 | False | True | True | False |
| database\CWE_2023\combined_avail_cap.xlsx | .xlsx | 0.039722 | False | True | True | False |
| database\CWE_2023\input_data_CWE_2023.xlsx | .xlsx | 3.036683 | False | True | False | False |
| database\CWE_2023\power_plants_CWE_2023.xlsx | .xlsx | 0.009485 | False | True | False | False |
| database\DE_LU_2023\input_data_DE_LU_2023.xlsx | .xlsx | 1.547768 | False | True | False | False |
| database\DE_LU_2023\power_plants_DE_LU_2023.xlsx | .xlsx | 0.00944 | False | True | False | False |
| database\da_prices_2023.xlsx | .xlsx | 0.433976 | False | True | False | False |
| database\power_plants_250430_EU_2023_newAv.xlsx | .xlsx | 0.018754 | False | True | False | False |
| database\power_plants_template.xlsx | .xlsx | 0.010847 | False | True | False | False |
| database\scenario_EU2023.xlsx | .xlsx | 1.205592 | False | True | False | False |
| input_data\260205_test\power_plants_260205_test.xlsx | .xlsx | 0.012863 | False | True | False | False |
| input_data\260415_test_25\power_plants_260415_test_25.xlsx | .xlsx | 0.008187 | False | True | False | False |
| input_data\260420_test_25\power_plants_260420_test_25.xlsx | .xlsx | 0.008241 | False | True | False | False |
| input_data\input_installed_cap_res_2019_2030.xlsx | .xlsx | 0.037855 | False | True | False | False |
| input_data\input_res_generation_2019_2030.xlsx | .xlsx | 14.250414 | False | True | False | True |
| input_prep\future_data\input_installed_cap_res_2019_2030.xlsx | .xlsx | 0.037855 | False | True | False | False |
| input_prep\historical_data\historical_data_generation_by_production_type_2019_2025.xlsx | .xlsx | 33.432466 | False | True | False | True |
| input_prep\historical_data\historical_data_net_import_2019_2025.xlsx | .xlsx | 19.400665 | False | True | False | False |
| input_prep\historical_data\input_installed_cap_res_2019_2030.xlsx | .xlsx | 0.037855 | False | True | False | False |
| intraday\intraday_outages_15min_DE_2023.xlsx | .xlsx | 0.387248 | False | True | True | False |
| output_data\20260416_hist_DE_LU_2019_2025\20260416_hist_DE_LU_2019_2025_stats_units.xlsx | .xlsx | 0.005834 | False | True | False | False |
| output_data\20260416_smoke\20260416_test_DE_LU_2024_smoke\20260416_test_DE_LU_2024_smoke_stats_units.xlsx | .xlsx | 0.005796 | False | True | False | False |
| output_data\260205_test\results_prices_260205_test.xlsx | .xlsx | 0.291727 | False | True | False | False |
| output_data\260205_test\results_utilization_260205_test.xlsx | .xlsx | 1.178248 | False | True | False | False |
| output_data\260205_test\summary_prices_260205_test.xlsx | .xlsx | 0.029975 | False | True | False | False |
| output_data\260205_test\summary_utilization_260205_test.xlsx | .xlsx | 0.064363 | False | True | False | False |
| output_data\260205_test\timestep_details_260205_test.xlsx | .xlsx | 0.012017 | False | True | False | False |
| output_data\260415_test_25\results_prices_260415_test_25.xlsx | .xlsx | 0.289214 | False | True | False | False |
| output_data\260415_test_25\results_utilization_260415_test_25.xlsx | .xlsx | 1.096505 | False | True | False | False |
| output_data\260415_test_25\summary_prices_260415_test_25.xlsx | .xlsx | 0.026128 | False | True | False | False |
| output_data\260415_test_25\summary_utilization_260415_test_25.xlsx | .xlsx | 0.063497 | False | True | False | False |
| output_data\260415_test_25\timestep_details_260415_test_25.xlsx | .xlsx | 0.012104 | False | True | False | False |
| output_data\260415_test_25\timestep_details_hps_smoke.xlsx | .xlsx | 0.012125 | False | True | False | False |
| output_data\260420_test_25\results_prices_260420_test_25.xlsx | .xlsx | 0.294227 | False | True | False | False |
| output_data\260420_test_25\results_utilization_260420_test_25.xlsx | .xlsx | 1.170024 | False | True | False | False |
| output_data\260420_test_25\summary_prices_260420_test_25.xlsx | .xlsx | 0.026107 | False | True | False | False |
| output_data\260420_test_25\summary_utilization_260420_test_25.xlsx | .xlsx | 0.067817 | False | True | False | False |
| output_data\260420_test_25\timestep_details_260420_test_25.xlsx | .xlsx | 0.012241 | False | True | False | False |

## Matched Code References

| term | relative_path | line | snippet |
| --- | --- | --- | --- |
| installed capacity | README.md | 74 | If the field chp_is_absolute is set in the power_plants list, the constant value specified there (relative to installed capacity) is used as a fixed must-run factor. Otherwise, the value calculated by the regression in MW is used. |
| installed capacity | functions\get_input.py | 293 | "Replace installed capacity of %s (%s MW) with default value: %s", |
| installed capacity | functions\get_input.py | 301 | "Added production type %s with default installed capacity: %s", |
| installed capacity | functions\get_input.py | 329 | logger.warning("Installed capacity of %s not in power plants", key) |
| installed capacity | functions\get_input.py | 464 | logger.warning("No installed capacity for %s, using 0 availability", pt_key) |
| installed capacity | input_prep\README.md | 17 | - `availability/fixed_availability_shares.py` – estimate `avail_share_fix` for fixed-availability technologies from historical output divided by installed capacity |
| installed capacity | input_prep\README.md | 80 | 1. Load historical generation and installed capacity |
| installed capacity | output_analysis\validate_thermal_availability.py | 8 | - relative: availability vs realized output / installed capacity |
| installed capacity | output_analysis\validate_thermal_availability.py | 404 | label="Realized Output / Installed Capacity", |
| installed capacity | parfum\inputs.py | 190 | """Installed Capacity of production types""" |
| installed capacity | input_prep\availability\annual_thermal_availability_scaling.py | 501 | ax.set_ylabel("Share of installed capacity") |
| installed capacity | input_prep\availability\fixed_availability_shares.py | 125 | "installed capacity for one case-specific power_plants workbook." |
| installed capacity | input_prep\availability\fixed_availability_shares.py | 238 | """Load installed capacity and align it to the generation index.""" |
| installed capacity | input_prep\availability\fixed_availability_shares.py | 239 | require_input_file(path, "installed capacity CSV") |
| installed capacity | input_prep\availability\fixed_availability_shares.py | 444 | logger.info("Loading installed capacity for %s-%s", args.start_year, args.end_year) |
| installed capacity | input_prep\availability\thermal_availability.py | 81 | - ``*_ts_ins.csv``         installed capacity in MW |
| installed capacity | input_prep\availability\thermal_availability.py | 868 | - subtract unavailable MW from installed capacity |
| installed capacity | input_prep\future_data\future_installed_capacity_generator.py | 194 | logger.info("Saved future installed capacity to %s", FUTURE_CSV) |
| installed capacity | input_prep\future_data\future_installed_capacity_generator.py | 200 | logger.info("Saved combined installed capacity to %s", OUTPUT_CSV) |
| installed capacity | input_prep\future_data\future_installed_capacity_generator.py | 202 | print("\nFuture installed capacity generator summary") |
| installed capacity | input_prep\historical_data\historical_installed_capacity_fetcher.py | 299 | print("\nHistorical installed capacity fetcher summary") |
| available capacity | README.md | 85 | In ParFuM, **two separate options** are implemented to account for **CHP must-run** and **Non-CHP must-run** generation, which reduces the available capacity included in the merit order. |
| available capacity | README.md | 87 | In each time step, the available capacity per production type to be included in the merit-order is calculated depending on: |
| available capacity | README.md | 89 | 1. Technically available capacity |
| available capacity | README.md | 128 | - ```chp_mustrun_corrected_capacities```: Technically available capacity - inflexible CHP must-run capacity |
| available capacity | functions\get_input.py | 26 | Fixed share of available capacity used, if avail_is_fix is True |
| available capacity | input_prep\README.md | 36 | - Aim: Historical time series of relative available capacity per production type and map code |
| available capacity | input_prep\README.md | 114 | 1. Load regression fit and independent variables of scenario year, applies regression model to calc available capacity of hydro pumped storage capacities |
| available capacity | input_prep\README.md | 122 | \| `database/ts_pt_av_rel.to_csv(FILE_NAME + "_ts_pt_av_rel.csv")` \| Time series of historical available capacity per production type and map code \| |
| available capacity | output_analysis\validate_thermal_availability.py | 9 | - MW: available capacity vs realized output |
| available capacity | output_analysis\validate_thermal_availability.py | 10 | - a scatter plot: available capacity vs realized output |
| available capacity | output_analysis\validate_thermal_availability.py | 417 | label="Available Capacity (MW)", |
| available capacity | output_analysis\validate_thermal_availability.py | 446 | """Create a scatter plot of available capacity vs realized output.""" |
| available capacity | output_analysis\validate_thermal_availability.py | 464 | ax.set_xlabel("Available Capacity (MW)") |
| available capacity | output_analysis\validate_thermal_availability.py | 466 | ax.set_title(f"{technology.label}: Available Capacity vs Realized Output") |
| available capacity | parfum\parfum.py | 1074 | # Make sure the share is not bigger than the available capacity |
| available capacity | input_prep\availability\thermal_availability.py | 37 | 9. Derive available capacity for the production type as: |
| available capacity | input_prep\availability\thermal_availability.py | 80 | - ``*_ts_pt_av_abs.csv``   available capacity in MW |
| gas availability | input_prep\availability\prepare_availability_inputs.py | 183 | help="Apply an annual fixed MW deduction to the Fossil Gas availability series.", |
| generation by production type | output_analysis\extended_analysis.py | 5 | (`ut_PF`) against observed aggregated generation by production type (`ut_obs`) |
| fuel costs | functions\get_input.py | 23 | - fuel_costs_is_fix: @ get_FuelCosts -> identify if fuel costs are fixed |
| fuel costs | functions\get_input.py | 32 | Otherwise fetches fuel costs from datastream via DSEE db: |
| fuel costs | functions\get_input.py | 335 | # Load fuel costs from global CSV (already in €/MWh) |
| fuel costs | functions\get_input.py | 337 | logger.info("Fuel Costs: Load from CSV: %s", csv_file) |
| day-ahead prices | main.py | 100 | # Estimate quarter-hourly intraday prices from ParFuM day-ahead prices |
| day-ahead prices | functions\get_input.py | 353 | # Hydro Pumped Storage: use day-ahead prices as fuel cost proxy |
| day-ahead prices | intraday\intraday_modelling.py | 1 | """Estimate quarter-hourly German intraday prices from hourly day-ahead prices. |
| day-ahead prices | intraday\intraday_modelling.py | 6 | modeling the spread between intraday and day-ahead prices: |
| day-ahead prices | intraday\intraday_modelling.py | 13 | 3. Use hourly day-ahead prices plus exogenous demand / renewable forecast |
| day-ahead prices | intraday\intraday_modelling.py | 30 | - Historical hourly day-ahead prices: |
| day-ahead prices | intraday\intraday_modelling.py | 53 | post-processing step on top of the hourly day-ahead prices. |
| day-ahead prices | intraday\intraday_modelling.py | 195 | 1. ParFuM runs and produces hourly day-ahead prices. |
| day-ahead prices | intraday\intraday_modelling.py | 228 | - hourly ParFuM day-ahead prices |
| day-ahead prices | intraday\intraday_modelling.py | 761 | "Estimate quarter-hourly intraday ID1 prices from hourly day-ahead prices " |
| day-ahead prices | input_prep\historical_data\historical_da_prices_fetcher.py | 1 | """Generate historical day-ahead prices (12.1.D) for 2021-2025. |
| day-ahead prices | input_prep\historical_data\historical_da_prices_fetcher.py | 8 | 4. Exports only DE_LU day-ahead prices for 2019-01-01 through 2025-12-31. |
| day-ahead prices | input_prep\historical_data\historical_da_prices_fetcher.py | 260 | "Interpolating %s missing hourly values in day-ahead prices", missing_count |
| day-ahead prices | input_prep\historical_data\historical_da_prices_fetcher.py | 268 | "Historical day-ahead prices imported: %s hourly values from %s to %s", |
| day-ahead prices | input_prep\historical_data\historical_da_prices_fetcher.py | 285 | logger.info("Saved day-ahead prices to %s", output_file) |
| demand | main.py | 62 | timestep_details_demand_step=0, |
| demand | parfum_config.yaml | 17 | demand_steps: None |
| demand | parfum_config_template.yaml | 17 | demand_steps: None |
| demand | README.md | 69 | Using the script must_run.py, a quantile regression is performed based on heating degree days and cooling degree days for each combination of countries and production technologies. The goal of this regression is in particular to capture the |
| demand | README.md | 94 | and implemented in the function  ```parfum.correct_capacities_and_demand``` |
| demand | README.md | 143 | The mustrun offset has to be added to demand later on |
| demand | README.md | 144 | - **Must-run offset** (= MW/h to adjust demand for) |
| demand | README.md | 163 | In each time step, the electricity demand marketed at the spot market is reduced by $y_{pl,t}^{CHP \ MR}$ and $y_{pl,t}^{Non-CHP \ MR}$. That is, ParFuM calculates the demand that determines the price as: |
| demand | README.md | 166 | demand_corrected = ( |
| demand | README.md | 167 | timestep_parameters.demand          # Residual demand |
| demand | README.md | 170 | + (-negative_caps_per_szenario.T)   # Correct for negative residual demand |
| demand | README.md | 181 | - In the get_demand function, the SWITCH_INVERSE option must be set to True. The correct results_prices file must be linked in the get_demand function |
| demand | functions\analyze_results.py | 342 | "load_forecast": parfum_input.demand.values.reshape(-1), |
| demand | functions\get_input.py | 36 | get_Demand(config_model, credentials): |
| demand | functions\get_input.py | 44 | get_TradeBalance(config_model, credentials, pf_demand, pf_fuel_costs, pf_co2_price, avail_abs, datetimes): |
| demand | functions\get_input.py | 129 | demand=inputs.Demand(values=np.array(0), datetimes=[]), |
| demand | functions\get_input.py | 144 | pf_demand = get_Demand(config_model) |
| demand | functions\get_input.py | 145 | datetimes = pf_demand.datetimes |
| demand | functions\get_input.py | 168 | pf_demand, |
| demand | functions\get_input.py | 182 | demand=pf_demand, |
| demand | functions\get_input.py | 393 | def get_Demand(config_model): |
| demand | functions\get_input.py | 394 | csv_file = os.path.join("input_data", "input_demand_2019_2030.csv") |
| demand | functions\get_input.py | 403 | demand = df.loc[ |
| demand | functions\get_input.py | 404 | (df.index >= date_start) & (df.index <= date_end), "Demand_MW_dayahead" |
| demand | functions\get_input.py | 408 | if demand.isna().any(): |
| demand | functions\get_input.py | 410 | demand = demand.interpolate() |
| demand | functions\get_input.py | 412 | logger.info("Load forecast: %d hourly values", len(demand)) |
| demand | functions\get_input.py | 413 | logger.info("Load forecast: \n%s", demand.describe()) |
| demand | functions\get_input.py | 418 | for dt in demand.index.values |
| demand | functions\get_input.py | 420 | values = demand.to_numpy() |
| demand | functions\get_input.py | 422 | pf_demand = inputs.Demand( |
| demand | functions\get_input.py | 426 | return pf_demand |
| demand | functions\get_input.py | 672 | Positive values mean net generation and should reduce residual demand. |
| demand | functions\get_input.py | 673 | Negative values mean net consumption and should increase residual demand. |
| demand | functions\get_input.py | 729 | pf_demand, |
| demand | functions\get_input.py | 763 | demand_values = np.asarray(pf_demand.values).reshape(-1) |
| demand | functions\get_input.py | 765 | if len(demand_values) != len(net_imports): |
| demand | functions\get_input.py | 767 | "Trade balance plausibility check skipped because demand and trade lengths differ: %s vs %s", |
| demand | functions\get_input.py | 768 | len(demand_values), |
| demand | functions\get_input.py | 773 | import_exceeds_demand = positive_imports & (net_imports.values > demand_values) |
| demand | functions\get_input.py | 775 | if import_exceeds_demand.any(): |
| demand | functions\get_input.py | 776 | excess_mw = net_imports.values[import_exceeds_demand] - demand_values[import_exceeds_demand] |
| demand | functions\get_input.py | 778 | flagged_datetimes = net_imports.index[import_exceeds_demand] |
| demand | functions\get_input.py | 780 | worst_import = net_imports.values[import_exceeds_demand][worst_idx] |
| demand | functions\get_input.py | 781 | worst_demand = demand_values[import_exceeds_demand][worst_idx] |
| demand | functions\get_input.py | 784 | "Trade balance plausibility: %d hours with net imports above demand. " |
| demand | functions\get_input.py | 785 | "Worst case at %s: import=%.2f MW, demand=%.2f MW, exceedance=%.2f MW. " |
| demand | functions\get_input.py | 786 | "Values are not clipped here; ParFuM will later cap negative corrected demand near zero.", |
| demand | functions\get_input.py | 787 | int(import_exceeds_demand.sum()), |
| demand | functions\get_input.py | 790 | float(worst_demand), |
| demand | functions\get_input.py | 795 | "Trade balance plausibility: no hours with net imports above demand." |
| demand | input_prep\README.md | 100 | - #TODO Reevaluate use as availability rather than actual generation (subtract from demand at some point) |
| demand | intraday\intraday_modelling.py | 13 | 3. Use hourly day-ahead prices plus exogenous demand / renewable forecast |
| demand | intraday\intraday_modelling.py | 32 | - Hourly day-ahead demand: |
| demand | intraday\intraday_modelling.py | 33 | ``input_data/input_demand_2019_2030.csv`` |
| demand | intraday\intraday_modelling.py | 47 | - Demand and RES predictors for the target year still come from the input files |
| demand | intraday\intraday_modelling.py | 104 | The explanatory variables from demand / RES / ParFuM are hourly, but the target |
| demand | intraday\intraday_modelling.py | 219 | - Demand and RES drivers are still exogenous. |
| demand | intraday\intraday_modelling.py | 223 | are built around German ID1 and German demand / RES series. |
| demand | intraday\intraday_modelling.py | 257 | DEFAULT_DEMAND = ROOT / "input_data" / "input_demand_2019_2030.csv" |
| demand | intraday\intraday_modelling.py | 395 | def load_demand_features(path: Path) -> pd.DataFrame: |
| demand | intraday\intraday_modelling.py | 398 | out = df[["Demand_MW_dayahead"]].rename(columns={"Demand_MW_dayahead": "load_da_mw"}) |
| demand | intraday\intraday_modelling.py | 426 | demand_path: Path, |
| demand | intraday\intraday_modelling.py | 429 | covariates = load_demand_features(demand_path).join( |
| demand | intraday\intraday_modelling.py | 459 | demand_path: Path, |
| demand | intraday\intraday_modelling.py | 471 | covariates_hourly = assemble_hourly_covariates(da_history, demand_path, res_path) |
| demand | intraday\intraday_modelling.py | 549 | demand_path: Path, |
| demand | intraday\intraday_modelling.py | 554 | covariates_hourly = assemble_hourly_covariates(hourly_prices, demand_path, res_path) |
| demand | intraday\intraday_modelling.py | 660 | demand_path: Path = DEFAULT_DEMAND, |
| demand | intraday\intraday_modelling.py | 667 | demand_path = Path(demand_path) |
| demand | intraday\intraday_modelling.py | 686 | demand_path=demand_path, |
| demand | intraday\intraday_modelling.py | 695 | demand_path=demand_path, |
| demand | parfum\config.py | 31 | "demand_steps": None, |
| demand | parfum\config.py | 149 | "config_demand_steps": config_model["demand_steps"], |
| demand | parfum\inputs.py | 300 | class Demand(DatedParameter): |
| demand | parfum\inputs.py | 301 | """Electricity demand per timestep""" |
| demand | parfum\inputs.py | 410 | Demand |
| demand | parfum\inputs.py | 422 | Demand |
| demand | parfum\inputs.py | 433 | demand: Demand |
| demand | parfum\parfum.py | 44 | demand: np.array |
| demand | parfum\parfum.py | 69 | price_demand: pd.Series |
| demand | parfum\parfum.py | 109 | timestep_details_demand_step: int = 0 |
| demand | parfum\parfum.py | 150 | demand_steps=None, |
| demand | parfum\parfum.py | 172 | datetimes, demand = interpolate_inputs( |
| demand | parfum\parfum.py | 178 | if demand_steps is None: |
| demand | parfum\parfum.py | 179 | demand_steps = np.array([0]) |
| demand | parfum\parfum.py | 198 | demand, 0, draw_subset, input_data |
| demand | parfum\parfum.py | 210 | num_dimensions = demand.shape[1] |
| demand | parfum\parfum.py | 247 | get_sorted_plant_timestep_parameters(demand, idx, draw_subset, input_data) |
| demand | parfum\parfum.py | 265 | demand_steps, |
| demand | parfum\parfum.py | 280 | repeat(demand_steps), |
| demand | parfum\parfum.py | 325 | "\tTime taken only for last demand corrections: %.2f seconds", |
| demand | parfum\parfum.py | 465 | demand = input_data.demand.get_values_between_dates(start_date, end_date) |
| demand | parfum\parfum.py | 468 | datetimes = input_data.demand.datetimes |
| demand | parfum\parfum.py | 469 | demand = input_data.demand.values |
| demand | parfum\parfum.py | 481 | return datetimes, demand |
| demand | parfum\parfum.py | 541 | demand_corrected, |
| demand | parfum\parfum.py | 555 | demand_step = parfum_options.timestep_details_demand_step |
| demand | parfum\parfum.py | 566 | del timestep_for_excel["demand"] |
| demand | parfum\parfum.py | 604 | key: output.utilization[scenario, idx_val, demand_step] |
| residual load | input_prep\model_extensions\hps_module.py | 12 | actual residual load and a few lagged / smoothed variants. |
| residual load | input_prep\model_extensions\hps_module.py | 237 | # Model features: rolling mean and lags of residual load |
| renewable generation | intraday\intraday_modelling.py | 34 | - Hourly renewable generation / forecast data: |
| merit order | README.md | 85 | In ParFuM, **two separate options** are implemented to account for **CHP must-run** and **Non-CHP must-run** generation, which reduces the available capacity included in the merit order. |
| merit order | README.md | 117 | - added to merit order |
| merit order | README.md | 139 | - **New ```cmax```** to reflect everything leaves the merit order to non-chp must-run |
| merit order | README.md | 140 | - assumption: Online capacities are the cheapest available. This adjustment accounts for the fact that for non-chp mustrun, everything else leaves the merit order -> only the cheapest x% remain! |
| merit order | README.md | 185 | ## Steps to include additional countries to the Merit Order |
| merit order | parfum\merit_order.py | 25 | merit order |
| merit order | parfum\merit_order.py | 122 | raise Exception("Decreasing cost segments in merit order") |
| merit order | parfum\parfum.py | 195 | "Costs are constant and there is no must-run, will only calculate merit order once" |
| merit order | parfum\parfum.py | 205 | "Costs are not constant or there is mustrun, will calculate merit order for every timestep" |
| merit order | parfum\parfum.py | 670 | * Create merit order segments |
| merit order | parfum\parfum.py | 723 | # Prices are calculated by interpolating between the merit order breakpoints at the |
| merit order | parfum\parfum.py | 1031 | # leaves the merit order -> only the cheapest x% remain! |
| ParfumInput | README.md | 104 | - ```chp_mustrun_production```: ```ParfumInput.chp_mustrun``` \| class: ```MustRun(DatedParameter)``` |
| ParfumInput | README.md | 105 | - **or** ```chp_mustrun_factor```: ```ParfumInput.chp_mustrun_factor``` \| class: ```ChpMustRunFactor(DatedParameter)``` |
| ParfumInput | README.md | 129 | - ```mustrun```: ```ParfumInput.must_run``` \| class: ```MustRun(DatedParameter)``` |
| ParfumInput | functions\get_input.py | 124 | parfum_input_data = inputs.ParfumInput( |
| ParfumInput | functions\get_input.py | 175 | # Collect parfum input variables in parfum class ParfumInput and save to pickle file |
| ParfumInput | functions\get_input.py | 176 | # Create an instance of ParfumInput |
| ParfumInput | functions\get_input.py | 177 | input_collection = inputs.ParfumInput( |
| ParfumInput | parfum\inputs.py | 406 | class ParfumInput: |
| ParfumInput | parfum\inputs.py | 548 | parfum_input: ParfumInput, |
| ParfumInput | parfum\inputs.py | 582 | parfum_input: ParfumInput, |
| ParfumInput | parfum\parfum.py | 145 | input_data: inputs.ParfumInput = None, |
| ParfumInput | parfum\parfum.py | 794 | demand, idx, draw_subset, input_data: inputs.ParfumInput |
| get_InstalledCapacity | functions\get_input.py | 27 | get_InstalledCapacity(config_model, credentials, production_typ_exo, datetimes): |
| get_InstalledCapacity | functions\get_input.py | 148 | pf_ins_cap = get_InstalledCapacity( |
| get_InstalledCapacity | functions\get_input.py | 260 | def get_InstalledCapacity(config_model, production_typ_exo, datetimes): |
| get_FuelCosts | functions\get_input.py | 23 | - fuel_costs_is_fix: @ get_FuelCosts -> identify if fuel costs are fixed |
| get_FuelCosts | functions\get_input.py | 30 | get_FuelCosts(config_model, credentials, fuel_type_exo, datetimes): |
| get_FuelCosts | functions\get_input.py | 151 | pf_fuel_costs = get_FuelCosts( |
| get_FuelCosts | functions\get_input.py | 334 | def get_FuelCosts(config_model, fuel_type_exo, datetimes): |
| get_Availabilities | functions\get_input.py | 24 | - avail_is_fix: @ get_Availabilities -> identify if availability is fixed |
| get_Availabilities | functions\get_input.py | 38 | get_Availabilities(config_model, credentials, production_types, pf_ins_cap): |
| get_Availabilities | functions\get_input.py | 157 | pf_avail, avail_abs = get_Availabilities( |
| get_Availabilities | functions\get_input.py | 430 | def get_Availabilities(config_model, production_types, pf_ins_cap): |
| get_Demand | README.md | 181 | - In the get_demand function, the SWITCH_INVERSE option must be set to True. The correct results_prices file must be linked in the get_demand function |
| get_Demand | functions\get_input.py | 36 | get_Demand(config_model, credentials): |
| get_Demand | functions\get_input.py | 144 | pf_demand = get_Demand(config_model) |
| get_Demand | functions\get_input.py | 393 | def get_Demand(config_model): |
| get_PowerPlant | functions\get_input.py | 9 | get_PowerPlant(config_model): |
| get_PowerPlant | functions\get_input.py | 141 | pf_power_plants, production_types = get_PowerPlant(config_model) |
| get_PowerPlant | functions\get_input.py | 211 | def get_PowerPlant(config_model): |

## TODOs For Unclear Mappings

- Identify the safest ParFUM market-clearing entry point for later fixed-point coupling.
- Identify whether gas availability should be injected as capacity, availability factor, or technology-specific override.
- Identify whether MSO generation should enter as must-run/fixed generation or as a lower bound in ParFUM.
- Keep ParFUM read-only; write any temporary coupling inputs inside `Sttartup_costs`.
