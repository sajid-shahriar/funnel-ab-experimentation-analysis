"""Unit tests for Stage 2 A/B cleaning, SRM testing, hypothesis tests, CIs, and power."""

from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from src.data_prep import clean_ab_data
from src.experiment_stats import compute_experiment_stats


def _make_ab_df(n_control: int, conv_control: int, n_treatment: int, conv_treatment: int) -> pd.DataFrame:
    control_rows = [
        {"user_id": f"c_{i}", "variant": "control", "converted": 1 if i < conv_control else 0}
        for i in range(n_control)
    ]
    treatment_rows = [
        {"user_id": f"t_{i}", "variant": "treatment", "converted": 1 if i < conv_treatment else 0}
        for i in range(n_treatment)
    ]
    return pd.DataFrame(control_rows + treatment_rows)


class TestExperimentStats(unittest.TestCase):
    """Verify A/B data hygiene, SRM checks, Z-test, Chi-square, CIs, and power calculations."""

    def test_clean_ab_data_removes_misaligned_and_duplicate_rows(self) -> None:
        raw = pd.DataFrame(
            [
                {"user_id": 1, "timestamp": "2017-01-01 00:00:00", "group": "control", "landing_page": "old_page", "converted": 0},
                {"user_id": 2, "timestamp": "2017-01-01 00:01:00", "group": "control", "landing_page": "new_page", "converted": 1},
                {"user_id": 3, "timestamp": "2017-01-01 00:02:00", "group": "treatment", "landing_page": "old_page", "converted": 0},
                {"user_id": 4, "timestamp": "2017-01-01 00:03:00", "group": "treatment", "landing_page": "new_page", "converted": 1},
                {"user_id": 4, "timestamp": "2017-01-01 00:04:00", "group": "treatment", "landing_page": "new_page", "converted": 0},
            ]
        )
        cleaned, audit = clean_ab_data(raw)
        self.assertEqual(audit["ab_raw_rows"], 5)
        self.assertEqual(audit["ab_misaligned_removed"], 2)
        self.assertEqual(audit["ab_duplicates_removed"], 1)
        self.assertEqual(audit["ab_clean_users"], 2)
        self.assertEqual(set(cleaned["variant"]), {"control", "treatment"})

    def test_significant_lift_no_srm(self) -> None:
        ab_df = _make_ab_df(n_control=10_000, conv_control=1_000, n_treatment=10_000, conv_treatment=1_200)
        stats = compute_experiment_stats(ab_df)

        self.assertFalse(stats.srm_detected)
        self.assertAlmostEqual(stats.srm_p_value, 1.0)
        self.assertAlmostEqual(stats.control_rate, 0.10)
        self.assertAlmostEqual(stats.treatment_rate, 0.12)
        self.assertAlmostEqual(stats.absolute_lift, 0.02)
        self.assertAlmostEqual(stats.relative_lift, 0.20)
        self.assertLess(stats.p_value, 0.001)
        self.assertLess(stats.chi2_p_value, 0.001)
        self.assertLess(stats.control_ci_low, stats.control_rate)
        self.assertGreater(stats.control_ci_high, stats.control_rate)
        self.assertLess(stats.diff_ci_low, stats.absolute_lift)
        self.assertGreater(stats.diff_ci_high, stats.absolute_lift)
        self.assertGreater(stats.achieved_power, 0.80)
        self.assertIsNotNone(stats.required_sample_size_per_group)

    def test_srm_detected_on_skewed_split(self) -> None:
        ab_df = _make_ab_df(n_control=6_000, conv_control=600, n_treatment=4_000, conv_treatment=480)
        stats = compute_experiment_stats(ab_df, srm_alpha=0.01)

        self.assertTrue(stats.srm_detected)
        self.assertLess(stats.srm_p_value, 0.01)

    def test_zero_effect_size_handles_power_cleanly(self) -> None:
        ab_df = _make_ab_df(n_control=1_000, conv_control=100, n_treatment=1_000, conv_treatment=100)
        stats = compute_experiment_stats(ab_df)

        self.assertEqual(stats.effect_size_h, 0.0)
        self.assertIsNone(stats.required_sample_size_per_group)
        self.assertTrue(np.isclose(stats.p_value, 1.0))


if __name__ == "__main__":
    unittest.main()
