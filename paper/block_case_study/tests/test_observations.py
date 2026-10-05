from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluation import evaluate_dispatch
from observations import INDEX_2024, load_observations, test_initial_state, window_mask
from run_calibrated_case_2024 import render_report, score, select_start_cost


class ObservationTests(unittest.TestCase):
    def load(self, frame):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "observations.csv"
            frame.to_csv(path, index=False)
            return load_observations(path, [{"unit_id": "u", "name": "Unit", "nominal_capacity_mw": 100}])

    def fixture(self):
        return pd.DataFrame({"timestamp_utc": ["2023-12-31T23:00:00Z", "2024-01-01T00:00:00Z", "2024-01-01T01:00:00Z"],
                             "block_id": "u", "block_name": "Unit", "generation_mw": [999, np.nan, 105],
                             "capacity_mw": 100, "redispatch": [0, 0, 0], "unavailability": [0, 0, 1]})

    def test_only_2024_and_no_filling_clipping_or_flag_to_off(self):
        frame, audit = self.load(self.fixture())
        self.assertTrue(frame.index.equals(INDEX_2024))
        self.assertTrue(np.isnan(frame.generation_mw.iloc[0]))
        self.assertEqual(frame.generation_mw.iloc[1], 105)
        self.assertTrue(np.isnan(frame.generation_mw.iloc[2]))
        self.assertTrue(pd.isna(frame.redispatch.iloc[2]))
        self.assertEqual(audit.generation_above_capacity_hours.iloc[0], 1)
        self.assertEqual(audit.source_rows.iloc[0], 2)
        self.assertEqual(audit.generation_ge_2_during_unavailability_hours.iloc[0], 1)

    def test_duplicate_2024_observations_rejected(self):
        frame = self.fixture()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.load(pd.concat([frame, frame.iloc[[1]]]))

    def test_naive_timestamp_and_invalid_flag_rejected(self):
        frame = self.fixture()
        frame.loc[1, "timestamp_utc"] = "2024-01-01T00:00:00"
        with self.assertRaisesRegex(ValueError, "timezone"):
            self.load(frame)
        frame = self.fixture()
        frame.loc[1, "redispatch"] = 2
        with self.assertRaisesRegex(ValueError, "redispatch"):
            self.load(frame)

    def test_test_events_do_not_remove_training_cycle(self):
        idx = pd.date_range("2024-06-30T21:00Z", periods=6, freq="h")
        frame = pd.DataFrame({"generation_mw": [0, 10, 10, 10, 10, 0],
                              "redispatch": [0, 0, 0, 1, 0, 0], "unavailability": 0}, index=idx)
        before = frame.iloc[:3]
        mask = window_mask(before, pd.Series(0, index=before.index), boundary_hours=0)
        self.assertEqual(mask.tolist(), [True, True, True])
        full_mask = window_mask(frame, pd.Series(0, index=idx), boundary_hours=0)
        self.assertFalse(full_mask.iloc[2])

    def test_unknown_flags_and_event_only_restrictions_are_excluded(self):
        idx = pd.date_range("2024-01-01", periods=4, freq="h", tz="UTC")
        frame = pd.DataFrame({"generation_mw": 0, "redispatch": [0, 0, 0, 0],
                              "unavailability": pd.array([0, pd.NA, 0, 1], dtype="Int8")}, index=idx)
        mask = window_mask(frame, pd.Series([0, 0, 1, 0], index=idx), boundary_hours=0)
        self.assertEqual(mask.tolist(), [True, False, False, False])

    def test_test_initial_state_does_not_backfill_training_gap(self):
        idx = pd.date_range("2024-06-30T22:00Z", periods=2, freq="h")
        initial, reason = test_initial_state(pd.Series([10, np.nan], index=idx), fallback=0)
        self.assertEqual(initial, 0)
        self.assertIn("unknown", reason)
        self.assertEqual(test_initial_state(pd.Series([0, 10], index=idx))[0], 1)

    def test_selection_uses_score_and_lower_cost_tie_break(self):
        scores = pd.DataFrame({"startup_cost_eur_per_mw": [80, 0, 20], "mae_mw": [1., 5., 1.]})
        self.assertEqual(select_start_cost(scores), 20)
        with self.assertRaisesRegex(ValueError, "No valid training"):
            select_start_cost(scores.assign(mae_mw=np.nan))

    def test_fractional_periods_are_reported_as_hours(self):
        idx = pd.date_range("2024-01-01", periods=3, freq="30min", tz="UTC")
        actual = pd.Series([0., 10., 0.], index=idx)
        dispatch = pd.DataFrame({"online": [0, 1, 0], "power_mw": [0., 10., 0.]}, index=idx)
        metrics = evaluate_dispatch(actual, dispatch, pd.Series([True, True, False], index=idx), step_hours=.5)
        self.assertEqual(metrics["n_valid_hours"], 1.)
        self.assertEqual(metrics["n_excluded_hours"], .5)

    def test_empty_sample_is_reported_without_invented_fit(self):
        idx = pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC")
        result = score(pd.Series([0., 0.], index=idx), pd.DataFrame(index=idx), pd.Series(False, index=idx))
        self.assertEqual(result["status"], "no_valid_observations")
        self.assertTrue(np.isnan(result["mae_mw"]))

    def test_report_keeps_unit_without_calibration(self):
        selected = pd.DataFrame([{"unit_id": "u", "unit_name": "Test unit", "training_valid_hours": 0,
            "selected_startup_eur_per_mw": np.nan, "selection_note": "Keine gültigen Trainingsstunden"}])
        metrics = pd.DataFrame([{"unit_id": "u", "window": "test", "sample": "primary",
            "variant": variant, "n_valid_hours": 100, "mae_mw": error, "f1": .5}
            for variant, error in [("without_startup", 10.), ("fixed_startup", 12.), ("selected_startup", np.nan)]])
        with tempfile.TemporaryDirectory() as directory:
            render_report(Path(directory), pd.DataFrame(), selected, metrics)
            report = (Path(directory) / "report.md").read_text(encoding="utf-8")
        self.assertIn("Test unit", report)
        self.assertIn("Keine gültigen Trainingsstunden", report)
        self.assertIn("| — | 10.00 | 12.00 | — |", report)


if __name__ == "__main__":
    unittest.main()
