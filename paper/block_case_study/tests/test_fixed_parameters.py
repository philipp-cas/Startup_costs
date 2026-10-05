import itertools
import json
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fixed_parameters import cost_inputs, resolve_units
from observations import window_mask
from optimization import optimize_dispatch
from run_case_study_2024 import make_comparison


def series(values, hours=1):
    return pd.Series(values, index=pd.date_range("2024-01-01", periods=len(values),
                     freq=pd.Timedelta(hours=hours), tz="UTC"), dtype=float)


class PrescribedParameterTests(unittest.TestCase):
    def config(self):
        return {"efficiency_full": .6, "efficiency_minimum": .5, "minimum_load_fraction": .3,
                "startup_full_load_hours": 1, "variable_om_eur_per_mwh": 2, "initial_online": 0,
                "units": [{"unit_id": "u", "name": "Unit", "nominal_capacity_mw": 100}]}

    def test_common_parameters_and_hand_calculated_cost_points(self):
        config = self.config()
        unit = resolve_units(config)[0]
        self.assertEqual(unit["minimum_load_mw"], 30)
        costs = cost_inputs(series([30, 60]), unit, config)
        # At thermal cost 30: full-load cost 100*(30/.6+2)=5200 EUR/h;
        # minimum-load cost 30*(30/.5+2)=1860 EUR/h.
        np.testing.assert_allclose(costs.full_load_cost_eur_per_hour, [5200, 10200])
        np.testing.assert_allclose(costs.minimum_load_cost_eur_per_hour, [1860, 3660])
        np.testing.assert_allclose(costs.prescribed_startup_cost_eur, [5200, 10200])
        np.testing.assert_allclose(costs.prescribed_startup_cost_eur_per_mw, [52, 102])
        np.testing.assert_allclose(costs.marginal_cost_eur_per_mwh*30+costs.no_load_cost_eur_per_hour,
                                   costs.minimum_load_cost_eur_per_hour)

    def test_one_full_load_hour_not_one_subhourly_step_or_derated_hour(self):
        config = self.config()
        unit = resolve_units(config)[0]
        costs = cost_inputs(series([30], hours=.25), unit, config)
        result = optimize_dispatch(series([1000], hours=.25),
            marginal_cost=costs.marginal_cost_eur_per_mwh, no_load_cost=costs.no_load_cost_eur_per_hour,
            nominal_capacity_mw=100, minimum_load_mw=30,
            startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
            available_capacity=50, step_hours=.25)
        self.assertEqual(result.dispatch.start.iloc[0], 1)
        self.assertEqual(result.dispatch.startup_cost_eur.iloc[0], 5200)

    def test_changed_start_cost_can_change_optimal_start_hour(self):
        prices = series([9, 30])
        result = optimize_dispatch(prices, marginal_cost=10, nominal_capacity_mw=1,
            minimum_load_mw=.5, startup_cost_eur_per_mw=series([1, 100]))
        np.testing.assert_allclose(result.dispatch.power_mw, [.5, 1])
        np.testing.assert_allclose(result.dispatch.startup_cost_eur, [1, 0])
        self.assertAlmostEqual(result.summary["objective_eur"], 18.5)
        self.assertIsNone(result.summary["startup_cost_eur_per_start"])
        self.assertEqual(result.summary["startup_cost_mode"], "time_varying")

    def test_constant_series_and_scalar_agree(self):
        kwargs = {"marginal_cost": 10, "nominal_capacity_mw": 1, "minimum_load_mw": .5}
        fixed = optimize_dispatch(series([16, 8, 16]), startup_cost_eur_per_mw=10, **kwargs)
        hourly = optimize_dispatch(series([16, 8, 16]), startup_cost_eur_per_mw=series([10, 10, 10]), **kwargs)
        pd.testing.assert_frame_equal(fixed.dispatch, hourly.dispatch)

    def test_invalid_start_cost_series_rejected(self):
        for startup, message in [(series([1, np.nan]), "missing"), (series([1, -2]), "nonnegative"),
                                 (series([1]), "same index")]:
            with self.assertRaisesRegex(ValueError, message):
                optimize_dispatch(series([20, 20]), marginal_cost=10, nominal_capacity_mw=1,
                                  minimum_load_mw=.5, startup_cost_eur_per_mw=startup)

    def test_varying_costs_match_independent_enumeration(self):
        rng = np.random.default_rng(916)
        for _ in range(15):
            prices, fuel, startup = rng.uniform(-5, 40, (3, 4))
            fuel, startup = abs(fuel), abs(startup)
            cap = rng.choice([0, .2, .7, 1.], 4)
            initial = int(rng.integers(0, 2))
            result = optimize_dispatch(series(prices), marginal_cost=series(fuel), no_load_cost=2,
                nominal_capacity_mw=1, minimum_load_mw=.3, startup_cost_eur_per_mw=series(startup),
                available_capacity=series(cap), initial_online=initial)
            profits = []
            for actions in itertools.product([0, 1, 2], repeat=4):
                previous, profit = initial, 0.
                for t, action in enumerate(actions):
                    if action and cap[t] < .3:
                        profit = -np.inf
                        break
                    online = int(action > 0)
                    power = 0 if not online else (.3 if action == 1 else cap[t])
                    profit += (prices[t]-fuel[t])*power - 2*online - startup[t]*int(online and not previous)
                    previous = online
                profits.append(profit)
            self.assertAlmostEqual(result.summary["objective_eur"], max(profits), places=8)

    def test_annual_mask_has_no_midyear_boundary_cut(self):
        idx = pd.date_range("2024-01-01", "2025-01-01", freq="h", inclusive="left", tz="UTC")
        frame = pd.DataFrame({"generation_mw": 0, "redispatch": 0, "unavailability": 0}, index=idx)
        mask = window_mask(frame, pd.Series(0, index=idx), boundary_hours=24)
        self.assertEqual(mask.sum(), 8784-48)
        self.assertTrue(mask.loc["2024-06-30":"2024-07-01"].all())

    def test_comparison_uses_same_sample_and_does_not_select_parameters(self):
        frame = pd.DataFrame([{"unit_id": "u", "unit_name": "Unit", "variant": variant,
            "sample": "primary", "n_valid_hours": 100, "mae_mw": mae, "f1": .5}
            for variant, mae in [("without_startup", 10.), ("with_startup", 8.)]])
        result = make_comparison(frame)
        self.assertEqual(result.mae_improvement_percent.iloc[0], 20)
        self.assertFalse(any("selected" in col for col in result))
        frame.loc[1, "n_valid_hours"] = 101
        with self.assertRaisesRegex(ValueError, "same evaluation"):
            make_comparison(frame)


if __name__ == "__main__":
    unittest.main()
