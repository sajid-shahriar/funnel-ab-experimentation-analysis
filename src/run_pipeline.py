"""CLI entrypoint for the end-to-end Product Funnel & A/B Experimentation pipeline."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.config import PipelineConfig
from src.data_prep import DataPrepSummary, prepare_data
from src.decision import DecisionResult, evaluate_decision, generate_decision_memo
from src.experiment_stats import ExperimentStats, compute_experiment_stats, load_ab_assignments
from src.funnel import FunnelResults, run_funnel_analysis


def _format_ascii_table(headers: list[str], rows: list[list[str]]) -> str:
    """Format a clean fixed-width ASCII table for stdout display."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    header_line = "| " + " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers)) + " |"
    body_lines = [
        "| " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)) + " |"
        for row in rows
    ]
    return "\n".join([sep, header_line, sep, *body_lines, sep])


def print_pipeline_summary(
    prep_summary: DataPrepSummary,
    funnel_results: FunnelResults,
    stats: ExperimentStats,
    decision_result: DecisionResult,
    memo_path: Path,
) -> None:
    """Print clean formatted summary tables to stdout."""
    print("\n=== STAGE 1 & 2 DATA HYGIENE SUMMARY ===")
    print(
        _format_ascii_table(
            ["Dataset", "Raw Rows", "Clean Rows", "Details"],
            [
                [
                    "Clickstream Events",
                    f"{prep_summary.clickstream_raw_events:,}",
                    f"{prep_summary.clickstream_clean_events:,}",
                    f"{prep_summary.clickstream_unique_sessions:,} sessions / {prep_summary.clickstream_unique_customers:,} customers",
                ],
                [
                    "A/B Assignments",
                    f"{prep_summary.ab_raw_rows:,}",
                    f"{prep_summary.ab_clean_users:,}",
                    f"removed {prep_summary.ab_misaligned_removed:,} misaligned, {prep_summary.ab_duplicates_removed:,} dupes",
                ],
            ],
        )
    )

    print("\n=== STAGE 1: OVERALL SESSION FUNNEL ===")
    overall_rows = [
        [
            str(r["step_name"]),
            f"{int(r['users']):,}",
            f"{float(r['step_conversion_rate']):.2%}",
            f"{float(r['dropoff_rate']):.2%}",
            f"{float(r['overall_conversion_rate']):.2%}",
        ]
        for _, r in funnel_results.overall.iterrows()
    ]
    print(
        _format_ascii_table(
            ["Step", "Sessions", "Step Conv", "Drop-off", "Overall Conv"],
            overall_rows,
        )
    )

    print("\n=== STAGE 1: WORST BOTTLENECK PER SEGMENT ===")
    bn_rows = [
        [
            str(r["segment_type"]),
            str(r["segment_value"]),
            str(r["transition"]),
            f"{int(r['from_users']):,} -> {int(r['to_users']):,}",
            f"{float(r['dropoff_rate']):.2%}",
        ]
        for _, r in funnel_results.bottlenecks.iterrows()
    ]
    print(
        _format_ascii_table(
            ["Segment Type", "Segment", "Worst Transition", "Sessions", "Drop-off"],
            bn_rows,
        )
    )

    print("\n=== STAGE 2: A/B EXPERIMENT VALIDATION & DECISION ===")
    print(
        _format_ascii_table(
            ["Metric", "Value"],
            [
                ["Control (old_page)", f"{stats.control_conversions:,} / {stats.n_control:,} ({stats.control_rate:.2%})"],
                ["Treatment (new_page)", f"{stats.treatment_conversions:,} / {stats.n_treatment:,} ({stats.treatment_rate:.2%})"],
                ["Absolute / Relative Lift", f"{stats.absolute_lift:+.2%} / {stats.relative_lift:+.2%}"],
                ["95% Diff CI (Newcombe)", f"[{stats.diff_ci_low:+.2%}, {stats.diff_ci_high:+.2%}]"],
                ["SRM Check (alpha=0.01)", f"p={stats.srm_p_value:.4f} (SRM Detected: {stats.srm_detected})"],
                ["Z-Test / Chi-Square", f"z={stats.z_stat:.4f} (p={stats.p_value:.4f}) | chi2={stats.chi2_stat:.4f} (p={stats.chi2_p_value:.4f})"],
                ["Achieved Power (NormalIndPower)", f"{stats.achieved_power:.2%} (h={stats.effect_size_h:.4f})"],
                ["Final Decision", decision_result.decision],
                ["Decision Memo", str(memo_path)],
            ],
        )
    )
    print(f"\nRationale: {decision_result.rationale}\n")


def run_pipeline(
    min_practical_lift: float | None = None,
    alpha: float | None = None,
    srm_alpha: float | None = None,
    memo_path: Path | None = None,
) -> tuple[FunnelResults, ExperimentStats, DecisionResult]:
    """Execute the full funnel and A/B experimentation pipeline end-to-end."""
    cfg = PipelineConfig.from_env()
    eff_min_lift = cfg.min_practical_lift if min_practical_lift is None else min_practical_lift
    eff_alpha = cfg.alpha if alpha is None else alpha
    eff_srm_alpha = cfg.srm_alpha if srm_alpha is None else srm_alpha
    eff_memo_path = memo_path or cfg.decision_memo_path

    _, _, prep_summary, conn = prepare_data(cfg)
    funnel_results = run_funnel_analysis(conn, sql_path=cfg.sql_path)

    ab_db_df = load_ab_assignments(conn)
    stats = compute_experiment_stats(
        ab_db_df,
        alpha=eff_alpha,
        srm_alpha=eff_srm_alpha,
        target_power=cfg.target_power,
        min_practical_lift=eff_min_lift,
    )
    decision_result = evaluate_decision(
        stats,
        alpha=eff_alpha,
        srm_alpha=eff_srm_alpha,
        min_practical_lift=eff_min_lift,
        target_power=cfg.target_power,
    )
    generate_decision_memo(
        funnel_results=funnel_results,
        stats=stats,
        decision_result=decision_result,
        prep_summary=prep_summary,
        output_path=eff_memo_path,
    )
    print_pipeline_summary(
        prep_summary=prep_summary,
        funnel_results=funnel_results,
        stats=stats,
        decision_result=decision_result,
        memo_path=eff_memo_path,
    )
    return funnel_results, stats, decision_result


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Product Funnel & A/B Experimentation Pipeline")
    parser.add_argument("--min-lift", type=float, default=None, help="Minimum practical relative lift (default: 0.05)")
    parser.add_argument("--alpha", type=float, default=None, help="Significance level (default: 0.05)")
    parser.add_argument("--srm-alpha", type=float, default=None, help="SRM check alpha (default: 0.01)")
    parser.add_argument("--memo-path", type=Path, default=None, help="Output path for DECISION_MEMO.md")
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    run_pipeline(
        min_practical_lift=args.min_lift,
        alpha=args.alpha,
        srm_alpha=args.srm_alpha,
        memo_path=args.memo_path,
    )
