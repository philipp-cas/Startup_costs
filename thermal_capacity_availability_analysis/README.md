# Thermal Capacity Availability Analysis

This folder contains standalone diagnostics for deciding which thermal generation
and availability concepts should be used in the start-up-cost workflow.

The intended comparison scope is:

- generation: production-type actual generation versus aggregated unit actual generation
- availability: outage-based available capacity from generation/production-unit events
- capacity: installed capacity, ENTSO-E `14.1.B` production-unit capacity, and derived available capacity

## Generation Source Comparison

`compare_generation_sources.py` compares:

- ENTSO-E `16.1.B&C` actual generation per production type, for example
  `Fossil Gas_Actual`
- ENTSO-E `16.1.A` actual generation per generation unit, aggregated to the
  same production type, when a unit-level file is provided or fetched from the
  UEE ENTSO-E database

Default gas production-type input is read from the ParFUM path configured in
`config/config.yaml`.

Run production-type-only summary:

```powershell
python -B thermal_capacity_availability_analysis\compare_generation_sources.py
```

Run with an existing unit-level file:

```powershell
python -B thermal_capacity_availability_analysis\compare_generation_sources.py --unit-generation-file path\to\unit_generation_16_1_a.csv
```

Fetch unit-level `16.1.A` from the UEE ENTSO-E database:

```powershell
python -B thermal_capacity_availability_analysis\compare_generation_sources.py --fetch-db --save-unit-raw
```

The DB fetch requires `UEE_DB_USER` and `UEE_DB_PASSWORD`.
For German `16.1.A`, `DE_LU` is mapped to the four TSO areas because the unit
series are stored at TSO level in the UEE database.

Outputs are written to:

- `thermal_capacity_availability_analysis/results/diagnostics/`
- `thermal_capacity_availability_analysis/results/logs/`
