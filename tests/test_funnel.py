"""Unit tests for Stage 1 clickstream preparation, SQL funnel aggregation, and bottleneck flagging."""

from __future__ import annotations

import sqlite3
import unittest

import pandas as pd

from src.config import PipelineConfig
from src.data_prep import clean_clickstream_data, load_tables_to_db
from src.funnel import run_funnel_analysis


class TestFunnelAnalysis(unittest.TestCase):
    """Verify SQL funnel queries and bottleneck detection on controlled session data."""

    def setUp(self) -> None:
        self.cfg = PipelineConfig.from_env()
        self.conn = sqlite3.connect(":memory:")

        # Build controlled events:
        # Mobile (organic): 4 sessions enter page_view -> 4 add_to_cart -> 1 checkout -> 1 purchase
        #   Worst mobile bottleneck: add_to_cart -> checkout (75% drop-off)
        # Desktop (paid): 4 sessions enter page_view -> 2 add_to_cart -> 2 checkout -> 1 purchase
        #   Worst desktop bottleneck: page_view -> add_to_cart or checkout -> purchase (both 50%, earliest transition wins tie)
        raw_events = pd.DataFrame(
            [
                # Mobile organic s1..s4
                {"event_id": 1, "session_id": 1, "timestamp": "2026-01-01T10:00:00", "event_type": "page_view"},
                {"event_id": 2, "session_id": 1, "timestamp": "2026-01-01T10:01:00", "event_type": "page_view"},
                {"event_id": 3, "session_id": 1, "timestamp": "2026-01-01T10:02:00", "event_type": "add_to_cart"},
                {"event_id": 4, "session_id": 1, "timestamp": "2026-01-01T10:03:00", "event_type": "checkout"},
                {"event_id": 5, "session_id": 1, "timestamp": "2026-01-01T10:04:00", "event_type": "purchase"},
                {"event_id": 6, "session_id": 2, "timestamp": "2026-01-01T11:00:00", "event_type": "page_view"},
                {"event_id": 7, "session_id": 2, "timestamp": "2026-01-01T11:01:00", "event_type": "add_to_cart"},
                {"event_id": 8, "session_id": 3, "timestamp": "2026-01-01T12:00:00", "event_type": "page_view"},
                {"event_id": 9, "session_id": 3, "timestamp": "2026-01-01T12:01:00", "event_type": "add_to_cart"},
                {"event_id": 10, "session_id": 4, "timestamp": "2026-01-01T13:00:00", "event_type": "page_view"},
                {"event_id": 11, "session_id": 4, "timestamp": "2026-01-01T13:01:00", "event_type": "add_to_cart"},
                # Desktop paid s5..s8
                {"event_id": 12, "session_id": 5, "timestamp": "2026-01-01T14:00:00", "event_type": "page_view"},
                {"event_id": 13, "session_id": 5, "timestamp": "2026-01-01T14:01:00", "event_type": "add_to_cart"},
                {"event_id": 14, "session_id": 5, "timestamp": "2026-01-01T14:02:00", "event_type": "checkout"},
                {"event_id": 15, "session_id": 5, "timestamp": "2026-01-01T14:03:00", "event_type": "purchase"},
                {"event_id": 16, "session_id": 6, "timestamp": "2026-01-01T15:00:00", "event_type": "page_view"},
                {"event_id": 17, "session_id": 6, "timestamp": "2026-01-01T15:01:00", "event_type": "add_to_cart"},
                {"event_id": 18, "session_id": 6, "timestamp": "2026-01-01T15:02:00", "event_type": "checkout"},
                {"event_id": 19, "session_id": 7, "timestamp": "2026-01-01T16:00:00", "event_type": "page_view"},
                {"event_id": 20, "session_id": 8, "timestamp": "2026-01-01T17:00:00", "event_type": "page_view"},
                # Noise event type should be filtered out by clean_clickstream_data
                {"event_id": 21, "session_id": 8, "timestamp": "2026-01-01T17:01:00", "event_type": "unknown_click"},
            ]
        )
        raw_sessions = pd.DataFrame(
            [
                {"session_id": 1, "customer_id": 101, "device": "mobile", "source": "organic", "country": "US"},
                {"session_id": 2, "customer_id": 102, "device": "mobile", "source": "organic", "country": "US"},
                {"session_id": 3, "customer_id": 103, "device": "mobile", "source": "organic", "country": "US"},
                {"session_id": 4, "customer_id": 104, "device": "mobile", "source": "organic", "country": "US"},
                {"session_id": 5, "customer_id": 105, "device": "desktop", "source": "paid", "country": "DE"},
                {"session_id": 6, "customer_id": 106, "device": "desktop", "source": "paid", "country": "DE"},
                {"session_id": 7, "customer_id": 107, "device": "desktop", "source": "paid", "country": "DE"},
                {"session_id": 8, "customer_id": 108, "device": "desktop", "source": "paid", "country": "DE"},
            ]
        )

        self.events_df = clean_clickstream_data(raw_events, raw_sessions)
        ab_dummy = pd.DataFrame(
            [
                {"user_id": 1, "variant": "control", "converted": 0, "assigned_at": "2026-01-01T00:00:00Z"},
                {"user_id": 2, "variant": "treatment", "converted": 1, "assigned_at": "2026-01-01T00:00:00Z"},
            ]
        )
        load_tables_to_db(self.events_df, ab_dummy, conn=self.conn)

    def tearDown(self) -> None:
        self.conn.close()

    def test_overall_funnel_counts_and_rates(self) -> None:
        results = run_funnel_analysis(self.conn, sql_path=self.cfg.sql_path)
        overall = results.overall.set_index("step_name")

        # Duplicate page_view in session 1 must count as 1 distinct session
        self.assertEqual(int(overall.loc["page_view", "users"]), 8)
        self.assertEqual(int(overall.loc["add_to_cart", "users"]), 6)
        self.assertEqual(int(overall.loc["checkout", "users"]), 3)
        self.assertEqual(int(overall.loc["purchase", "users"]), 2)

        self.assertAlmostEqual(float(overall.loc["add_to_cart", "step_conversion_rate"]), 6 / 8)
        self.assertAlmostEqual(float(overall.loc["checkout", "dropoff_rate"]), 1.0 - (3 / 6))
        self.assertAlmostEqual(float(overall.loc["purchase", "overall_conversion_rate"]), 2 / 8)

    def test_worst_bottleneck_flagging_per_segment(self) -> None:
        results = run_funnel_analysis(self.conn, sql_path=self.cfg.sql_path)
        bn = results.bottlenecks.set_index(["segment_type", "segment_value"])

        self.assertEqual(bn.loc[("device_type", "mobile"), "transition"], "add_to_cart -> checkout")
        self.assertAlmostEqual(float(bn.loc[("device_type", "mobile"), "dropoff_rate"]), 0.75)

        self.assertEqual(bn.loc[("traffic_channel", "organic"), "transition"], "add_to_cart -> checkout")
        self.assertEqual(int(results.by_device["is_worst_bottleneck"].sum()), 2)
        self.assertEqual(int(results.by_channel["is_worst_bottleneck"].sum()), 2)

    def test_zero_denominator_safety(self) -> None:
        zero_events = pd.DataFrame(
            [
                {
                    "event_id": 1,
                    "session_id": 99,
                    "customer_id": 999,
                    "event_name": "page_view",
                    "event_timestamp": "2026-01-01T00:00:00Z",
                    "device_type": "tablet",
                    "traffic_channel": "email",
                    "country": "US",
                }
            ]
        )
        ab_dummy = pd.DataFrame(
            [
                {"user_id": 1, "variant": "control", "converted": 0, "assigned_at": "2026-01-01T00:00:00Z"},
                {"user_id": 2, "variant": "treatment", "converted": 1, "assigned_at": "2026-01-01T00:00:00Z"},
            ]
        )
        load_tables_to_db(zero_events, ab_dummy, conn=self.conn)
        results = run_funnel_analysis(self.conn, sql_path=self.cfg.sql_path)
        self.assertFalse(results.overall["step_conversion_rate"].isna().any())
        self.assertFalse(results.overall["dropoff_rate"].isna().any())


if __name__ == "__main__":
    unittest.main()
