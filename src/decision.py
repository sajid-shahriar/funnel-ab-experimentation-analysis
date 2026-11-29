"""Explicit A/B release gate evaluation and executive Decision Memo generator."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import pandas as pd

from src.data_prep import DataPrepSummary
from src.experiment_stats import ExperimentStats
from src.funnel import FunnelResults

DecisionOutcome = Literal["SHIP", "DO_NOT_SHIP", "HOLD_INVESTIGATE_SRM"]


@dataclass(frozen=True)
class DecisionResult:
    """Structured release recommendation and guardrail diagnostics."""

    decision: DecisionOutcome
    rationale: str
    warnings: list[str]
    alpha: float
    srm_alpha: float
    min_practical_lift: float
    target_power: float


def evaluate_decision(
    stats: ExperimentStats,
    alpha: float = 0.05,
    srm_alpha: float = 0.01,
    min_practical_lift: float = 0.05,
    target_power: float = 0.80,
) -> DecisionResult:
    """Evaluate explicit Ship / Do Not Ship / Hold-Investigate-SRM release criteria."""
    warnings: list[str] = []

    if stats.achieved_power < target_power:
        warnings.append(
            f"Observed statistical power ({stats.achieved_power:.1%}) is below the "
            f"{target_power:.0%} benchmark for the observed effect size (h={stats.effect_size_h:.4f})."
        )
    if stats.relative_lift < 0:
        warnings.append(
            f"Treatment conversion rate ({stats.treatment_rate:.2%}) is lower than "
            f"control ({stats.control_rate:.2%}) by {stats.relative_lift:.2%} relative."
        )

    if stats.srm_detected:
        return DecisionResult(
            decision="HOLD_INVESTIGATE_SRM",
            rationale=(
                f"Sample Ratio Mismatch detected (SRM p-value = {stats.srm_p_value:.4g} < {srm_alpha}). "
                "Traffic split is invalid; halt rollout and audit randomization/telemetry before interpreting lift."
            ),
            warnings=warnings,
            alpha=alpha,
            srm_alpha=srm_alpha,
            min_practical_lift=min_practical_lift,
            target_power=target_power,
        )

    if stats.p_value < alpha and stats.relative_lift >= min_practical_lift:
        return DecisionResult(
            decision="SHIP",
            rationale=(
                f"No SRM detected (p={stats.srm_p_value:.4f}), conversion lift is statistically significant "
                f"(p={stats.p_value:.4g} < {alpha}), and relative lift ({stats.relative_lift:.2%}) "
                f"exceeds the {min_practical_lift:.1%} practical threshold."
            ),
            warnings=warnings,
            alpha=alpha,
            srm_alpha=srm_alpha,
            min_practical_lift=min_practical_lift,
            target_power=target_power,
        )

    reasons: list[str] = []
    if stats.p_value >= alpha:
        reasons.append(f"p-value ({stats.p_value:.4f}) >= {alpha}")
    if stats.relative_lift < min_practical_lift:
        reasons.append(
            f"relative lift ({stats.relative_lift:.2%}) < minimum practical lift ({min_practical_lift:.1%})"
        )

    return DecisionResult(
        decision="DO_NOT_SHIP",
        rationale=(
            "SRM check passed, but treatment does not meet launch criteria: "
            + " and ".join(reasons)
            + "."
        ),
        warnings=warnings,
        alpha=alpha,
        srm_alpha=srm_alpha,
        min_practical_lift=min_practical_lift,
        target_power=target_power,
    )


def _df_to_markdown_table(df: pd.DataFrame, pct_cols: set[str] | None = None) -> str:
    """Format a DataFrame as a GitHub-flavored Markdown table without external dependencies."""
    pct = pct_cols or set()
    headers = list(df.columns)
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for _, row in df.iterrows():
        cells: list[str] = []
        for col in headers:
            val = row[col]
            if pd.isna(val):
                cells.append("—")
            elif col in pct:
                cells.append(f"{float(val):.2%}")
            elif isinstance(val, bool):
                cells.append("YES" if val else "")
            elif isinstance(val, (int,)) and not isinstance(val, bool):
                cells.append(f"{val:,}")
            elif isinstance(val, float):
                cells.append(f"{int(val):,}" if val.is_integer() else f"{val:.4f}")
            else:
                cells.append(str(val))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def generate_decision_memo(
    funnel_results: FunnelResults,
    stats: ExperimentStats,
    decision_result: DecisionResult,
    prep_summary: DataPrepSummary | None = None,
    output_path: Path | None = None,
) -> str:
    """Render an executive-ready DECISION_MEMO.md and optionally save it to disk."""
    timestamp_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pct_cols = {"step_conversion_rate", "dropoff_rate", "overall_conversion_rate"}

    overall_view = funnel_results.overall[
        ["step_order", "step_name", "users", "step_conversion_rate", "dropoff_rate", "overall_conversion_rate"]
    ]
    bottlenecks_view = funnel_results.bottlenecks[
        ["segment_type", "segment_value", "transition", "from_users", "to_users", "step_conversion_rate", "dropoff_rate"]
    ]
    device_view = funnel_results.by_device[
        ["segment_value", "step_name", "users", "step_conversion_rate", "dropoff_rate", "overall_conversion_rate", "is_worst_bottleneck"]
    ].rename(columns={"segment_value": "device_type"})
    channel_view = funnel_results.by_channel[
        ["segment_value", "step_name", "users", "step_conversion_rate", "dropoff_rate", "overall_conversion_rate", "is_worst_bottleneck"]
    ].rename(columns={"segment_value": "traffic_channel"})

    req_obs = f"{stats.required_sample_size_per_group:,}" if stats.required_sample_size_per_group else "N/A"
    req_mde = f"{stats.required_sample_size_mde_per_group:,}" if stats.required_sample_size_mde_per_group else "N/A"

    lines: list[str] = [
        "# Product Funnel & A/B Experiment Decision Memo",
        "",
        f"**Generated:** {timestamp_utc}  ",
        f"**Final Recommendation:** `{decision_result.decision}`",
        "",
        "---",
        "",
        "## 1. Executive Summary",
        "",
        f"- **Decision:** **`{decision_result.decision}`**",
        f"- **Rationale:** {decision_result.rationale}",
        f"- **Conversion Summary:** Control `{stats.control_rate:.2%}` ({stats.control_conversions:,}/{stats.n_control:,}) vs. "
        f"Treatment `{stats.treatment_rate:.2%}` ({stats.treatment_conversions:,}/{stats.n_treatment:,}) — "
        f"Absolute Lift `{stats.absolute_lift:+.2%}`, Relative Lift `{stats.relative_lift:+.2%}`.",
    ]

    if decision_result.warnings:
        lines.append("- **Guardrail Notes:**")
        for w in decision_result.warnings:
            lines.append(f"  - {w}")

    if prep_summary is not None:
        lines.extend(
            [
                "",
                "## 2. Dataset & Hygiene Audit",
                "",
                f"- **Stage 1 Clickstream (`{prep_summary.events_source}`):** "
                f"{prep_summary.clickstream_clean_events:,} events across "
                f"{prep_summary.clickstream_unique_sessions:,} sessions and "
                f"{prep_summary.clickstream_unique_customers:,} unique customers.",
                f"- **Stage 2 A/B Experiment (`{prep_summary.ab_source}`):** "
                f"{prep_summary.ab_raw_rows:,} raw rows -> removed {prep_summary.ab_misaligned_removed:,} "
                f"misaligned `group`/`landing_page` rows and {prep_summary.ab_duplicates_removed:,} "
                f"duplicate user assignments -> **{prep_summary.ab_clean_users:,}** clean unique users.",
            ]
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. Stage 1 — Funnel Conversion & Drop-off Bottlenecks (Session-Level)",
            "",
            "### Overall Session Funnel",
            "",
            _df_to_markdown_table(overall_view, pct_cols=pct_cols),
            "",
            "### Worst Drop-off Bottleneck per Segment",
            "",
            _df_to_markdown_table(bottlenecks_view, pct_cols=pct_cols),
            "",
            "### Funnel Breakdown by Device Type",
            "",
            _df_to_markdown_table(device_view, pct_cols=pct_cols),
            "",
            "### Funnel Breakdown by Traffic Channel",
            "",
            _df_to_markdown_table(channel_view, pct_cols=pct_cols),
            "",
            "---",
            "",
            "## 4. Stage 2 — A/B Experiment Statistical Validation",
            "",
            "### Variant Performance",
            "",
            "| Variant | Users | Conversions | Conversion Rate | 95% Wilson CI |",
            "| --- | --- | --- | --- | --- |",
            f"| control (`old_page`) | {stats.n_control:,} | {stats.control_conversions:,} | {stats.control_rate:.2%} | [{stats.control_ci_low:.2%}, {stats.control_ci_high:.2%}] |",
            f"| treatment (`new_page`) | {stats.n_treatment:,} | {stats.treatment_conversions:,} | {stats.treatment_rate:.2%} | [{stats.treatment_ci_low:.2%}, {stats.treatment_ci_high:.2%}] |",
            "",
            "### Hypothesis Tests, SRM & Power Analysis",
            "",
            "| Metric | Value | Threshold / Benchmark | Status |",
            "| --- | --- | --- | --- |",
            f"| Sample Ratio Mismatch (Chi-square) | chi2={stats.srm_chi2:.4f}, p={stats.srm_p_value:.4f} | p >= {decision_result.srm_alpha} | {'FAIL (SRM)' if stats.srm_detected else 'PASS'} |",
            f"| Two-Proportion Z-Test | z={stats.z_stat:.4f}, p={stats.p_value:.4f} | p < {decision_result.alpha} | {'SIGNIFICANT' if stats.p_value < decision_result.alpha else 'NOT SIGNIFICANT'} |",
            f"| Chi-Square Contingency Test | chi2={stats.chi2_stat:.4f}, p={stats.chi2_p_value:.4f} | p < {decision_result.alpha} | {'SIGNIFICANT' if stats.chi2_p_value < decision_result.alpha else 'NOT SIGNIFICANT'} |",
            f"| Absolute Lift (95% Newcombe CI) | {stats.absolute_lift:+.2%} [{stats.diff_ci_low:+.2%}, {stats.diff_ci_high:+.2%}] | > 0.00% | {'POSITIVE' if stats.absolute_lift > 0 else 'NEGATIVE / FLAT'} |",
            f"| Relative Lift | {stats.relative_lift:+.2%} | >= {decision_result.min_practical_lift:.1%} | {'MEETS MDE' if stats.relative_lift >= decision_result.min_practical_lift else 'BELOW MDE'} |",
            f"| Achieved Statistical Power (`NormalIndPower`) | {stats.achieved_power:.2%} (h={stats.effect_size_h:.4f}) | >= {decision_result.target_power:.0%} | {'ADEQUATE' if stats.achieved_power >= decision_result.target_power else 'UNDERPOWERED'} |",
            f"| Required Sample / Arm (Observed Effect, 80% Power) | {req_obs} | Actual ~{min(stats.n_control, stats.n_treatment):,}/arm | — |",
            f"| Required Sample / Arm (5% Rel. MDE, 80% Power) | {req_mde} | Actual ~{min(stats.n_control, stats.n_treatment):,}/arm | — |",
            "",
            "---",
            "",
            "## 5. Next-Step Recommendations",
            "",
        ]
    )

    # Identify worst overall bottleneck dynamically from actual SQL output
    overall_bn = funnel_results.bottlenecks[funnel_results.bottlenecks["segment_type"] == "overall"]
    if not overall_bn.empty:
        bn_row = overall_bn.iloc[0]
        bn_text = f"`{bn_row['transition']}` ({bn_row['dropoff_rate']:.2%} drop-off)"
    else:
        bn_text = "key mid-funnel transitions"

    if decision_result.decision == "HOLD_INVESTIGATE_SRM":
        lines.extend(
            [
                "1. **Halt Decisioning & Audit Assignment Pipeline:** Investigate hashing, bot filtering, or page-routing logs causing the unexpected variant split.",
                f"2. **Prioritize Funnel Instrumentation:** Verify clickstream tracking across {bn_text} while resolving SRM.",
            ]
        )
    elif decision_result.decision == "SHIP":
        lines.extend(
            [
                "1. **Proceed with Full Rollout:** Roll out the treatment experience to 100% of users with post-launch guardrail monitoring.",
                f"2. **Next Optimization Target:** Focus follow-up experiments on the largest funnel bottleneck ({bn_text}).",
            ]
        )
    else:
        lines.extend(
            [
                "1. **Keep Control (`old_page`) in Production:** Do not ship the tested treatment; it failed to achieve statistically significant practical lift.",
                f"2. **Refocus Redesign on Top Funnel Bottleneck:** The clickstream funnel shows the steepest overall drop-off at {bn_text}. Target UX/latency/pricing friction there before launching a new A/B iteration.",
                f"3. **Power Next Experiment for MDE:** Ensure at least `{req_mde}` users per arm when testing for a {decision_result.min_practical_lift:.1%} minimum relative lift at {decision_result.target_power:.0%} power.",
            ]
        )

    memo_text = "\n".join(lines) + "\n"
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(memo_text, encoding="utf-8")
    return memo_text
