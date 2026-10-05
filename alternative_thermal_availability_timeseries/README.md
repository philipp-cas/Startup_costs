# Alternative Thermal Availability Time Series

This folder is intentionally separate from the existing Startup_costs and ParFUM
input setup. It contains a self-contained snapshot for building an alternative
thermal availability-factor time series without overwriting the old availability
time series.

## Folder Structure

- `code/build_alternative_thermal_availability.py`
  - Rebuilds the alternative hourly availability-factor CSV from the local
    `inputs/` files.
- `code/fetch_entsoe_db_generation_capacity_inputs.py`
  - Fetches ENTSO-E DB inputs for all five technologies: gas, nuclear,
    hard coal, lignite, and fossil oil. It writes 16.1.B&C actual generation
    and 14.1.A installed-capacity snapshots into `inputs/`.
- `code/fetch_entsoe_14_1_b_capacity.py`
  - Fetches live ENTSO-E Transparency Platform 14.1.B production-unit capacity
    for gas, hard coal, lignite, and fossil oil.
- `code/fetch_entsoe_outages.py`
  - Fetches live ENTSO-E Transparency Platform outage events for gas, hard
    coal, lignite, and fossil oil.
- `code/build_registered_availability_from_events.py`
  - Rebuilds the registered outage-availability input files from the normalized
    outage event snapshots.
- `code/build_fossil_oil_outage_based_diagnostics.py`
  - Builds a diagnostic fossil-oil availability candidate from 14.1.B
    production-unit capacity and outage events. This is a comparison artifact
    and does not overwrite the final ParFUM availability CSV.
- `code/build_technical_plus_market_active_availability.py`
  - Builds a second ParFUM-style CSV with five technical availability columns
    plus two additional market-active gas and fossil-oil variants.
- `code/plot_technical_plus_market_active_availability.py`
  - Builds an interactive 2019-2025 HTML plot for the second seven-column
    availability file.
- `code/plot_technical_market_components.py`
  - Builds an interactive 2019-2025 HTML plot that decomposes gas and fossil
    oil into technical availability, market availability, and their combined
    technical plus market availability.
- `code/build_validation_plots.py`
  - Builds the interactive validation dashboard. The 2019-2025 dashboard
    includes gas, hard coal, lignite, fossil oil, and `Other`.
  - If the seven-column technical plus market-active file is available, the
    dashboard also adds the gas and fossil-oil
    `14.1.A x technical+market availability` MW lines.
- `code/validate_availability_inputs.py`
  - Writes validation tables for registered capacity, production-unit capacity,
    and outage-event unit coverage.
- `code/calculate_fixed_availability_shares.py`
  - Calculates review suggestions for fixed `avail_share_fix` values from
    historical generation and installed capacity. It writes a CSV list only and
    does not read or write any power-plant Excel workbook.
- `code/add_other_and_hydro_ror_availability.py`
  - Adds/replaces `Other_DE_LU` in the final ParFUM-style availability CSV and
    removes `Hydro Run-of-river and poundage_DE_LU` if that column is present.
    `Other_DE_LU` is calculated with the same previous-year peak logic used for
    fossil oil.
- `inputs/`
  - Local input snapshot used by the builder. The script does not read
    `config/config.yaml` and does not read or write the ParFUM input folder.
- `outputs/input_thermal_availability_2023_2025_alternative.csv`
  - Finished ParFUM-style hourly availability-factor time series.
- `outputs/input_thermal_availability_2023_2025_alternative_diagnostics.csv`
  - Yearly diagnostics and intermediate market-active shares.
- `outputs/input_thermal_availability_2019_2025_alternative.csv`
  - Extended finished ParFUM-style hourly availability-factor time series from
    `2019-01-01 00:00:00` to `2025-12-31 23:00:00`.
- `outputs/input_thermal_availability_2019_2025_technical_plus_market_active.csv`
  - Second hourly ParFUM-style file from `2019-01-01 00:00:00` to
    `2025-12-31 23:00:00`. It contains five technical availability time series
    and two additional gas/fossil-oil market-active variants.
- `outputs/input_thermal_availability_2019_2025_technical_plus_market_active_diagnostics.csv`
  - Diagnostics for the second file, including yearly market-active shares and
    yearly summary statistics.
- `outputs/figures/technical_plus_market_active_availability_2019_2025.html`
  - Interactive HTML plot of the full 2019-2025 second availability file. The
    first panel shows the five technical availability time series; the second
    panel shows the two market-active variants for gas and fossil oil.
- `outputs/figures/technical_market_availability_components_2019_2025.html`
  - Interactive HTML plot for gas and fossil oil showing technical
    availability, market availability, and the combined technical plus market
    availability.
- `outputs/input_thermal_availability_2019_2025_alternative_diagnostics.csv`
  - Yearly diagnostics and intermediate market-active shares for the extended
    2019-2025 output.
- `outputs/fixed_availability_share_suggestions_2019_2025.csv`
  - Review list with fixed availability-share suggestions calculated as
    historical mean generation divided by installed capacity.
- `outputs/fossil_oil_outage_based_availability_diagnostics_summary_2019_2025.csv`
  - Yearly comparison between the final fossil-oil peak-generation method and
    an outage-based fossil-oil candidate built analogously to the gas method.
- `outputs/fossil_oil_outage_based_availability_diagnostics_timeseries_2019_2025.csv`
  - Hourly diagnostic time series behind the fossil-oil comparison. It is not
    used as the final ParFUM input.
- `outputs/hydro_ror_availability_regression_diagnostics_2019_2025.csv`
  - Yearly training windows, coefficients, and prediction summary statistics
    for the seasonal hydro run-of-river availability analysis. Hydro
    run-of-river is not part of the final ParFUM availability CSV.
- `outputs/validation/`
  - Validation tables for registered capacity, 14.1.B production-unit capacity,
    and outage-event unit coverage.
- `outputs/figures/availability_validation_dashboard.html`
  - Interactive validation plot comparing actual generation, 14.1.A capacity,
    14.1.A multiplied by the new availability factor, 14.1.B production-unit
    capacity, and 14.1.B multiplied by the new availability factor.
  - In the 2019-2025 dashboard, gas and fossil oil additionally show
    `14.1.A x technical+market availability` if
    `outputs/input_thermal_availability_2019_2025_technical_plus_market_active.csv`
    is present.
  - For `Other`, no 14.1.B production-unit capacity is available in this local
    snapshot, so the dashboard shows historical generation, 14.1.A installed
    capacity, and 14.1.A multiplied by the new `Other_DE_LU` availability.
- `FILE_MANIFEST.csv`
  - Current file inventory for the portable folder snapshot.
- `requirements.txt`
  - Python dependencies for rebuilding, refreshing inputs, and plotting.

## Output Format

The finished CSV follows the ParFUM thermal availability input design:

```text
DateTime,Fossil Gas_DE_LU,Nuclear_DE_LU,Fossil Hard coal_DE_LU,Fossil Brown coal/Lignite_DE_LU,Fossil Oil_DE_LU,Other_DE_LU
```

The folder contains two finished hourly outputs:

- `outputs/input_thermal_availability_2023_2025_alternative.csv`
  - `2023-01-01 00:00:00` to `2025-12-31 23:00:00`, inclusive.
- `outputs/input_thermal_availability_2019_2025_alternative.csv`
  - `2019-01-01 00:00:00` to `2025-12-31 23:00:00`, inclusive.

Availability factors are clipped to the closed interval `[0, 1]`.

### Technical Plus Market-Active Variant

The second ParFUM-style file is:

```text
outputs/input_thermal_availability_2019_2025_technical_plus_market_active.csv
```

It deliberately contains seven time series:

```text
DateTime
Fossil Gas_DE_LU
Nuclear_DE_LU
Fossil Hard coal_DE_LU
Fossil Brown coal/Lignite_DE_LU
Fossil Oil_DE_LU
Fossil Gas_DE_LU_market_active
Fossil Oil_DE_LU_market_active
```

The first five technology columns are technical availability factors. Gas, hard
coal, lignite, and fossil oil use the same technical formula:

```text
technical_availability =
    (14.1.B production-unit capacity - registered outage unavailable capacity)
    / 14.1.B production-unit capacity
```

Nuclear keeps the explicit German nuclear-exit rule because no outage-based
nuclear availability is used here:

```text
1.0 before 2023-04-16 00:00:00
0.0 from 2023-04-16 00:00:00 onward
```

The last two columns additionally apply market activity with the gas method:

```text
effective_active_capacity =
    actual_generation / technical_availability

market_active_share_target_year =
    max(effective_active_capacity in previous year)
    / current-year 14.1.A installed capacity

market_active_availability =
    technical_availability * market_active_share_target_year
```

For fossil oil in 2019, the script uses a same-year fallback because the 2018
14.1.B fossil-oil technical availability is not usable after the year-boundary
cleanup. This is reported explicitly in:

```text
outputs/input_thermal_availability_2019_2025_technical_plus_market_active_diagnostics.csv
```

### Other Add-On

`code/add_other_and_hydro_ror_availability.py` post-processes the final
2019-2025 ParFUM-style availability file in-place:

```text
outputs/input_thermal_availability_2019_2025_alternative.csv
```

The `Other_DE_LU` column is calculated analogously to fossil oil:

```text
Other_DE_LU availability in target year y
    = max(hourly Other unspecified generation in source year)
      / mean(Other_DE_LU installed capacity in target year y)
```

For target years after the first available year, the source year is the previous
year:

```text
source year = y - 1
```

For 2019, no 2018 `Other` generation is available in this local snapshot, so the
script uses a same-year fallback. The result is clipped to `[0, 1]`. The script
also removes `Hydro Run-of-river and poundage_DE_LU` from the final ParFUM CSV
if that column exists.

The per-year source values are written to:

```text
outputs/other_availability_previous_year_peak_diagnostics_2019_2025.csv
```

## Fixed Availability-Share Suggestions

The folder also contains a simple standalone helper for technologies that use a
constant fixed availability share in ParFUM. It is intentionally not a CLI tool:
change the settings at the top of the script and run it.

```bash
python code/calculate_fixed_availability_shares.py
```

Default inputs:

```text
inputs/historical_data_generation_by_production_type_2019_2025.csv
inputs/input_installed_capacity_2019_2025.csv
```

Default output:

```text
outputs/fixed_availability_share_suggestions_2019_2025.csv
```

The calculation is intentionally simple and does not touch any Excel workbook:

```text
ratio(t) = actual_generation_mw(t) / installed_capacity_mw(t)
suggested_avail_share_fix = mean(ratio(t))
```

Only timestamps with non-null generation, non-null installed capacity, and
`installed_capacity_mw > 0` are included. The resulting suggestion is clipped
to `[0, 1]`; the unclipped value remains in
`raw_mean_share_before_clip`.

The generation file is quarter-hourly. The installed-capacity file has fewer
timestamps, so the script forward-fills installed capacity onto the generation
index before calculating the ratio. No aggregation from 15-minute to hourly is
done for this helper; every valid quarter-hourly observation contributes one
sample.

Column matching:

- Generation columns are read as `<production_type>_Actual`.
- Capacity columns are read as `<production_type>_<map_code>`, with `DE_LU` as
  the default map code.
- Known name differences are handled explicitly, for example `Nuclear` maps to
  `Nuclear unspecified_Actual`, `Fossil Hard Coal` maps to
  `Fossil Hard coal_Actual`, and the hydro ParFUM names map to the
  corresponding head-installation generation columns.

The editable settings are at the top of
`code/calculate_fixed_availability_shares.py`:

```text
START_YEAR
END_YEAR
MAP_CODE
GENERATION_FILE
INSTALLED_CAPACITY_FILE
OUTPUT_FILE
PRODUCTION_TYPES
```

Set `PRODUCTION_TYPES` to a list such as `["Biomass", "Nuclear", "Solar"]` to
restrict the output, or keep it as `None` to calculate all
`<production_type>_DE_LU` capacity columns.

## Inputs

The local input snapshot contains:

- `thermal_capacity_availability_comparison_2022_2026.csv`
  - Historical generation, installed capacity, outage availability, and
    capacity comparison table for gas, hard coal, and lignite.
- `thermal_generation_capacity_2023_2025_15min.csv`
  - DB-fetched 16.1.B&C actual generation and 14.1.A installed capacity for
    gas, nuclear, hard coal, lignite, and fossil oil on a 15-minute grid.
- `thermal_generation_capacity_2023_2025_fetch_summary.csv`
  - Summary of the all-technology DB fetch.
- `thermal_generation_capacity_2018_2025_15min.csv`
  - Extended DB-fetched 16.1.B&C actual generation and 14.1.A installed
    capacity for gas, nuclear, hard coal, lignite, and fossil oil on a
    15-minute grid. The extended file starts in 2018 because the 2019 gas and
    oil market-active-share calculations use previous-year maxima.
- `thermal_generation_capacity_2018_2025_fetch_summary.csv`
  - Summary of the extended all-technology DB fetch.
- `historical_data_generation_by_production_type_2019_2025.csv`
  - Historical 15-minute generation by production type copied from the ParFUM
    FeVEA input-preparation snapshot:
    `input_prep/historical_data/historical_data_generation_by_production_type_2019_2025.csv`.
    It contains `*_Actual` generation columns, including biomass, geothermal,
    hydro, nuclear, fossil technologies, solar, waste, and wind.
- `input_installed_capacity_2019_2025.csv`
  - Historical installed capacity copied from the ParFUM FeVEA historical input
    snapshot:
    `database/input_data_parfum/historical_data/input_installed_capacity_2019_2025.csv`.
    It contains `<production_type>_<map_code>` capacity columns such as
    `Biomass_DE_LU` and `Fossil Gas_DE_LU`.
- `gas_16_1_b_c_generation_2023_2025_15min_zero_filled.csv`
  - Gas 16.1.B&C actual generation from the UEE ENTSO-E DB, zero-filled to a
    15-minute grid.
- `gas_16_1_b_c_generation_2018_2025_15min_zero_filled.csv`
  - Extended gas 16.1.B&C actual generation snapshot used for the 2019-2025
    output.
- `gas_14_1_a_installed_capacity.csv`
  - Gas 14.1.A installed capacity from the UEE ENTSO-E DB.
- `nuclear_16_1_b_c_generation_2023_2025_15min_zero_filled.csv`
  - Nuclear 16.1.B&C actual generation from the UEE ENTSO-E DB, zero-filled to
    a 15-minute grid. The DB production type is `Nuclear unspecified`.
- `nuclear_16_1_b_c_generation_2018_2025_15min_zero_filled.csv`
  - Extended nuclear 16.1.B&C actual generation snapshot. The final nuclear
    availability still uses the explicit German nuclear-exit rule.
- `nuclear_14_1_a_installed_capacity.csv`
  - Nuclear 14.1.A installed capacity from the UEE ENTSO-E DB. The DB
    production type is `Nuclear unspecified`.
- `hard_coal_16_1_b_c_generation_2023_2025_15min_zero_filled.csv`
  - Hard coal 16.1.B&C actual generation from the UEE ENTSO-E DB, zero-filled
    to a 15-minute grid.
- `hard_coal_16_1_b_c_generation_2018_2025_15min_zero_filled.csv`
  - Extended hard-coal 16.1.B&C actual generation snapshot.
- `hard_coal_14_1_a_installed_capacity.csv`
  - Hard coal 14.1.A installed capacity from the UEE ENTSO-E DB.
- `lignite_16_1_b_c_generation_2023_2025_15min_zero_filled.csv`
  - Lignite 16.1.B&C actual generation from the UEE ENTSO-E DB, zero-filled to
    a 15-minute grid.
- `lignite_16_1_b_c_generation_2018_2025_15min_zero_filled.csv`
  - Extended lignite 16.1.B&C actual generation snapshot.
- `lignite_14_1_a_installed_capacity.csv`
  - Lignite 14.1.A installed capacity from the UEE ENTSO-E DB.
- `gas_registered_availability.csv`
  - Registered outage availability for gas.
- `gas_production_unit_capacity.csv`
  - ENTSO-E 14.1.B production-unit capacity time series for gas, refreshed
    from the live Transparency Platform API for 2023-2025.
- `hard_coal_registered_availability.csv`
  - Registered outage availability for hard coal.
- `hard_coal_production_unit_capacity.csv`
  - ENTSO-E 14.1.B production-unit capacity time series for hard coal,
    refreshed from the live Transparency Platform API for 2023-2025.
- `lignite_registered_availability.csv`
  - Registered outage availability for lignite.
- `lignite_production_unit_capacity.csv`
  - ENTSO-E 14.1.B production-unit capacity time series for lignite,
    refreshed from the live Transparency Platform API for 2023-2025.
- `fossil_oil_production_unit_capacity.csv`
  - ENTSO-E 14.1.B production-unit capacity time series for fossil oil,
    refreshed from the live Transparency Platform API for 2018-2025.
- `entsoe_*_production_unit_capacity_units_live_2023_2025.csv`
  - Raw parsed ENTSO-E 14.1.B production-unit rows fetched from the live API.
- `entsoe_*_production_unit_capacity_units_live_2018_2025.csv`
  - Extended raw parsed ENTSO-E 14.1.B production-unit rows fetched from the
    live API for the 2019-2025 output.
- `entsoe_*_outages_normalized.csv`
  - Normalized ENTSO-E outage-event rows used to validate registered outage
    unavailability against live API spot checks.
- `entsoe_outages_raw_2018_2025.csv`
  - Technology-wide raw ENTSO-E outage-event snapshot fetched once for
    2018-2025. Gas, hard coal, lignite, and fossil oil normalized outage files
    are all filtered locally from this shared raw snapshot.
- `fossil_oil_16_1_b_c_generation_2022_2025_15min_zero_filled.csv`
  - Fossil oil 16.1.B&C generation, zero-filled to a 15-minute grid.
- `fossil_oil_16_1_b_c_generation_2023_2025_15min_zero_filled.csv`
  - Fossil oil 16.1.B&C generation from the all-technology DB fetch,
    zero-filled to a 15-minute grid.
- `fossil_oil_16_1_b_c_generation_2018_2025_15min_zero_filled.csv`
  - Extended fossil-oil 16.1.B&C generation snapshot used for the 2019-2025
    previous-year market-active-share calculation.
- `fossil_oil_14_1_a_installed_capacity.csv`
  - Fossil oil 14.1.A installed capacity.
- `entsoe_fossil_oil_outages_normalized.csv`
  - Normalized ENTSO-E outage events for fossil oil. The local 2018-2025
    snapshot contains 126 normalized rows and 5 units.
- `fossil_oil_registered_availability.csv`
  - Registered fossil-oil outage availability reconstructed from the normalized
    outage events. It is used for diagnostics, not for the final fossil-oil
    ParFUM availability column.

## Method

### Capacity Concepts

The builder deliberately keeps three capacity concepts separate:

1. ENTSO-E outage-event `Installed` and `Available`

   These values come from individual outage events. For each event and unit:

   ```text
   event_unavailable_mw = event Installed - event Available
   ```

   The event `Installed` value is only used to estimate the unavailable MW
   reported by that event. It is not used as the final denominator of the
   thermal availability factor.

2. Registered outage capacity

   `build_registered_availability_from_events.py` first reconstructs an hourly
   outage time series from normalized outage events. It also writes a
   `gas_outage_registered_capacity` column. This registered capacity is:

   ```text
   registered_capacity = sum(max(event Installed) per outage-event unit)
   ```

   This is useful for diagnostics, but it is not a robust final denominator for
   2023-2025. A unit that appears in one historical outage event remains inside
   this summed capacity even if that unit is no longer active in a later year.
   Therefore, the final builder does not use:

   ```text
   registered_available_capacity / registered_capacity
   ```

   as the final gas, hard-coal, or lignite availability factor.

3. ENTSO-E 14.1.B production-unit capacity

   This is the time-varying installed capacity per production unit from
   ENTSO-E Transparency Platform dataset 14.1.B. In this folder it is stored in:

   ```text
   gas_production_unit_capacity.csv
   hard_coal_production_unit_capacity.csv
   lignite_production_unit_capacity.csv
   ```

   The final technical availability for gas, hard coal, and lignite uses this
   14.1.B production-unit capacity as denominator, because it follows the
   active production-unit capacity over time.

4. ENTSO-E 14.1.A installed capacity per production type

   This is the broader installed-capacity time series per production type. In
   this folder it is stored in files such as:

   ```text
   gas_14_1_a_installed_capacity.csv
   fossil_oil_14_1_a_installed_capacity.csv
   ```

   14.1.A is not used as the denominator of the technical outage rate for gas,
   hard coal, or lignite. It is used as a reference capacity for the gas
   market-active-share scaling, for the fossil-oil proxy, and for validation
   plots.

### Outage Events To Hourly Unavailable Capacity

The normalized outage event files contain rows with at least:

```text
ProductionType
UnitID
DateTime
DateTimeEnd
Installed
Available
```

For each event:

```text
event_unavailable_mw = max(Installed - Available, 0)
```

The event is applied to every hourly timestamp `t` where:

```text
DateTime <= t < DateTimeEnd
```

If several events overlap for the same unit, the builder uses the maximum
unavailable MW for that unit at that timestamp instead of summing them. This
prevents double-counting the same physical unit. After that, the unavailable MW
are summed across units.

The output of this step is an hourly registered-outage file such as:

```text
gas_registered_availability.csv
```

The most important column for the final builder is:

```text
gas_outage_registered_unavailable_capacity
```

The column name starts with `gas_` even in the hard-coal and lignite files. That
is a historical naming artifact in the script. The file path determines the
technology.

### Gas Method In Detail

Gas is handled differently from hard coal and lignite because a large share of
installed gas capacity is not expected to be continuously market-active. A
purely technical availability factor based only on outages would usually be too
high for a dispatch model input, because it would treat almost the full
technically available gas fleet as economically available in every hour.

The gas calculation therefore has two layers:

1. A technical availability rate from 14.1.B capacity and outage events.
2. A market-active share estimated from observed peak generation.

The final gas availability factor is:

```text
gas_availability_factor =
    technical_availability_rate_14_1_b
    * market_active_share
```

#### Step 1: Technical Availability Rate From 14.1.B

For each hour:

```text
technical_availability_rate_14_1_b =
    (production_unit_capacity_14_1_b_mw - outage_unavailable_mw)
    / production_unit_capacity_14_1_b_mw
```

This rate is clipped to the interval `[0, 1]`.

Example:

```text
production_unit_capacity_14_1_b_mw = 20,000 MW
outage_unavailable_mw             =  4,000 MW
```

Then:

```text
technical_availability_rate_14_1_b =
    (20,000 - 4,000) / 20,000
  = 16,000 / 20,000
  = 0.80
```

This means: 80% of the 14.1.B production-unit capacity is technically available
after registered outage events.

The value `0.80` is not a market-activity assumption. It only describes the
technical reduction from registered outages relative to 14.1.B capacity.

#### Step 2: Outage-Adjusted Effective Active Capacity

Observed gas generation is taken from ENTSO-E 16.1.B&C actual generation per
production type. For each hour the builder estimates an outage-adjusted
effective active capacity:

```text
effective_active_capacity_mw =
    actual_generation_16_1_b_c_mw
    / technical_availability_rate_14_1_b
```

This is the key correction. It asks:

If only a fraction of the technically relevant fleet was available because of
outages, how much active capacity would have been needed before applying that
outage reduction to produce the observed generation?

Example:

```text
actual_generation_16_1_b_c_mw        = 14,000 MW
technical_availability_rate_14_1_b   = 0.80
```

Then:

```text
effective_active_capacity_mw =
    14,000 / 0.80
  = 17,500 MW
```

The interpretation is: producing 14 GW while only 80% of the relevant capacity
is technically available is consistent with roughly 17.5 GW of active gas
capacity before outage reduction.

#### Step 3: Yearly Maximum Effective Active Capacity

The market-active share is meant to represent the amount of gas capacity that
appears to be available to the market in peak situations, not the average gas
dispatch level. Therefore the builder uses the yearly maximum:

```text
yearly_effective_active_capacity_mw =
    max(effective_active_capacity_mw within year)
```

Using the maximum is intentional. Gas often runs at low output in many hours,
but those low-dispatch hours do not indicate that the capacity is structurally
unavailable. The peak hour is a better indicator for how much gas capacity the
market can actually call on.

#### Step 4: Previous-Year Market-Active Share

For each target year, the builder uses the previous year's maximum effective
active capacity and divides it by the current year's 14.1.A installed capacity:

```text
market_active_share_target_year =
    yearly_effective_active_capacity_previous_year
    / installed_capacity_14_1_a_target_year
```

Examples:

```text
market_active_share_2024 =
    max(generation_2023 / technical_availability_rate_2023)
    / installed_capacity_14_1_a_2024
```

```text
market_active_share_2025 =
    max(generation_2024 / technical_availability_rate_2024)
    / installed_capacity_14_1_a_2025
```

For 2023, the builder uses 2022 as previous year if the local input snapshot
contains 2022 gas generation and capacity information. In this folder the
comparison input does contain 2022 for gas, hard coal, and lignite, so 2023 can
use 2022 as source year.

#### Step 5: Final Gas Availability

For each hour in the target year:

```text
gas_availability_factor =
    technical_availability_rate_14_1_b
    * market_active_share_target_year
```

Continuing the numeric example:

```text
technical_availability_rate_14_1_b = 0.80
market_active_share                = 0.50
```

Then:

```text
gas_availability_factor =
    0.80 * 0.50
  = 0.40
```

If 14.1.A installed gas capacity is 35,000 MW, the validation plot will show:

```text
14.1.A installed capacity * gas_availability_factor =
    35,000 * 0.40
  = 14,000 MW
```

That is the intended interpretation: the ParFUM-style availability factor
translates broad installed gas capacity into an hourly available capacity that
reflects both technical outage reductions and an empirical market-active share.

#### Why Not Use `max(generation / 14.1.A installed capacity)`?

The simpler formula:

```text
max(actual_generation_16_1_b_c_mw / installed_capacity_14_1_a_mw)
```

would mix two different effects:

```text
observed generation / installed capacity
    = market-active share
      * technical availability
      * dispatch/load situation
```

If a gas peak happens during a period with relevant technical outages, the
simple ratio would be lower because some units were technically unavailable. It
would therefore incorrectly attribute technical outages to the market-active
share.

The implemented formula first removes the technical outage effect:

```text
actual_generation_16_1_b_c_mw / technical_availability_rate_14_1_b
```

and only then derives the market-active share against 14.1.A installed
capacity:

```text
market_active_share =
    max(actual_generation_16_1_b_c_mw / technical_availability_rate_14_1_b)
    / installed_capacity_14_1_a_mw
```

This means:

- technical outages stay in the hourly technical availability rate;
- structural or empirical non-market-active capacity is represented by the
  market-active share;
- observed low-dispatch hours do not directly reduce availability;
- peak generation hours determine the empirical active-capacity estimate.

The result is still a pragmatic approximation, not a physical unit-commitment
classification. It is designed to build a usable model input time series from
public outage data, 14.1.B production-unit capacity, 14.1.A installed capacity,
and observed 16.1.B&C generation.

Hard coal and lignite:

- Use ENTSO-E 14.1.B production-unit capacity net of registered outage
  unavailability:
  `(14.1.B production-unit capacity - registered outage unavailable capacity) / 14.1.B production-unit capacity`.
- This avoids treating units that only appear in older outage-event capacity as
  available in later years after the 14.1.B production-unit capacity has fallen.

Nuclear:

- `1.0` before `2023-04-16 00:00:00`.
- `0.0` from `2023-04-16 00:00:00` onward.

Fossil oil:

- The final ParFUM CSV uses a market-active share based on observed peak
  generation:
  `previous-year max 16.1.B&C generation / current-year 14.1.A installed capacity`.
- The 2019-2025 output uses the extended 2018-2025 fossil-oil generation input,
  so target years after 2019 can use the previous year. If a source year is
  missing, the builder falls back to the target year.
- Outage events and 14.1.B fossil-oil production-unit capacity are available in
  this folder and can be processed with
  `code/build_fossil_oil_outage_based_diagnostics.py`.
- That outage-based fossil-oil result is deliberately a diagnostic comparison,
  not the final ParFUM input. The reason is that the live 14.1.B fossil-oil
  production-unit capacity covers only a small part of the broader 14.1.A
  fossil-oil installed capacity in later years. In the downloaded 2019-2025
  snapshot, 14.1.B fossil-oil capacity is 1,543 MW in 2019-2021 and 495 MW in
  2022-2025, while 14.1.A fossil-oil installed capacity is roughly 4.0-6.9 GW.
  The resulting 14.1.B-to-14.1.A coverage is therefore about 35-37% in
  2019-2021, about 12% in 2022-2024, and about 7% in 2025.
- The diagnostic applies the gas-style logic:

  ```text
  technical_availability_14_1_b =
      (fossil_oil_14_1_b_production_unit_capacity - outage_unavailable_mw)
      / fossil_oil_14_1_b_production_unit_capacity

  outage_adjusted_peak_previous_year =
      max(fossil_oil_generation / technical_availability_14_1_b)

  outage_based_market_active_share =
      outage_adjusted_peak_previous_year / current_year_14_1_a_installed_capacity

  outage_based_candidate_availability =
      technical_availability_14_1_b * outage_based_market_active_share
  ```

- The diagnostic summary explicitly reports how many hours in the source year
  have valid positive 14.1.B fossil-oil capacity. This matters for 2019 because
  the 2018 source year has only one positive 14.1.B fossil-oil capacity hour in
  the downloaded live snapshot.

## Rebuild

From the repository root:

```powershell
python -B alternative_thermal_availability_timeseries\code\build_alternative_thermal_availability.py
```

Optional custom period:

```powershell
python -B alternative_thermal_availability_timeseries\code\build_alternative_thermal_availability.py --start-date "2023-01-01 00:00:00" --end-date "2025-12-31 23:00:00"
```

Rebuild the extended 2019-2025 output:

```powershell
python -B alternative_thermal_availability_timeseries\code\build_alternative_thermal_availability.py --start-date "2019-01-01 00:00:00" --end-date "2025-12-31 23:00:00" --output alternative_thermal_availability_timeseries\outputs\input_thermal_availability_2019_2025_alternative.csv --diagnostics-output alternative_thermal_availability_timeseries\outputs\input_thermal_availability_2019_2025_alternative_diagnostics.csv
```

The rebuild only writes files below `alternative_thermal_availability_timeseries/outputs/`.

Build the second technical plus market-active 2019-2025 file:

```powershell
python -B alternative_thermal_availability_timeseries\code\build_technical_plus_market_active_availability.py
```

This writes:

- `outputs/input_thermal_availability_2019_2025_technical_plus_market_active.csv`
- `outputs/input_thermal_availability_2019_2025_technical_plus_market_active_diagnostics.csv`

Build the corresponding 2019-2025 HTML plot:

```powershell
python -B alternative_thermal_availability_timeseries\code\plot_technical_plus_market_active_availability.py
```

Build the component plot for technical availability, market availability, and
their combined availability:

```powershell
python -B alternative_thermal_availability_timeseries\code\plot_technical_market_components.py
```

## Optional Input Refresh

Install the local dependencies if needed:

```powershell
pip install -r alternative_thermal_availability_timeseries\requirements.txt
```

Refresh the UEE ENTSO-E DB generation and 14.1.A capacity inputs for all
technologies:

```powershell
python -B alternative_thermal_availability_timeseries\code\fetch_entsoe_db_generation_capacity_inputs.py
```

Refresh the extended DB inputs used by the 2019-2025 output:

```powershell
python -B alternative_thermal_availability_timeseries\code\fetch_entsoe_db_generation_capacity_inputs.py --start-date "2018-01-01 00:00:00" --end-date "2025-12-31 23:45:00"
```

Required environment variables for the DB fetch:

- `UEE_DB_USER`
- `UEE_DB_PASSWORD`

Optional DB environment variables:

- `UEE_DB_HOST` (default: `132.252.60.112`)
- `UEE_DB_PORT` (default: `3306`)

Refresh live ENTSO-E Transparency Platform 14.1.B production-unit capacity:

```powershell
python -B alternative_thermal_availability_timeseries\code\fetch_entsoe_14_1_b_capacity.py
```

Refresh the extended 14.1.B production-unit capacity used by the 2019-2025
output:

```powershell
python -B alternative_thermal_availability_timeseries\code\fetch_entsoe_14_1_b_capacity.py --start-date "2018-01-01 00:00:00" --end-date "2025-12-31 23:00:00"
```

Refresh live ENTSO-E Transparency Platform outage events and rebuild the
registered outage availability inputs:

```powershell
python -B alternative_thermal_availability_timeseries\code\fetch_entsoe_outages.py
python -B alternative_thermal_availability_timeseries\code\build_registered_availability_from_events.py
```

Refresh the extended outage inputs used by the 2019-2025 output:

```powershell
python -B alternative_thermal_availability_timeseries\code\fetch_entsoe_outages.py --start-date "2018-01-01 00:00:00" --end-date "2025-12-31 23:00:00" --window-months 12
```

`fetch_entsoe_outages.py` fetches the technology-wide raw ENTSO-E outage events
once, writes `inputs/entsoe_outages_raw.csv`, and then filters that raw snapshot
locally into the gas, hard-coal, lignite, and fossil-oil normalized outage
files.

Required environment variable for the ENTSO-E Transparency Platform fetches:

- `ENTSOE_API`

Nuclear does not use an outage-event availability calculation in the final
builder. It is set to `1.0` before `2023-04-16 00:00:00` and `0.0` from that
timestamp onward.

## Validation

Run:

```powershell
python -B alternative_thermal_availability_timeseries\code\validate_availability_inputs.py
```

Build the interactive validation plot:

```powershell
python -B alternative_thermal_availability_timeseries\code\build_validation_plots.py
```

The plot builder writes:

- `outputs/figures/availability_validation_dashboard.html`
- `outputs/availability_validation_timeseries.csv`
- `outputs/availability_validation_summary.csv`

The default plot uses hourly/original resolution. Use `--plot-freq D` for daily
means or `--plot-freq W` for weekly means.

Build the fossil-oil outage-based diagnostic comparison:

```powershell
python -B alternative_thermal_availability_timeseries\code\build_fossil_oil_outage_based_diagnostics.py
```

This writes:

- `outputs/fossil_oil_outage_based_availability_diagnostics_timeseries_2019_2025.csv`
- `outputs/fossil_oil_outage_based_availability_diagnostics_summary_2019_2025.csv`

Key finding from the validation:

- The saved `*_registered_availability.csv` files use a constant
  `registered_capacity` over 2023-2025:
  - gas: `17,079.0 MW`
  - hard coal: `16,449.1 MW`
  - lignite: `18,117.0 MW`
- This constant capacity is the sum of the maximum observed `Installed` value
  per outage-event unit. It is not a time-varying installed-capacity series.
- For 2025, this is problematic for hard coal and lignite because the constant
  registered capacity is above the time-varying 14.1.B production-unit capacity:
  - hard coal: registered capacity is about `1.25x` 14.1.B
  - lignite: registered capacity is about `1.41x` 14.1.B
- Therefore the final builder does not use
  `registered available capacity / registered capacity` as the final availability
  rate for gas, hard coal, or lignite. It uses 14.1.B capacity net of registered
  outage unavailability instead.

A direct live ENTSO-E Transparency Platform check was attempted for 14.1.B, but
the running process initially still had an old process-scope token. After
loading the user-scope `ENTSOE_API` token, live `entsoe-apy` checks succeeded.
The 14.1.B production-unit capacity inputs in this folder were then refreshed
from the live API for 2023-2025.
