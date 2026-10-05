from __future__ import annotations

import itertools
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from availability import availability_from_events
from evaluation import evaluate_dispatch, evaluation_mask, observed_online_state
from optimization import affine_costs_from_efficiencies, optimize_dispatch


def series(values, step=1.0):
    return pd.Series(values, index=pd.date_range("2024-01-01", periods=len(values),
                                               freq=pd.Timedelta(hours=step), tz="UTC"), dtype=float)


def solve(prices, **kwargs):
    config = dict(marginal_cost=10., nominal_capacity_mw=1., minimum_load_mw=.5,
                  startup_cost_eur_per_mw=10.)
    config.update(kwargs)
    return optimize_dispatch(series(prices, config.get("step_hours", 1.0)), **config)


class OptimizationTests(unittest.TestCase):
    def test_two_profit_windows_can_jointly_cover_startup(self):
        result = solve([16, 8, 16])
        self.assertEqual(result.dispatch.power_mw.tolist(), [1., .5, 1.])
        self.assertEqual(result.summary["starts"], 1)
        self.assertAlmostEqual(result.summary["objective_eur"], 1.)

    def test_short_profitable_window_does_not_pay_for_start(self):
        result = solve([16])
        self.assertEqual(result.dispatch.online.tolist(), [0])
        self.assertEqual(result.summary["objective_eur"], 0.)

    def test_starts_only_from_off_not_when_changing_output(self):
        result = solve([20, 9, 20], startup_cost_eur_per_mw=5)
        self.assertEqual(result.dispatch.power_mw.tolist(), [1., .5, 1.])
        self.assertEqual(result.dispatch.start.tolist(), [1, 0, 0])
        self.assertEqual(result.dispatch.startup_cost_eur.sum(), 5.)

    def test_terminal_loss_does_not_trigger_spurious_ride_through(self):
        result = solve([30, 9])
        self.assertEqual(result.dispatch.power_mw.tolist(), [1., 0.])
        self.assertEqual(result.summary["objective_eur"], 10.)

    def test_initially_online_does_not_pay_a_startup(self):
        result = solve([16], initial_online=1)
        self.assertEqual(result.summary["starts"], 0)
        self.assertEqual(result.summary["objective_eur"], 6.)

    def test_final_hour_online_is_not_artificially_shutdown(self):
        result = solve([30])
        self.assertEqual(result.summary["final_online"], 1)
        self.assertEqual(result.summary["shutdowns"], 0)

    def test_explicit_terminal_value(self):
        result = solve([9], initial_online=1, terminal_value_online_eur=3.)
        self.assertEqual(result.summary["final_online"], 1)
        self.assertAlmostEqual(result.summary["objective_eur"], 2.5)

    def test_forced_outage_requires_new_start_afterwards(self):
        result = solve([30, 30, 30], available_capacity=series([1, 0, 1]))
        self.assertEqual(result.dispatch.power_mw.tolist(), [1., 0., 1.])
        self.assertEqual(result.dispatch.start.tolist(), [1, 0, 1])
        self.assertEqual(result.dispatch.shutdown.tolist(), [0, 1, 0])

    def test_partial_availability_and_minimum_load(self):
        result = solve([30, 30, 30], available_capacity=series([1., .75, .25]),
                       startup_cost_eur_per_mw=0.)
        self.assertEqual(result.dispatch.power_mw.tolist(), [1., .75, 0.])

    def test_start_cost_uses_nominal_mw_and_is_not_scaled_by_dt(self):
        result = solve([50], nominal_capacity_mw=10, minimum_load_mw=2,
                       available_capacity=5, startup_cost_eur_per_mw=2., step_hours=.25)
        self.assertEqual(result.dispatch.startup_cost_eur.iloc[0], 20.)
        self.assertEqual(result.summary["generation_mwh"], 1.25)
        self.assertEqual(result.summary["objective_eur"], 30.)

    def test_zero_start_cost_is_static_online_profit_benchmark(self):
        result = solve([9, 10, 11, 13], startup_cost_eur_per_mw=0., no_load_cost=2.)
        self.assertEqual(result.dispatch.power_mw.tolist(), [0., 0., 0., 1.])

    def test_deterministic_ties_preserve_state(self):
        self.assertEqual(solve([10], startup_cost_eur_per_mw=0).dispatch.online.iloc[0], 0)
        self.assertEqual(solve([10], initial_online=1).dispatch.power_mw.iloc[0], .5)

    def test_cost_mapping_reproduces_both_legacy_cost_points(self):
        thermal = series([20., 50.])
        costs = affine_costs_from_efficiencies(thermal, nominal_capacity_mw=100,
            minimum_load_mw=40, efficiency_full=.6, efficiency_minimum=.54,
            variable_om_eur_per_mwh=2.)
        for q, eta in [(40, .54), (100, .6)]:
            np.testing.assert_allclose(costs.marginal_cost_eur_per_mwh * q
                                       + costs.no_load_cost_eur_per_hour, (thermal / eta + 2) * q)
        self.assertTrue((costs.no_load_cost_eur_per_hour > 0).all())

    def test_missing_inputs_and_time_gaps_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            solve([20, np.nan, 20])
        with self.assertRaisesRegex(ValueError, "Irregular"):
            optimize_dispatch(series([20, 20, 20]).iloc[[0, 2]], marginal_cost=10,
                nominal_capacity_mw=1, minimum_load_mw=.5, startup_cost_eur_per_mw=1)
        with self.assertRaisesRegex(ValueError, "same index"):
            solve([20, 20], marginal_cost=series([10]))
        with self.assertRaisesRegex(ValueError, "Available capacity"):
            solve([20], available_capacity=2.)

    def test_matches_exhaustive_enumeration(self):
        rng = np.random.default_rng(2024)
        for _ in range(35):
            n = 5
            prices = series(rng.uniform(-5, 35, n))
            c = series(rng.uniform(4, 12, n))
            b = series(rng.uniform(0, 3, n))
            cap = series(rng.choice([0., .25, .75, 1.], n))
            startup = float(rng.uniform(0, 10))
            initial = int(rng.integers(0, 2))
            terminal = rng.uniform(-2, 4, 2)
            result = optimize_dispatch(prices, marginal_cost=c, no_load_cost=b,
                nominal_capacity_mw=1, minimum_load_mw=.5, startup_cost_eur_per_mw=startup,
                available_capacity=cap, initial_online=initial,
                terminal_value_offline_eur=terminal[0], terminal_value_online_eur=terminal[1])
            best = -np.inf
            for actions in itertools.product([0, 1, 2], repeat=n):
                previous = initial
                profit = 0.
                for t, a in enumerate(actions):
                    if a and cap.iloc[t] < .5:
                        profit = -np.inf
                        break
                    on = int(a > 0)
                    q = 0. if not on else (.5 if a == 1 else cap.iloc[t])
                    profit += ((prices.iloc[t] - c.iloc[t]) * q - b.iloc[t] * on
                               - startup * (on == 1 and previous == 0))
                    previous = on
                best = max(best, profit + terminal[previous])
            self.assertAlmostEqual(result.summary["objective_eur"], best, places=9)
            difference = result.values.online_state_value_difference_eur
            self.assertTrue((difference >= -1e-10).all())
            self.assertTrue((difference <= startup + 1e-10).all())


class EvaluationTests(unittest.TestCase):
    def test_excluded_hours_do_not_dilute_mae_or_inflate_accuracy(self):
        actual = series([100, 100, 100, 100])
        dispatch = pd.DataFrame({"power_mw": 0., "online": 0}, index=actual.index)
        valid = pd.Series([True, False, False, False], index=actual.index)
        result = evaluate_dispatch(actual, dispatch, valid)
        self.assertEqual(result["mae_mw"], 100.)
        self.assertEqual(result["n_valid_hours"], 1)
        self.assertEqual(result["tn"], 0)
        self.assertEqual(result["accuracy"], 0.)
        self.assertEqual(result["f1"], 0.)

    def test_missing_generation_never_counts_as_off(self):
        actual = series([np.nan, 0, 3, 0])
        flags = pd.Series(0, index=actual.index)
        valid = evaluation_mask(actual, flags, flags)
        self.assertEqual(valid.tolist(), [False, True, True, True])
        self.assertTrue(pd.isna(observed_online_state(actual).iloc[0]))

    def test_subthreshold_after_gap_is_unknown(self):
        observed = observed_online_state(series([0, 3, 1, np.nan, 1, 0]))
        self.assertEqual(observed.iloc[:3].tolist(), [0, 1, 1])
        self.assertTrue(observed.iloc[3:5].isna().all())

    def test_event_excludes_affected_cycle_but_is_not_dispatch_constraint(self):
        actual = series([0, 100, 100, 0, 100, 0])
        rd = pd.Series([0, 0, 1, 0, 0, 0], index=actual.index, dtype="Int8")
        ua = pd.Series(0, index=actual.index)
        self.assertEqual(evaluation_mask(actual, rd, ua).tolist(), [True, False, False, True, True, True])
        rd.iloc[3] = pd.NA
        self.assertFalse(evaluation_mask(actual, rd, ua).iloc[3])

    def test_transitions_and_durations_do_not_bridge_gaps(self):
        actual = series([0, 3, np.nan, 3, 0, 3, 3, 0])
        dispatch = pd.DataFrame({"power_mw": actual.fillna(0),
                                 "online": actual.fillna(0).gt(0).astype(int)})
        result = evaluate_dispatch(actual, dispatch, pd.Series(True, index=actual.index))
        self.assertEqual(result["observed_starts"], 2)
        self.assertEqual(result["observed_shutdowns"], 2)
        self.assertEqual(result["observed_complete_online_episodes"], 1)
        self.assertEqual(result["observed_mean_online_duration_h"], 2.)

    def test_empty_evaluation_raises(self):
        actual = series([np.nan, np.nan])
        dispatch = pd.DataFrame({"power_mw": 0., "online": 0}, index=actual.index)
        with self.assertRaisesRegex(ValueError, "No valid"):
            evaluate_dispatch(actual, dispatch, pd.Series(True, index=actual.index))


class AvailabilityTests(unittest.TestCase):
    def test_partial_hour_and_overlapping_events(self):
        index = series([0, 0, 0]).index
        events = pd.DataFrame({
            "UnitID": ["u", "u"],
            "DateTime": ["2024-01-01T00:45Z", "2024-01-01T01:00Z"],
            "DateTimeEnd": ["2024-01-01T01:15Z", "2024-01-01T02:00Z"],
            "Available": [60., 0.], "Installed": [100., 100.],
        })
        result = availability_from_events(events, "u", index, 100)
        self.assertEqual(result.available_capacity_mw.tolist(), [60., 0., 100.])
        self.assertEqual(result.registered_event_present.tolist(), [True, True, False])

    def test_invalid_outage_data_is_not_silently_filled(self):
        events = pd.DataFrame({"UnitID": ["u"], "DateTime": ["2024-01-01"],
            "DateTimeEnd": ["2024-01-02"], "Available": [np.nan], "Installed": [100.]})
        with self.assertRaisesRegex(ValueError, "Invalid outage"):
            availability_from_events(events, "u", series([0, 0]).index, 100)


if __name__ == "__main__":
    unittest.main()
