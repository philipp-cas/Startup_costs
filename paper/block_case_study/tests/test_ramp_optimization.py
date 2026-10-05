import itertools
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ramp_optimization import optimize_mso_transitions


class RampTests(unittest.TestCase):
    def test_matches_exhaustive_schedules_with_outages_and_partial_capacity(self):
        prices = np.array([80., 110., 5., 95., -10.])
        ix = pd.date_range("2024-01-01", periods=5, freq="h", tz="UTC")
        for mode, caps, initial in itertools.product(
                ["startup_mso", "startup_shutdown_mso"],
                [[1., 1., 1., 1., 1.], [1., .3, 0., .7, 1.]], [0, 1]):
            with self.subTest(mode=mode, caps=caps, initial=initial):
                startup = np.array([5., 8., 9., 4., 6.])
                best = -np.inf
                for path in itertools.product(range(3), repeat=5):
                    prev, profit, feasible = initial, 0., True
                    for t, state in enumerate(path):
                        if ((state > 0 and caps[t] < .3) or (state == 2 and caps[t] <= .3)
                                or (prev == 0 and state == 2)
                                or (mode == "startup_shutdown_mso" and prev == 2 and state == 0 and caps[t] >= .3)):
                            feasible = False
                            break
                        q = [0., .3, caps[t]][state]
                        profit += (prices[t] - 30.) * q - 4. * (state > 0) - startup[t] * (prev == 0 and state > 0)
                        prev = state
                    if feasible:
                        best = max(best, profit + (3. if path[-1] > 0 else 1.))
                result = optimize_mso_transitions(pd.Series(prices, index=ix), mode=mode,
                    marginal_cost=30., no_load_cost=4., nominal_capacity_mw=1., minimum_load_mw=.3,
                    startup_cost_eur_per_mw=pd.Series(startup, index=ix), available_capacity=pd.Series(caps, index=ix),
                    initial_online=initial, terminal_value_online_eur=3., terminal_value_offline_eur=1.)
                self.assertAlmostEqual(result.summary["objective_eur"], best)

    def test_peak_is_bracketed_by_mso(self):
        ix = pd.date_range("2024-01-01", periods=4, freq="h", tz="UTC")
        result = optimize_mso_transitions(pd.Series([50., 200., 0., -100.], index=ix),
            marginal_cost=10., no_load_cost=0., nominal_capacity_mw=1., minimum_load_mw=.3,
            startup_cost_eur_per_mw=0.)
        self.assertEqual(result.dispatch.power_mw.tolist(), [.3, 1., .3, 0.])
        self.assertEqual(result.summary["starts"], 1)

    def test_forced_outage_can_interrupt_full_load(self):
        ix = pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC")
        result = optimize_mso_transitions(pd.Series([100., 100., 100.], index=ix),
            marginal_cost=0., nominal_capacity_mw=1., minimum_load_mw=.3,
            startup_cost_eur_per_mw=0., available_capacity=pd.Series([1., 1., 0.], index=ix))
        self.assertEqual(result.dispatch.power_mw.tolist(), [.3, 1., 0.])
        self.assertEqual(result.summary["forced_direct_shutdowns"], 1)


if __name__ == "__main__":
    unittest.main()
