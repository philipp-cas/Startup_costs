from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dispatch_error_attribution import attribute_errors


class ErrorAttributionTests(unittest.TestCase):
    def classify(self, a, m, valid=None):
        ix = pd.date_range("2024-01-01", periods=len(a), freq="h", tz="UTC")
        return attribute_errors(pd.Series(a, index=ix), pd.Series(m, index=ix),
                                pd.Series([True]*len(a) if valid is None else valid, index=ix))

    def test_timing_and_bridged_pause_are_disjoint(self):
        table, d = self.classify([0,0,100,0,100,0,0], [0,100,100,100,100,100,0])
        self.assertEqual(d.category.tolist(), ["both_offline", "early_start", "both_online_equal", "bridged_pause",
                                              "both_online_equal", "late_stop", "both_offline"])
        self.assertAlmostEqual(table.mae_contribution_mw.sum(), 300/7)
        self.assertEqual(table.hours.sum(), 7)
        _, reverse = self.classify([0,100,100,100,100,100,0], [0,0,100,0,100,0,0])
        self.assertEqual(reverse.category.iloc[1], "late_start")
        self.assertEqual(reverse.category.iloc[3], "interrupted_run")
        self.assertEqual(reverse.category.iloc[5], "early_stop")

    def test_complete_nonoverlapping_runs_and_power_errors(self):
        table, d = self.classify([0,0,0,100,0,100,100,2], [0,100,0,0,0,120,80,0])
        self.assertEqual(d.category.iloc[1], "extra_run")
        self.assertEqual(d.category.iloc[3], "missed_run")
        self.assertEqual(d.category.iloc[5], "both_online_high")
        self.assertEqual(d.category.iloc[6], "both_online_low")
        self.assertEqual(d.category.iloc[7], "both_offline")
        self.assertAlmostEqual(table.mae_contribution_mw.sum(), 242/8)

    def test_gaps_do_not_create_events_or_zero_fill_observations(self):
        table, d = self.classify([0,100,np.nan,0,0], [0,100,100,100,0], [True,True,False,True,True])
        self.assertEqual(d.category.iloc[3], "boundary_false_online")
        self.assertEqual(d.category.iloc[2], "excluded")
        self.assertTrue(np.isnan(d.absolute_error_mw.iloc[2]))
        self.assertAlmostEqual(table.mae_contribution_mw.sum(), 25.)
        self.assertEqual(table.loc[table.category.eq('late_stop'), 'hours'].item(), 0)


if __name__ == "__main__":
    unittest.main()
