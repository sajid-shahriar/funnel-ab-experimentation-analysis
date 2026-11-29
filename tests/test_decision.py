"""Unit tests for the A/B release gate logic and DECISION_MEMO.md generator."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.decision import evaluate_decision, generate_decision_memo
from src.experiment_stats import ExperimentStats
from src.funnel import FunnelResults


def _make_stats(
    *,
    srm_detected: bool = False,
    srm_p_value: float = 0.90,
    p_value: float = 0.001,
    relative_lift: float = 0.15,
    achieved_power: float = 0.92,
) -> ExperimentStats:
    control_rate = 0.10
    treatment_rate = control_rate * (1.0 + relative_lift)
    absolute_lift = treatment_rate - control_rate
    return ExperimentStats(
        n_control=10_000,
        n_treatment=10_000,
        total_users=20_000,
        control_conversions=1_000,
        treatment_conversions=int(round(10_000 * treatment_rate)),
        control_rate=control_rate,
        treatment_rate=treatment_rate,
        absolute_lift=absolute_lift,
        relative_lift=relative_lift,
        srm_chi2=0.01 if not srm_detected else 50.0,
        srm_p_value=srm_p_value,
        srm_detected=srm_detected,
        z_stat=3.5 if p_value < 0.05 else 0.5,
        p_value=p_value,
        chi2_stat=12.0 if p_value < 0.05 else 0.25,
        chi2_p_value=p_value,
        control_ci_low=0.094,
        control_ci_high=0.106,
        treatment_ci_low=treatment_rate - 0.006,
        treatment_ci_high=treatment_rate + 0.006,
        diff_ci_low=absolute_lift - 0.008,
        diff_ci_high=absolute_lift + 0.008,
        effect_size_h=0.05,
        achieved_power=achieved_power,
        required_sample_size_per_group=6_000,
        required_sample_size_mde_per_group=50_000,
    )


def _dummy_funnel_results() -> FunnelResults:
    overall = pd.DataFrame(
        [
            {"segment_type": "overall", "segment_value": "overall", "step_order": 1, "step_name": "page_view", "prev_step_name": None, "users": 100, "prev_step_users": None, "first_step_users": 100, "step_conversion_rate": 1.0, "dropoff_rate": 0.0, "overall_conversion_rate": 1.0, "is_worst_bottleneck": False},
            {"segment_type": "overall", "segment_value": "overall", "step_order": 2, "step_name": "add_to_cart", "prev_step_name": "page_view", "users": 60, "prev_step_users": 100, "first_step_users": 100, "step_conversion_rate": 0.60, "dropoff_rate": 0.40, "overall_conversion_rate": 0.60, "is_worst_bottleneck": True},
        ]
    )
    by_device = overall.assign(segment_type="device_type", segment_value="mobile")
    by_channel = overall.assign(segment_type="traffic_channel", segment_value="organic")
    bottlenecks = pd.DataFrame(
        [
            {"segment_type": "overall", "segment_value": "overall", "transition": "page_view -> add_to_cart", "from_users": 100, "to_users": 60, "step_conversion_rate": 0.60, "dropoff_rate": 0.40}
        ]
    )
    return FunnelResults(overall=overall, by_device=by_device, by_channel=by_channel, bottlenecks=bottlenecks)


class TestDecisionEngine(unittest.TestCase):
    """Verify SHIP, DO_NOT_SHIP, HOLD_INVESTIGATE_SRM rules and memo rendering."""

    def test_hold_investigate_srm_overrides_positive_lift(self) -> None:
        stats = _make_stats(srm_detected=True, srm_p_value=1e-6, p_value=1e-4, relative_lift=0.25)
        result = evaluate_decision(stats)
        self.assertEqual(result.decision, "HOLD_INVESTIGATE_SRM")

    def test_ship_when_significant_and_above_mde(self) -> None:
        stats = _make_stats(srm_detected=False, p_value=0.002, relative_lift=0.12)
        result = evaluate_decision(stats, min_practical_lift=0.05)
        self.assertEqual(result.decision, "SHIP")

    def test_do_not_ship_when_significant_but_below_mde(self) -> None:
        stats = _make_stats(srm_detected=False, p_value=0.002, relative_lift=0.02)
        result = evaluate_decision(stats, min_practical_lift=0.05)
        self.assertEqual(result.decision, "DO_NOT_SHIP")

    def test_do_not_ship_when_not_statistically_significant(self) -> None:
        stats = _make_stats(srm_detected=False, p_value=0.25, relative_lift=0.10)
        result = evaluate_decision(stats, min_practical_lift=0.05)
        self.assertEqual(result.decision, "DO_NOT_SHIP")

    def test_generate_decision_memo_writes_markdown_file(self) -> None:
        stats = _make_stats(srm_detected=False, p_value=0.001, relative_lift=0.15)
        decision = evaluate_decision(stats)
        funnel = _dummy_funnel_results()

        with tempfile.TemporaryDirectory() as tmpdir:
            memo_path = Path(tmpdir) / "DECISION_MEMO.md"
            text = generate_decision_memo(funnel, stats, decision, output_path=memo_path)
            self.assertTrue(memo_path.exists())
            self.assertIn("`SHIP`", text)
            self.assertIn("page_view -> add_to_cart", text)
            self.assertIn("NormalIndPower", text)


if __name__ == "__main__":
    unittest.main()
