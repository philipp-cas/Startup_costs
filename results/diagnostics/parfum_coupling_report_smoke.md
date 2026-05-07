# ParFUM Coupling Report

Smoke test: `True`

## Interpretation

- interpretation: `dynamic_online_capacity`
- ON_FULL treatment: `fixed_generation`
- ON_MSO treatment: `fixed_mso_plus_headroom`

ParFUM is not treated as a model that already solves the start-up-cost problem. The start-up-cost module determines dynamic gas states first; these states are then translated into capacity or generation inputs that can later condition ParFUM market clearing.

## State Mapping

- `OFF`: class capacity is offline and unavailable to the market.
- `ON_MSO`: class contributes fixed MSO generation and, when configured, online headroom.
- `ON_FULL`: class contributes fixed full generation by default, or online capacity when configured.

## Headline Diagnostics

- average_online_gas_capacity_MW: 17302.5274
- average_offline_gas_capacity_MW: 10978.1924
- average_mso_generation_MW: 2713.2313
- average_online_headroom_MW: 6330.8731
- share_flexible_capacity_online: 0.6101
- share_flexible_capacity_offline: 0.3899
- share_hours_zero_online_capacity: 0.2262
- average_startup_module_generation_MW: 10971.6543
- average_total_generation_with_mustrun_MW: 13285.6893
- average_observed_gas_generation_MW: 5844.9331
- average_original_available_gas_capacity_MW: 30594.7548

## Validation Checks

- negative_capacity_or_generation_values: 0
- online_plus_offline_capacity_identity_violations: 0
- mso_generation_exceeds_online_capacity: 0
- negative_online_headroom: 0
- non_finite_total_generation_with_mustrun: 0
- mso_generation_exceeds_observed_gas_generation: 47

## Fixed-Point Placeholder

Future fixed-point algorithm:

1. Start with observed prices or ParFUM baseline prices.
2. Run the start-up-cost module to determine dynamic gas states.
3. Export dynamic gas states to ParFUM-compatible inputs.
4. Run ParFUM market clearing.
5. Obtain new prices.
6. Re-run the start-up-cost module with updated prices.
7. Iterate until prices and gas states converge.
