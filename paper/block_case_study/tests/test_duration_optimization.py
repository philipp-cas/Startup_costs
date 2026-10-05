import itertools
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from duration_optimization import optimize_durations, optimize_rolling
from optimization import optimize_dispatch
from ramp_optimization import optimize_mso_transitions
from downtime_optimization import optimize_downtime_startup


class DurationTests(unittest.TestCase):
    def setUp(self):
        self.ix = pd.date_range("2024-01-01", periods=7, freq="h", tz="UTC")
        self.price = pd.Series([70., 100., -40., -20., 90., 120., -50.], index=self.ix)
        self.kw = dict(nominal_capacity_mw=1., minimum_load_mw=.3,
                       marginal_cost=20., no_load_cost=3., startup_cost_eur_per_mw=25.)

    def test_reproduces_existing_solvers(self):
        for mode, solver in [("unrestricted", optimize_dispatch), ("mso", optimize_mso_transitions)]:
            for charge in [0., 25.]:
                kw = {**self.kw, "startup_cost_eur_per_mw": charge}
                a = solver(self.price, **kw)
                b = optimize_durations(self.price, transition_mode=mode, **kw)
                np.testing.assert_allclose(a.dispatch.power_mw, b.dispatch.power_mw)
                self.assertAlmostEqual(a.summary["objective_eur"], b.summary["objective_eur"])
            kw = dict(**self.kw, hot_multiplier=.25, warm_multiplier=.5, cold_multiplier=1.,
                      hot_hours=1, warm_hours=3, transition_mode=mode)
            a = optimize_downtime_startup(self.price, **kw)
            b = optimize_durations(self.price, **kw)
            np.testing.assert_allclose(a.dispatch.power_mw, b.dispatch.power_mw)
            self.assertAlmostEqual(a.summary["objective_eur"], b.summary["objective_eur"])

    def test_independent_exhaustive_enumeration(self):
        for mode, up, down, outage, initial in itertools.product(
                ["unrestricted", "mso"], [1, 3], [1, 2], [False, True], [(0, 4), (2, 1)]):
            caps = [1., 1., 0. if outage else 1., .5, 1., 1., 1.]
            best = -np.inf
            for path in itertools.product(range(3), repeat=7):
                prev, age = initial
                objective, feasible = 0., True
                for t, action in enumerate(path):
                    forced = caps[t] < .3
                    if action and forced:
                        feasible = False
                    if not prev and action and (age < down or (mode == "mso" and action == 2)):
                        feasible = False
                    if prev and not action and not forced and (age < up or (mode == "mso" and prev == 2)):
                        feasible = False
                    if not feasible:
                        break
                    q = [0., .3, caps[t]][action]
                    factor = .25 if age <= 1 else (.5 if age <= 3 else 1.)
                    objective += (self.price.iloc[t]-20.)*q-3.*bool(action)-25.*factor*(not prev and bool(action))
                    age = age+1 if bool(prev) == bool(action) else 1
                    prev = action
                if feasible:
                    objective += 7. if path[-1] else -2.
                    best = max(best, objective)
            result = optimize_durations(self.price, **self.kw, minimum_up_hours=up,
                        minimum_down_hours=down, transition_mode=mode, initial_state=initial,
                        available_capacity=pd.Series(caps, index=self.ix), hot_hours=1, warm_hours=3,
                        hot_multiplier=.25, warm_multiplier=.5, terminal_value_online_eur=7.,
                        terminal_value_offline_eur=-2.)
            self.assertAlmostEqual(result.summary["objective_eur"], best, places=7)

    def test_rolling_carries_unfulfilled_run_and_shutdown_ramp(self):
        price = pd.Series([0., 200., -50., -50., 0., 200., -50.], index=self.ix)
        result = optimize_rolling(price, lookahead_hours=2, advance_hours=2,
                                  minimum_up_hours=3, minimum_down_hours=2, **self.kw)
        # Start in final hour of first window obliges two further ON hours.
        np.testing.assert_array_equal(result.dispatch.online.iloc[:4], [0, 1, 1, 1])
        kw = dict(**self.kw, transition_mode="mso", minimum_up_hours=2,
                  minimum_down_hours=2, hot_multiplier=.25, warm_multiplier=.5,
                  hot_hours=1, warm_hours=3)
        full = optimize_durations(self.price, **kw)
        # Every window sees the same final time; reoptimization must reproduce
        # full-horizon decisions including MAX state and capped offline duration.
        rolling = optimize_rolling(self.price, lookahead_hours=7, advance_hours=2, **kw)
        np.testing.assert_allclose(full.dispatch.power_mw, rolling.dispatch.power_mw)
        np.testing.assert_allclose(full.dispatch.startup_cost_eur, rolling.dispatch.startup_cost_eur)


if __name__ == "__main__":
    unittest.main()
