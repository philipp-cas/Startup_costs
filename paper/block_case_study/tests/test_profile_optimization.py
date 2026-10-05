import itertools
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profile_optimization import optimize_phase_profiles


class ProfileTests(unittest.TestCase):
    def test_single_hour_profile_matches_independent_exhaustive_schedules(self):
        # OFF, MIN, MAX, START, STOP; independently specified transition graph.
        links = {0: {0, 3}, 1: {1, 2, 4}, 2: {1, 2, 4}, 3: {1, 2}, 4: {0}}
        prices = [25., 90., -30., 15., 5.]
        ix = pd.date_range("2024-01-01", periods=5, freq="h", tz="UTC")
        for capacity in [[1.]*5, [1., 1., 0., .5, 1.]]:
            best = -np.inf
            for sequence in itertools.product(range(5), repeat=5):
                prev, objective, feasible = 0, 0., True
                for t, state in enumerate(sequence):
                    if (capacity[t] < .3 and state != 0) or (capacity[t] >= .3 and state not in links[prev]):
                        feasible = False
                        break
                    q = min([0., .3, 1., .15, .15][state], capacity[t])
                    objective += (prices[t]-10.)*q - 2.*(state>0) - 5.*(prev==0 and state>0)
                    prev = state
                if feasible:
                    best = max(best, objective)
            result = optimize_phase_profiles(pd.Series(prices,index=ix), start_profile=(.15,), stop_profile=(.15,),
                nominal_capacity_mw=1., minimum_load_mw=.3, marginal_cost=10., no_load_cost=2.,
                startup_cost_eur_per_mw=5., available_capacity=pd.Series(capacity,index=ix))
            self.assertAlmostEqual(result.summary["objective_eur"], best)

    def test_two_hour_startup_and_shutdown(self):
        ix = pd.date_range("2024-01-01", periods=6, freq="h", tz="UTC")
        result = optimize_phase_profiles(pd.Series([50.,100.,300.,50.,-20.,-500.],index=ix),
            nominal_capacity_mw=1., minimum_load_mw=.3, marginal_cost=0., startup_cost_eur_per_mw=0.)
        self.assertEqual(result.dispatch.power_mw.tolist(), [.15,.75,1.,.75,.15,0.])
        self.assertEqual(result.summary["starts"], 1)


if __name__ == "__main__":
    unittest.main()
